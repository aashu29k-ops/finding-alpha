"""
Unified Multi-Market Ticker Master Ingestion Service (US & India)
=================================================================
Ingests and normalizes the complete active equity universe across US and India:
  - US (USD):
      * SEC EDGAR company_tickers_exchange.json (~10,300+ filers + 10-digit CIK + exchange)
      * Nasdaq Global Screener API (~7,300+ live price/MCap/sector/industry across NASDAQ/NYSE/AMEX)
      * Nasdaq Trader nasdaqtraded.txt (excludes ETFs/test issues; exact NASDAQ/NYSE/AMEX tags)
      * State Street SPY daily holdings  -> S&P 500 constituents
      * State Street DIA daily holdings  -> Dow Jones 30 constituents
      * State Street SPSM + Market-Cap #1001-#3000 small caps -> Russell 2000 constituents
  - India (INR):
      * NSE Official EQUITY_L.csv        -> Canonical primary SYMBOL.NS
      * BSE Official ListofScripData     -> Deduplicated via ISIN; dual-listed gets .BO alt_symbol;
                                            BSE-only gets SCRIP_ID.BO primary (cached 7 days on disk)
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import threading
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set

import requests
from sqlalchemy import or_

from database import SessionLocal, TickerMaster, SecCikMapping

logger = logging.getLogger("ticker_master")

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_CACHE_DIR = os.path.abspath(os.path.join(_BASE_DIR, "..", "cache"))
os.makedirs(_CACHE_DIR, exist_ok=True)

SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "FindingAlpha Research@findingalpha.local")
SEC_EXCHANGE_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
NASDAQ_SCREENER_API_URL = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&download=true"
NASDAQ_TRADED_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt"
SPY_HOLDINGS_XLSX_URL = "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx"
DIA_HOLDINGS_XLSX_URL = "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-dia.xlsx"
SPSM_HOLDINGS_XLSX_URL = "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spsm.xlsx"

NSE_EQUITY_CSV_URLS = [
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
]
BSE_SCRIPS_URL = "https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w?Group=&Scripcode=&industry=&segment=Equity&status=Active"

_BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "*/*",
}
_SEC_HEADERS = {
    "User-Agent": SEC_USER_AGENT,
    "Accept-Encoding": "gzip, deflate",
    "Accept": "application/json",
}

_sync_lock = threading.Lock()
_nasdaq_quotes_cache: Dict[str, Dict[str, Any]] = {}
_nasdaq_refresh_lock = threading.Lock()
_nasdaq_refreshing = False
_universe_bg_syncing = False


def _normalize_yf_us_symbol(sym: str) -> str:
    s = sym.upper().strip()
    if "." in s and not s.endswith((".NS", ".BO", ".L", ".TO")):
        s = s.replace(".", "-")
    return s


def _normalize_us_exchange(exch: Optional[str]) -> str:
    if not exch:
        return "US"
    e = exch.strip().upper()
    if "NASDAQ" in e or e in ("Q", "G", "S"):
        return "NASDAQ"
    if e in ("NYSE", "N"):
        return "NYSE"
    if "AMEX" in e or "AMERICAN" in e or e in ("A",):
        return "AMEX"
    if "ARCA" in e or e in ("P",):
        return "NYSE ARCA"
    if "CBOE" in e or "BATS" in e or e in ("Z",):
        return "CBOE"
    if "OTC" in e:
        return "OTC"
    return e


def _parse_ssga_xlsx_tickers(content: bytes) -> Set[str]:
    tickers: Set[str] = set()
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
        shared: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = [
                "".join(t.text or "" for t in si.iter() if t.tag.endswith("}t"))
                for si in root
            ]
        ws = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
        for row in ws.iter():
            if not row.tag.endswith("}row"):
                continue
            vals: List[str] = []
            for c in row:
                t = c.attrib.get("t")
                v = next((ch.text for ch in c if ch.tag.endswith("}v")), "")
                if t == "s" and v:
                    idx = int(v)
                    vals.append(shared[idx] if idx < len(shared) else "")
                else:
                    vals.append(v or "")
            if len(vals) >= 2:
                tk = _normalize_yf_us_symbol(vals[1])
                if tk and tk not in ("TICKER", "-") and len(tk) <= 8 and " " not in tk and not tk.isdigit():
                    tickers.add(tk)
    except Exception as exc:
        logger.warning(f"Failed parsing SSGA XLSX: {exc}")
    return tickers


def _fetch_ssga_etf_tickers(url: str, min_count: int = 20) -> Set[str]:
    try:
        r = requests.get(url, headers=_BROWSER_HEADERS, timeout=20)
        if r.status_code == 200:
            res = _parse_ssga_xlsx_tickers(r.content)
            if len(res) >= min_count:
                return res
    except Exception as exc:
        logger.warning(f"SSGA fetch failed ({url}): {exc}")
    return set()


def _parse_money(v: Any) -> Optional[float]:
    if v is None or v == "" or v == "NA":
        return None
    try:
        return float(str(v).replace("$", "").replace(",", "").replace("%", "").strip())
    except Exception:
        return None


def get_us_screener_snapshot_map(force_refresh: bool = False) -> Dict[str, Dict[str, Any]]:
    """
    Fetch/cache live US exchange screener snapshot from Nasdaq Global Screener API
    (~7,300+ US NYSE/NASDAQ/AMEX stocks with Price, Change %, Market Cap, Sector, Industry).
    """
    global _nasdaq_quotes_cache
    disk_path = os.path.join(_CACHE_DIR, "us_nasdaq_screener_snapshot.json")

    if not force_refresh and _nasdaq_quotes_cache:
        return _nasdaq_quotes_cache

    if not force_refresh and os.path.exists(disk_path):
        age_sec = datetime.utcnow().timestamp() - os.path.getmtime(disk_path)
        if age_sec < 3600 * 6:
            try:
                with open(disk_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if data:
                        _nasdaq_quotes_cache = data
                        return data
            except Exception:
                pass

    def _fetch_and_store():
        global _nasdaq_quotes_cache, _nasdaq_refreshing
        try:
            h = {**_BROWSER_HEADERS, "Accept": "application/json"}
            r = requests.get(NASDAQ_SCREENER_API_URL, headers=h, timeout=25)
            if r.status_code == 200:
                rows = r.json().get("data", {}).get("rows", [])
                snap: Dict[str, Dict[str, Any]] = {}
                for row in rows:
                    raw_sym = str(row.get("symbol") or "").upper().strip()
                    if not raw_sym or any(ch in raw_sym for ch in ("^", "/")):
                        continue
                    sym = _normalize_yf_us_symbol(raw_sym)
                    snap[sym] = {
                        "symbol": sym,
                        "raw_symbol": raw_sym,
                        "name": str(row.get("name") or "").strip(),
                        "price": _parse_money(row.get("lastsale")),
                        "change": _parse_money(row.get("netchange")),
                        "change_pct": _parse_money(row.get("pctchange")),
                        "volume": _parse_money(row.get("volume")),
                        "market_cap": _parse_money(row.get("marketCap")),
                        "sector": str(row.get("sector") or "").strip() or None,
                        "industry": str(row.get("industry") or "").strip() or None,
                        "country": str(row.get("country") or "United States").strip(),
                    }
                if snap:
                    _nasdaq_quotes_cache = snap
                    try:
                        with open(disk_path, "w", encoding="utf-8") as f:
                            json.dump(snap, f)
                    except Exception:
                        pass
        except Exception as exc:
            logger.warning(f"Nasdaq global screener snapshot failed: {exc}")
        finally:
            with _nasdaq_refresh_lock:
                _nasdaq_refreshing = False

    if not force_refresh:
        global _nasdaq_refreshing
        with _nasdaq_refresh_lock:
            if not _nasdaq_refreshing:
                _nasdaq_refreshing = True
                threading.Thread(target=_fetch_and_store, daemon=True).start()
        return _nasdaq_quotes_cache

    _fetch_and_store()
    return _nasdaq_quotes_cache


def _fetch_nasdaq_trader_directory() -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    try:
        r = requests.get(NASDAQ_TRADED_URL, headers=_BROWSER_HEADERS, timeout=20)
        if r.status_code == 200:
            lines = r.text.splitlines()
            if len(lines) < 2:
                return out
            headers = [h.strip() for h in lines[0].split("|")]
            idx_sym = headers.index("Symbol") if "Symbol" in headers else 1
            idx_name = headers.index("Security Name") if "Security Name" in headers else 2
            idx_exch = headers.index("Listing Exchange") if "Listing Exchange" in headers else 3
            idx_etf = headers.index("ETF") if "ETF" in headers else 5
            idx_test = headers.index("Test Issue") if "Test Issue" in headers else 7

            for line in lines[1:]:
                if line.startswith("File Creation Time"):
                    continue
                parts = line.split("|")
                if len(parts) <= max(idx_sym, idx_name, idx_exch, idx_etf, idx_test):
                    continue
                if parts[idx_test].strip().upper() == "Y":
                    continue
                raw_sym = parts[idx_sym].strip()
                if not raw_sym or any(ch in raw_sym for ch in ("$", "/", "+", "^", " ")):
                    continue
                norm_sym = _normalize_yf_us_symbol(raw_sym)
                out[norm_sym] = {
                    "raw_symbol": raw_sym,
                    "company_name": parts[idx_name].strip(),
                    "exchange": _normalize_us_exchange(parts[idx_exch].strip()),
                    "is_etf": parts[idx_etf].strip().upper() == "Y",
                }
    except Exception as exc:
        logger.warning(f"Nasdaq Trader fetch failed: {exc}")
    return out


def sync_us_universe(db) -> int:
    """Ingest full US SEC EDGAR + Nasdaq Global Screener + Index constituents into TickerMaster."""
    r_sec = requests.get(SEC_EXCHANGE_URL, headers=_SEC_HEADERS, timeout=25)
    r_sec.raise_for_status()
    sec_payload = r_sec.json()
    fields = sec_payload.get("fields", ["cik", "name", "ticker", "exchange"])
    rows = sec_payload.get("data", [])

    idx_cik = fields.index("cik")
    idx_name = fields.index("name")
    idx_tk = fields.index("ticker")
    idx_exch = fields.index("exchange")

    sp500_set = _fetch_ssga_etf_tickers(SPY_HOLDINGS_XLSX_URL, min_count=400)
    dow_set = _fetch_ssga_etf_tickers(DIA_HOLDINGS_XLSX_URL, min_count=25)
    smallcap_set = _fetch_ssga_etf_tickers(SPSM_HOLDINGS_XLSX_URL, min_count=400)
    nt_dir = _fetch_nasdaq_trader_directory()
    nq_snap = get_us_screener_snapshot_map(force_refresh=True)

    # Construct institutional Russell 2000 proxy:
    # Ranked US equities #1001..#3000 by Market Cap (excluding S&P 500) union SPSM S&P 600 Small Caps
    ranked_by_mcap = sorted(
        [(s, d.get("market_cap") or 0.0) for s, d in nq_snap.items() if (d.get("market_cap") or 0.0) > 100_000_000],
        key=lambda x: x[1],
        reverse=True,
    )
    mcap_small_mid = {s for s, _ in ranked_by_mcap[1000:3000] if s not in sp500_set}
    russell_set = (mcap_small_mid | smallcap_set) - sp500_set

    now = datetime.utcnow()
    unified: Dict[str, TickerMaster] = {}
    cik_records: Dict[str, SecCikMapping] = {}

    for row in rows:
        raw_tk = str(row[idx_tk] or "").upper().strip()
        cik_int = row[idx_cik]
        name = str(row[idx_name] or "").strip()
        sec_exch = _normalize_us_exchange(row[idx_exch])
        if not raw_tk or cik_int is None:
            continue

        cik_padded = str(int(cik_int)).zfill(10)
        sym = _normalize_yf_us_symbol(raw_tk)

        nt_info = nt_dir.get(sym)
        if nt_info and nt_info.get("is_etf"):
            continue

        snap_info = nq_snap.get(sym)
        exch = nt_info["exchange"] if (nt_info and sec_exch in ("US", "OTC")) else sec_exch
        if sec_exch not in ("US", "OTC", ""):
            exch = sec_exch

        tags: List[str] = ["US All"]
        if exch == "NASDAQ":
            tags.append("Nasdaq")
        elif exch == "NYSE":
            tags.append("NYSE")
        elif exch == "AMEX":
            tags.append("AMEX")

        if sym in sp500_set or raw_tk in sp500_set:
            tags.append("S&P 500")
        if sym in dow_set or raw_tk in dow_set:
            tags.append("Dow Jones")
        if sym in russell_set or raw_tk in russell_set:
            tags.append("Russell 2000")

        if sym not in unified:
            unified[sym] = TickerMaster(
                symbol=sym,
                raw_symbol=raw_tk,
                company_name=name or (snap_info["name"] if snap_info else None) or sym,
                market="US",
                exchange=exch,
                cik_or_isin=cik_padded,
                currency="USD",
                sector=snap_info.get("sector") if snap_info else None,
                index_tags=",".join(tags),
                alt_symbol=raw_tk if raw_tk != sym else None,
                updated_at=now,
            )

        for variant in {sym, raw_tk}:
            if variant not in cik_records:
                cik_records[variant] = SecCikMapping(
                    ticker=variant,
                    cik=cik_padded,
                    company_name=name or sym,
                    updated_at=now,
                )

    # Merge any non-ETF Nasdaq/NYSE/AMEX stocks from NasdaqTrader not in SEC map
    for sym, nt_info in nt_dir.items():
        if sym in unified or nt_info.get("is_etf"):
            continue
        exch = nt_info["exchange"]
        if exch not in ("NASDAQ", "NYSE", "AMEX"):
            continue
        snap_info = nq_snap.get(sym)
        tags = ["US All", "Nasdaq" if exch == "NASDAQ" else exch]
        if sym in sp500_set:
            tags.append("S&P 500")
        if sym in dow_set:
            tags.append("Dow Jones")
        if sym in russell_set:
            tags.append("Russell 2000")

        unified[sym] = TickerMaster(
            symbol=sym,
            raw_symbol=nt_info["raw_symbol"],
            company_name=nt_info["company_name"] or sym,
            market="US",
            exchange=exch,
            cik_or_isin=None,
            currency="USD",
            sector=snap_info.get("sector") if snap_info else None,
            index_tags=",".join(tags),
            alt_symbol=None,
            updated_at=now,
        )

    db.query(TickerMaster).filter(TickerMaster.market == "US").delete()
    db.bulk_save_objects(list(unified.values()))

    db.query(SecCikMapping).delete()
    db.bulk_save_objects(list(cik_records.values()))
    db.commit()
    return len(unified)


def _load_or_fetch_bse_scrips() -> List[Dict[str, Any]]:
    disk_path = os.path.join(_CACHE_DIR, "bse_scrips.json")
    try:
        hbse = {**_BROWSER_HEADERS, "Referer": "https://www.bseindia.com/", "Origin": "https://www.bseindia.com"}
        rb = requests.get(BSE_SCRIPS_URL, headers=hbse, timeout=20)
        if rb.status_code == 200:
            data = rb.json()
            if isinstance(data, list) and len(data) > 500:
                with open(disk_path, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                return data
    except Exception as exc:
        logger.warning(f"BSE API live fetch skipped/blocked: {exc}")

    if os.path.exists(disk_path):
        try:
            with open(disk_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def sync_india_universe(db) -> int:
    """Ingest full NSE + BSE equity lists, deduplicating dual-listed ISINs with NSE (.NS) primary."""
    now = datetime.utcnow()
    by_isin: Dict[str, TickerMaster] = {}
    no_isin_fallback: Dict[str, TickerMaster] = {}

    nse_text: Optional[str] = None
    for url in NSE_EQUITY_CSV_URLS:
        try:
            r = requests.get(url, headers=_BROWSER_HEADERS, timeout=20)
            if r.status_code == 200 and "SYMBOL" in r.text[:200]:
                nse_text = r.text
                break
        except Exception:
            continue

    if nse_text:
        reader = csv.DictReader(io.StringIO(nse_text))
        for row in reader:
            raw_sym = (row.get("SYMBOL") or "").strip().upper()
            series = (row.get(" SERIES") or row.get("SERIES") or "").strip().upper()
            name = (row.get("NAME OF COMPANY") or "").strip()
            isin = (row.get(" ISIN NUMBER") or row.get("ISIN NUMBER") or "").strip().upper()
            if not raw_sym or series not in ("EQ", "BE", "SM", "ST", "BZ", ""):
                continue
            yf_sym = f"{raw_sym}.NS"
            rec = TickerMaster(
                symbol=yf_sym,
                raw_symbol=raw_sym,
                company_name=name or raw_sym,
                market="IN",
                exchange="NSE",
                cik_or_isin=isin or None,
                currency="INR",
                sector=None,
                index_tags="India All,NSE",
                alt_symbol=None,
                updated_at=now,
            )
            if isin:
                by_isin[isin] = rec
            else:
                no_isin_fallback[yf_sym] = rec

    bse_list = _load_or_fetch_bse_scrips()
    for item in bse_list:
        status = str(item.get("Status", "")).strip().lower()
        seg = str(item.get("Segment", "")).strip().lower()
        if status != "active" or seg != "equity":
            continue
        scrip_cd = str(item.get("SCRIP_CD") or "").strip()
        scrip_id = str(item.get("scrip_id") or "").strip().upper()
        isin = str(item.get("ISIN_NUMBER") or "").strip().upper()
        name = str(item.get("Issuer_Name") or item.get("Scrip_Name") or "").strip()
        sector = str(item.get("INDUSTRY") or "").strip() or None

        bse_root = scrip_id if scrip_id else scrip_cd
        if not bse_root:
            continue
        bo_sym = f"{bse_root}.BO"

        if isin and isin in by_isin:
            existing = by_isin[isin]
            existing.alt_symbol = bo_sym
            if sector and not existing.sector:
                existing.sector = sector
            tags = set((existing.index_tags or "").split(","))
            tags.add("BSE")
            existing.index_tags = ",".join(sorted(t for t in tags if t))
        else:
            if bo_sym in no_isin_fallback:
                continue
            rec = TickerMaster(
                symbol=bo_sym,
                raw_symbol=bse_root,
                company_name=name or bse_root,
                market="IN",
                exchange="BSE",
                cik_or_isin=isin or scrip_cd,
                currency="INR",
                sector=sector,
                index_tags="India All,BSE",
                alt_symbol=scrip_cd if scrip_cd and scrip_cd != bse_root else None,
                updated_at=now,
            )
            if isin:
                by_isin[isin] = rec
            else:
                no_isin_fallback[bo_sym] = rec

    final_map: Dict[str, TickerMaster] = {}
    for rec in list(by_isin.values()) + list(no_isin_fallback.values()):
        if rec.symbol not in final_map:
            final_map[rec.symbol] = rec

    db.query(TickerMaster).filter(TickerMaster.market == "IN").delete()
    db.bulk_save_objects(list(final_map.values()))
    db.commit()
    return len(final_map)


def _bg_refresh_universe():
    global _universe_bg_syncing
    try:
        with _sync_lock:
            db = SessionLocal()
            try:
                sync_us_universe(db)
                sync_india_universe(db)
            finally:
                db.close()
    except Exception as exc:
        logger.warning(f"Background universe sync failed: {exc}")
    finally:
        _universe_bg_syncing = False


def ensure_ticker_master_synced(force: bool = False) -> Dict[str, Any]:
    global _universe_bg_syncing
    with _sync_lock:
        db = SessionLocal()
        try:
            us_count = db.query(TickerMaster).filter(TickerMaster.market == "US").count()
            in_count = db.query(TickerMaster).filter(TickerMaster.market == "IN").count()
            r2k_count = db.query(TickerMaster).filter(TickerMaster.market == "US", TickerMaster.index_tags.ilike("%Russell 2000%")).count()
            latest = db.query(TickerMaster).order_by(TickerMaster.updated_at.desc()).first()
            stale = True
            if us_count > 1000 and in_count > 500 and r2k_count > 100 and latest and latest.updated_at:
                if datetime.utcnow() - latest.updated_at < timedelta(days=7):
                    stale = False

            if not force and not stale:
                return {"us_count": us_count, "india_count": in_count, "synced": False}

            # If DB already has populated universe (e.g. from seed snapshot), refresh asynchronously
            if not force and us_count > 1000 and in_count > 500:
                if not _universe_bg_syncing:
                    _universe_bg_syncing = True
                    threading.Thread(target=_bg_refresh_universe, daemon=True).start()
                return {"us_count": us_count, "india_count": in_count, "synced": False, "bg_refresh": True}

            us_added = sync_us_universe(db)
            in_added = sync_india_universe(db)
            return {
                "us_count": us_added,
                "india_count": in_added,
                "synced": True,
                "updated_at": datetime.utcnow().isoformat(),
            }
        finally:
            db.close()


def search_tickers(
    query: str,
    market: str = "ALL",
    index_filter: Optional[str] = None,
    limit: int = 25,
) -> List[Dict[str, Any]]:
    ensure_ticker_master_synced(force=False)
    q_clean = query.strip()
    if not q_clean:
        return []

    db = SessionLocal()
    try:
        stmt = db.query(TickerMaster)
        if market in ("US", "IN"):
            stmt = stmt.filter(TickerMaster.market == market)
        if index_filter and index_filter != "ALL":
            stmt = stmt.filter(TickerMaster.index_tags.ilike(f"%{index_filter}%"))

        like_pattern = f"%{q_clean}%"
        matches = (
            stmt.filter(
                or_(
                    TickerMaster.symbol.ilike(like_pattern),
                    TickerMaster.raw_symbol.ilike(like_pattern),
                    TickerMaster.company_name.ilike(like_pattern),
                    TickerMaster.cik_or_isin.ilike(like_pattern),
                )
            )
            .limit(limit * 3)
            .all()
        )

        q_up = q_clean.upper()
        def _rank(r: TickerMaster):
            if r.symbol == q_up or r.raw_symbol == q_up:
                return (0, r.symbol)
            if r.symbol.startswith(q_up) or r.raw_symbol.startswith(q_up):
                return (1, r.symbol)
            if (r.company_name or "").upper().startswith(q_up):
                return (2, r.symbol)
            return (3, r.symbol)

        matches.sort(key=_rank)
        return [
            {
                "symbol": r.symbol,
                "raw_symbol": r.raw_symbol,
                "company_name": r.company_name,
                "market": r.market,
                "exchange": r.exchange,
                "cik_or_isin": r.cik_or_isin,
                "currency": r.currency,
                "sector": r.sector,
                "index_tags": [t for t in (r.index_tags or "").split(",") if t],
                "alt_symbol": r.alt_symbol,
            }
            for r in matches[:limit]
        ]
    finally:
        db.close()


def get_ticker_record(symbol: str) -> Optional[Dict[str, Any]]:
    ensure_ticker_master_synced(force=False)
    sym = symbol.upper().strip()
    db = SessionLocal()
    try:
        rec = (
            db.query(TickerMaster)
            .filter(or_(TickerMaster.symbol == sym, TickerMaster.raw_symbol == sym))
            .first()
        )
        if not rec:
            return None
        return {
            "symbol": rec.symbol,
            "raw_symbol": rec.raw_symbol,
            "company_name": rec.company_name,
            "market": rec.market,
            "exchange": rec.exchange,
            "cik_or_isin": rec.cik_or_isin,
            "currency": rec.currency,
            "sector": rec.sector,
            "index_tags": [t for t in (rec.index_tags or "").split(",") if t],
            "alt_symbol": rec.alt_symbol,
        }
    finally:
        db.close()


def get_universe_stats() -> Dict[str, Any]:
    ensure_ticker_master_synced(force=False)
    db = SessionLocal()
    try:
        us_total = db.query(TickerMaster).filter(TickerMaster.market == "US").count()
        nasdaq = db.query(TickerMaster).filter(TickerMaster.market == "US", TickerMaster.exchange == "NASDAQ").count()
        nyse = db.query(TickerMaster).filter(TickerMaster.market == "US", TickerMaster.exchange == "NYSE").count()
        amex = db.query(TickerMaster).filter(TickerMaster.market == "US", TickerMaster.exchange == "AMEX").count()
        sp500 = db.query(TickerMaster).filter(TickerMaster.market == "US", TickerMaster.index_tags.ilike("%S&P 500%")).count()
        dow = db.query(TickerMaster).filter(TickerMaster.market == "US", TickerMaster.index_tags.ilike("%Dow Jones%")).count()
        russell = db.query(TickerMaster).filter(TickerMaster.market == "US", TickerMaster.index_tags.ilike("%Russell 2000%")).count()

        in_total = db.query(TickerMaster).filter(TickerMaster.market == "IN").count()
        nse = db.query(TickerMaster).filter(TickerMaster.market == "IN", TickerMaster.exchange == "NSE").count()
        bse_only = db.query(TickerMaster).filter(TickerMaster.market == "IN", TickerMaster.exchange == "BSE").count()
        bse_all = db.query(TickerMaster).filter(TickerMaster.market == "IN", TickerMaster.index_tags.ilike("%BSE%")).count()

        latest = db.query(TickerMaster).order_by(TickerMaster.updated_at.desc()).first()

        return {
            "us": {
                "total": us_total,
                "nasdaq": nasdaq,
                "nyse": nyse,
                "amex": amex,
                "sp500": sp500,
                "dow": dow,
                "russell2000": russell,
            },
            "india": {
                "total": in_total,
                "nse": nse,
                "bse_only": bse_only,
                "bse_total": bse_all,
            },
            "last_updated": latest.updated_at.isoformat() if latest and latest.updated_at else None,
        }
    finally:
        db.close()
