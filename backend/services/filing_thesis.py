"""
Primary-Filing Thesis, Key Risks & Official Shareholding Extractor
==================================================================
Phase 3:
  - US Equities: Extracts Item 1A (Risk Factors) & Item 7 (MD&A) excerpts directly from the
    latest SEC EDGAR Form 10-K filing with filing date, accession number, and direct EDGAR URLs.
  - Indian Equities: Fetches official NSE India Annual Report PDFs, NSE Shareholding Pattern
    XBRL (including official Promoter Holding % and Promoter Pledging status), BSE India
    portal links, and the company's official corporate website.

Strict zero-fabrication rule: never invent bullets from memory. If an automated 10-K
excerpt cannot be parsed, return empty lists with an explicit note and direct filing link.
"""

from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests
import yfinance as yf

from database import SessionLocal, MacroSeriesCache
from services.sec_edgar import resolve_cik, SEC_USER_AGENT
from services.ticker_master import get_ticker_record

logger = logging.getLogger("filing_thesis")

_SEC_SESSION = requests.Session()
_SEC_SESSION.headers.update({"User-Agent": SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"})

_YF_SESSION = requests.Session()
_YF_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
})


def _nse_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.nseindia.com/",
    })
    try:
        s.get("https://www.nseindia.com/", timeout=8)
    except Exception:
        pass
    return s


def _html_to_lines(raw_html: str) -> List[str]:
    cleaned = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw_html)
    cleaned = re.sub(r"(?i)</(p|div|h[1-6]|li|tr|br)\s*/?>", "\n", cleaned)
    cleaned = re.sub(r"(?i)<(td|th)[^>]*>", " ", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned).replace("\xa0", " ")
    lines: List[str] = []
    for ln in cleaned.splitlines():
        norm = re.sub(r"\s+", " ", ln).strip()
        if norm:
            lines.append(norm)
    return lines


def _extract_section_block(full_text: str, start_pat: str, end_pat: str) -> str:
    """
    Pick the occurrence of start_pat that yields the largest genuine body block
    before end_pat (automatically skipping Table of Contents references & inline citations).
    """
    best_block = ""
    for m in re.finditer(start_pat, full_text, re.IGNORECASE):
        tail = full_text[m.start():m.start() + 200_000]
        end_m = re.search(end_pat, tail[30:], re.IGNORECASE)
        block = tail[: 30 + end_m.start()] if end_m else tail[:80_000]
        # Skip TOC blocks where >= 3 separate lines begin with "Item <num>" in the first 15 lines
        toc_line_hits = sum(
            1 for ln in block.splitlines()[:15]
            if re.match(r"^\s*Item\s+\d+[A-Z]?\b", ln, re.IGNORECASE)
        )
        if toc_line_hits >= 3:
            continue
        if len(block) > len(best_block) and len(block) > 4000:
            best_block = block
    return best_block


def _extract_risk_bullets(lines_in_block: List[str], limit: int = 5) -> List[str]:
    bullets: List[str] = []
    seen = set()
    skip_words = (
        "table of contents", "item 1a", "risk factors", "forward-looking statements",
        "page ", "form 10-k", "part i", "the following risk factors", "you should carefully consider",
        "market for registrant", "management’s discussion", "management's discussion",
        "quantitative and qualitative", "changes in and disagreements", "disclosure regarding foreign",
        "controls and procedures", "unresolved staff comments", "legal proceedings", "mine safety",
        "security ownership", "executive compensation", "exhibits and financial",
    )
    for ln in lines_in_block:
        low = ln.lower()
        if any(w in low for w in skip_words):
            continue
        if len(ln) < 42 or len(ln) > 230:
            continue
        if not ln[0].isupper():
            continue
        if re.match(r"^(Note\s+\d+|Exhibit|\d+\s*$)", ln, re.I):
            continue
        # Risk headings / concise summary sentences typically have several words and no broken table numbers
        words = ln.split()
        if len(words) < 6:
            continue
        if sum(c.isdigit() for c in ln) > len(ln) * 0.25:
            continue
        key = low[:65]
        if key in seen:
            continue
        seen.add(key)
        bullets.append(ln)
        if len(bullets) >= limit:
            break
    return bullets


def _extract_mda_drivers(block: str, limit: int = 4) -> List[str]:
    drivers: List[str] = []
    seen = set()
    keywords = (
        "revenue", "demand", "margin", "operating income", "gross profit",
        "segment", "growth", "cash flow", "capital expenditure", "r&d", "customers",
    )
    skip_words = ("table of contents", "refer to item", "forward-looking", "critical accounting")
    for raw_ln in block.splitlines():
        ln = raw_ln.strip()
        if len(ln) < 90:
            continue
        for sent in re.split(r"(?<=[.!?])\s+", ln):
            s = sent.strip()
            low = s.lower()
            if len(s) < 75 or len(s) > 320:
                continue
            if not s[0].isupper() or not s.endswith("."):
                continue
            if any(w in low for w in skip_words):
                continue
            if not any(k in low for k in keywords):
                continue
            key = low[:65]
            if key in seen:
                continue
            seen.add(key)
            drivers.append(s)
            if len(drivers) >= limit:
                return drivers
    return drivers


def get_nse_shareholding_snapshot(symbol: str, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Fetch Promoter Holding % and Promoter Pledged status from NSE India official
    Shareholding Pattern API & XBRL filing (cached 7 days in MacroSeriesCache).
    """
    sym = symbol.upper().strip()
    raw = sym.replace(".NS", "").replace(".BO", "")
    cache_key = f"NSE_SHP_{raw}"

    if not force_refresh:
        db = SessionLocal()
        try:
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == cache_key).first()
            if row and isinstance(row.data_json, dict) and row.fetched_at and (datetime.utcnow() - row.fetched_at) < timedelta(days=7):
                return row.data_json
        except Exception:
            pass
        finally:
            db.close()

    out: Dict[str, Any] = {
        "symbol": sym,
        "available": False,
        "promoter_holding_pct": None,
        "promoter_pledged_pct": None,
        "promoter_pledged_disclosed": None,
        "as_of_date": None,
        "xbrl_url": None,
        "source": "NSE India Official Shareholding XBRL",
        "type_tag": "REPORTED",
    }

    try:
        ns = _nse_session()
        r = ns.get(f"https://www.nseindia.com/api/corporate-share-holdings-master?index=equities&symbol={raw}", timeout=8)
        if r.status_code == 200:
            arr = r.json()
            if isinstance(arr, list) and arr:
                latest = arr[0]
                pr = latest.get("pr_and_prgrp")
                pub = latest.get("public_val")
                xbrl_url = latest.get("xbrl")
                out["promoter_holding_pct"] = round(float(pr), 2) if pr not in (None, "", "-") else None
                out["public_holding_pct"] = round(float(pub), 2) if pub not in (None, "", "-") else None
                out["as_of_date"] = latest.get("date") or latest.get("submissionDate")
                out["isin"] = latest.get("isin")
                out["xbrl_url"] = xbrl_url
                out["available"] = out["promoter_holding_pct"] is not None

                if xbrl_url:
                    try:
                        xr = ns.get(xbrl_url, timeout=8)
                        if xr.status_code == 200 and xr.text:
                            m = re.search(
                                r"WhetherAnySharesHeldByPromotersAreEncumberedUnderPledgedForPromoterAndPromoterGroup[^>]*>([^<]+)<",
                                xr.text,
                                re.IGNORECASE,
                            )
                            if not m:
                                m = re.search(
                                    r"WhetherAnySharesHeldByPromotersAreEncumberedUnderPledged[^>]*>([^<]+)<",
                                    xr.text,
                                    re.IGNORECASE,
                                )
                            if m:
                                flag = m.group(1).strip().lower()
                                if flag == "false":
                                    out["promoter_pledged_pct"] = 0.0
                                    out["promoter_pledged_disclosed"] = False
                                elif flag == "true":
                                    out["promoter_pledged_disclosed"] = True
                                    pct_m = re.search(
                                        r"PercentageOfSharesPledgedOrOtherwiseEncumberedForPromoterAndPromoterGroup[^>]*>([0-9.]+)<",
                                        xr.text,
                                        re.IGNORECASE,
                                    )
                                    if pct_m:
                                        out["promoter_pledged_pct"] = round(float(pct_m.group(1)), 2)
                    except Exception:
                        pass
    except Exception as exc:
        logger.debug(f"NSE shareholding lookup failed for {raw}: {exc}")

    if out["available"]:
        db = SessionLocal()
        try:
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == cache_key).first()
            if row:
                row.data_json = out
                row.fetched_at = datetime.utcnow()
            else:
                db.add(MacroSeriesCache(series_id=cache_key, data_json=out, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

    return out


def _fetch_us_10k_thesis(symbol: str) -> Dict[str, Any]:
    sym = symbol.upper().strip()
    cik_info = resolve_cik(sym)
    if not cik_info or not cik_info.get("cik"):
        return {
            "symbol": sym,
            "market": "US",
            "available": False,
            "extraction_note": "No SEC EDGAR CIK found for this ticker.",
            "key_risks": [],
            "thesis_drivers": [],
            "official_links": [],
        }

    cik_pad = cik_info["cik"]
    cik_int = str(int(cik_pad))
    sub_url = f"https://data.sec.gov/submissions/CIK{cik_pad}.json"

    filing_date = report_date = accn = primary_doc = None
    doc_url = index_url = None
    key_risks: List[Dict[str, Any]] = []
    thesis_drivers: List[Dict[str, Any]] = []
    note: Optional[str] = None

    try:
        r = _SEC_SESSION.get(sub_url, timeout=12)
        if r.status_code == 200:
            rec = (r.json().get("filings") or {}).get("recent") or {}
            forms = rec.get("form") or []
            for i, f in enumerate(forms):
                if f == "10-K":
                    accn = rec["accessionNumber"][i]
                    primary_doc = rec["primaryDocument"][i]
                    filing_date = rec["filingDate"][i]
                    report_date = rec["reportDate"][i]
                    accn_nodash = accn.replace("-", "")
                    doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_nodash}/{primary_doc}"
                    index_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_nodash}/{accn}-index.htm"
                    break
    except Exception as exc:
        logger.warning(f"SEC submissions lookup failed for {sym}: {exc}")

    if doc_url:
        try:
            hr = _SEC_SESSION.get(doc_url, timeout=16)
            if hr.status_code == 200 and hr.text:
                lines = _html_to_lines(hr.text[:4_500_000])
                joined = "\n".join(lines)

                item1a_block = _extract_section_block(
                    joined,
                    r"(?:^|\n)\s*Item\s*1A[\.\:\s—–-]*Risk\s*Factors\s*(?=\n)",
                    r"(?:^|\n)\s*Item\s*(?:1B|1C|2)[\.\:\s—–-]",
                ) or _extract_section_block(
                    joined,
                    r"(?:^|\n)\s*Item\s*1A[\.\:\s—–-]*Risk\s*Factors",
                    r"(?:^|\n)\s*Item\s*(?:1B|1C|2)[\.\:\s—–-]",
                )
                if item1a_block:
                    for b in _extract_risk_bullets(item1a_block.splitlines(), limit=5):
                        key_risks.append({
                            "title": b,
                            "section": "Item 1A — Risk Factors",
                            "source": f"SEC EDGAR Form 10-K (CIK {cik_pad})",
                            "filing_date": filing_date,
                            "report_date": report_date,
                            "accession_number": accn,
                            "url": doc_url,
                            "type_tag": "REPORTED",
                        })

                item7_block = _extract_section_block(
                    joined,
                    r"(?:^|\n)\s*Item\s*7[\.\:\s—–-]*Management.{0,25}Discussion\s+and\s+Analysis[^\n]*(?=\n)",
                    r"(?:^|\n)\s*Item\s*(?:7A|8)[\.\:\s—–-]",
                ) or _extract_section_block(
                    joined,
                    r"(?:^|\n)\s*Item\s*7[\.\:\s—–-]*Management.{0,25}Discussion\s+and\s+Analysis",
                    r"(?:^|\n)\s*Item\s*(?:7A|8)[\.\:\s—–-]",
                )
                if item7_block:
                    for d in _extract_mda_drivers(item7_block, limit=4):
                        thesis_drivers.append({
                            "text": d,
                            "section": "Item 7 — MD&A",
                            "source": f"SEC EDGAR Form 10-K (CIK {cik_pad})",
                            "filing_date": filing_date,
                            "report_date": report_date,
                            "accession_number": accn,
                            "url": doc_url,
                            "type_tag": "REPORTED",
                        })
        except Exception as exc:
            logger.warning(f"SEC 10-K HTML parse failed for {sym}: {exc}")

    if not key_risks and not thesis_drivers:
        note = "Automated 10-K HTML excerpt unavailable for this layout — open the official SEC EDGAR Form 10-K link directly."

    website = None
    try:
        website = yf.Ticker(sym, session=_YF_SESSION).info.get("website")
    except Exception:
        pass

    official_links = []
    if doc_url:
        official_links.append({"label": f"Latest Form 10-K ({filing_date or ''})", "url": doc_url, "source": "SEC EDGAR"})
    if index_url:
        official_links.append({"label": "SEC 10-K Filing Index", "url": index_url, "source": "SEC EDGAR"})
    if website:
        official_links.append({"label": "Official Company Website", "url": website, "source": "Company IR"})

    return {
        "symbol": sym,
        "market": "US",
        "available": bool(doc_url),
        "cik": cik_pad,
        "filing_form": "10-K",
        "filing_date": filing_date,
        "report_date": report_date,
        "accession_number": accn,
        "filing_url": doc_url,
        "index_url": index_url,
        "company_website": website,
        "key_risks": key_risks,
        "thesis_drivers": thesis_drivers,
        "official_links": official_links,
        "extraction_note": note,
        "type_tag": "REPORTED",
    }


def _fetch_bse_deep_link(isin: Optional[str], raw_symbol: str) -> Dict[str, Any]:
    """
    Resolve official per-stock BSE India URL & scrip code via BSE's official search API,
    preferring ISIN for an exact match (falling back to exact symbol match).
    """
    bse_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.bseindia.com/",
    }
    queries = []
    if isin:
        queries.append(("ISIN", str(isin).strip().upper()))
    queries.append(("SYMBOL", raw_symbol.strip().upper()))

    for mode, q in queries:
        try:
            r = requests.get(
                f"https://api.bseindia.com/Msource/1D/getQouteSearch.aspx?Type=EQ&text={q}&flag=site",
                headers=bse_headers,
                timeout=8,
            )
            if r.status_code != 200 or not r.text:
                continue
            for m in re.finditer(r"href='(/stock-share-price/[^']+)'[^>]*>(.*?)</li>", r.text, re.IGNORECASE | re.DOTALL):
                path = m.group(1)
                snippet = re.sub(r"<[^>]+>", " ", m.group(2)).upper()
                if mode == "SYMBOL" and raw_symbol.upper() not in snippet.split():
                    # Check exact symbol token inside path .../symbol/scripcode/
                    parts = [p for p in path.strip("/").split("/") if p]
                    if len(parts) < 2 or parts[-2].upper() != raw_symbol.upper():
                        continue
                code_m = re.search(r"/(\d{5,7})/?$", path)
                scrip_code = code_m.group(1) if code_m else None
                return {
                    "url": f"https://beta.bseindia.com{path}",
                    "scrip_code": scrip_code,
                    "matched_by": mode,
                }
        except Exception:
            continue
    return {"url": "https://beta.bseindia.com/", "scrip_code": None, "matched_by": None}


def _fetch_india_official_filings(symbol: str, force_refresh: bool = False) -> Dict[str, Any]:
    sym = symbol.upper().strip()
    raw = sym.replace(".NS", "").replace(".BO", "")
    ns = _nse_session()

    ann_report = None
    try:
        r = ns.get(f"https://www.nseindia.com/api/annual-reports?index=equities&symbol={raw}", timeout=8)
        if r.status_code == 200:
            rows = (r.json() or {}).get("data") or []
            if rows:
                top = rows[0]
                ann_report = {
                    "period": f"FY{top.get('fromYr', '')}-{top.get('toYr', '')}",
                    "filing_date": str(top.get("disseminationDateTime") or top.get("broadcast_dttm") or "")[:11],
                    "url": top.get("fileName"),
                    "size": top.get("attFileSize"),
                    "source": "NSE India Official Annual Report PDF",
                }
    except Exception as exc:
        logger.debug(f"NSE annual report lookup failed for {raw}: {exc}")

    shp = get_nse_shareholding_snapshot(sym, force_refresh=force_refresh)
    rec = get_ticker_record(sym) or {}
    isin = shp.get("isin") or rec.get("cik_or_isin")
    bse_info = _fetch_bse_deep_link(isin, raw)

    website = None
    try:
        website = yf.Ticker(sym, session=_YF_SESSION).info.get("website")
    except Exception:
        pass

    official_links = []
    if ann_report and ann_report.get("url"):
        official_links.append({
            "label": f"Official NSE Annual Report ({ann_report['period']})",
            "url": ann_report["url"],
            "source": f"NSE India ({ann_report['filing_date']})",
        })
    if shp.get("xbrl_url"):
        official_links.append({
            "label": f"NSE Shareholding XBRL ({shp.get('as_of_date') or 'Latest'})",
            "url": shp["xbrl_url"],
            "source": "NSE India Official XBRL",
        })
    official_links.append({
        "label": f"NSE India Equity Page ({raw})",
        "url": f"https://www.nseindia.com/get-quotes/equity?symbol={raw}",
        "source": "NSE India",
    })
    official_links.append({
        "label": f"BSE India Official ({raw} · {bse_info['scrip_code']})" if bse_info.get("scrip_code") else "BSE India Official Equity Portal",
        "url": bse_info["url"],
        "source": f"BSE India (Scrip {bse_info['scrip_code']})" if bse_info.get("scrip_code") else "BSE India",
    })
    if website:
        official_links.append({"label": "Official Corporate Website", "url": website, "source": "Company Official Site"})

    return {
        "symbol": sym,
        "market": "IN",
        "available": bool(official_links),
        "filing_form": "Annual Report (NSE/BSE)",
        "filing_date": (ann_report or {}).get("filing_date") or shp.get("as_of_date"),
        "filing_url": (ann_report or {}).get("url") or official_links[0]["url"],
        "bse_scrip_code": bse_info.get("scrip_code"),
        "bse_url": bse_info.get("url"),
        "isin": isin,
        "company_website": website,
        "nse_shareholding": shp,
        "key_risks": [],
        "thesis_drivers": [],
        "official_links": official_links,
        "extraction_note": (
            "Risk Factors and Management Discussion & Analysis (MD&A) for Indian equities are published in the "
            "official NSE Annual Report PDF and BSE/corporate links below (never fabricated when automated PDF parsing is not run)."
        ),
        "type_tag": "REPORTED",
    }


def get_filing_thesis_and_risks(symbol: str, force_refresh: bool = False) -> Dict[str, Any]:
    """Return cached or freshly extracted primary-filing thesis drivers, risk factors & official links."""
    sym = symbol.upper().strip()
    cache_key = f"THESIS_{sym}"

    if not force_refresh:
        db = SessionLocal()
        try:
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == cache_key).first()
            if row and isinstance(row.data_json, dict) and row.fetched_at and (datetime.utcnow() - row.fetched_at) < timedelta(days=7):
                return row.data_json
        except Exception:
            pass
        finally:
            db.close()

    if sym.endswith((".NS", ".BO")):
        res = _fetch_india_official_filings(sym, force_refresh=force_refresh)
    else:
        res = _fetch_us_10k_thesis(sym)

    if res.get("available"):
        db = SessionLocal()
        try:
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == cache_key).first()
            if row:
                row.data_json = res
                row.fetched_at = datetime.utcnow()
            else:
                db.add(MacroSeriesCache(series_id=cache_key, data_json=res, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

    return res
