"""
3-Statement Linked DCF Valuation & Market-Specific WACC Engine
=============================================================
Computes institutional DCF valuations dynamically linked across:
  1. Income Statement  (Revenue -> COGS -> GP -> OpEx -> EBITDA -> D&A -> EBIT -> Int -> Tax -> NI)
  2. Balance Sheet     (AR [DSO], Inventory [DIO], AP [DPO], NWC, PP&E Rollforward, Debt/Cash)
  3. Cash Flow         (NOPAT + D&A - CapEx - dNWC = Unlevered Free Cash Flow)

Market-Specific WACC:
  - US    : 10Y US Treasury (^TNX via Yahoo Finance) + User-adjustable ERP (4.5% ASSUMPTION) * Beta + After-tax Cost of Debt
  - India : User-adjustable Risk-Free Rate (7.0% ASSUMPTION) + User-adjustable ERP (6.0% ASSUMPTION) * Beta + Cost of Debt

Cross-verifies Terminal Value via BOTH Perpetuity Growth AND Exit EV/EBITDA Multiple,
bridges EV -> Equity Value (+ Cash - Debt - Minority Interest), and computes exact
Buffett Layer 1 Filters, Moat Score (0-10), Graham Number, and Margin of Safety %.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests
import yfinance as yf

from database import SessionLocal, MacroSeriesCache
from services.accounting_audit import run_accounting_sanity_checks, run_phase7_reconciliation_checks
from services.research_quality import compute_research_quality_score
from services.india_financials import fetch_india_financials
from services.provenance import make_provenance
from services.sec_edgar import (
    get_sec_company_facts,
    build_point_in_time_financials,
    get_latest_8k_guidance,
)
from services.ticker_master import get_ticker_record

logger = logging.getLogger("three_statement_dcf")

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "*/*",
})

_YIELD_CACHE: Dict[str, Any] = {}


def _safe_div(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None or b is None or b == 0:
        return None
    return a / b


def _cagr(end_val: Optional[float], start_val: Optional[float], years: int) -> Optional[float]:
    if end_val is None or start_val is None or years <= 0 or start_val <= 0 or end_val <= 0:
        return None
    try:
        return (pow(end_val / start_val, 1.0 / years) - 1.0) * 100.0
    except Exception:
        return None


def get_market_risk_free_rate(
    market: str,
    rf_override: Optional[float] = None,
    erp_override: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Fetch Risk-Free Rate from Yahoo Finance (^TNX for US) and FRED official series
    (INDIRLTLT01STM for India 10Y G-Sec, cached in MacroSeriesCache) or labeled user
    input / ASSUMPTION. Keep ERP user-adjustable and labeled ASSUMPTION.
    """
    m = market.upper()
    if m == "US":
        rf = rf_override if rf_override is not None else 0.043
        src = "User Input (ASSUMPTION)" if rf_override is not None else "ASSUMPTION (Fallback — ^TNX unavailable)"
        rf_type = "ASSUMPTION" if rf_override is not None else "ASSUMPTION"
        rf_date = datetime.utcnow().strftime("%Y-%m-%d")
        if rf_override is None:
            now_ts = time.time()
            cached = _YIELD_CACHE.get(m)
            if cached and (now_ts - cached["ts"] < 3600):
                rf = cached["data"]["risk_free_rate"]
                src = cached["data"]["source"]
                rf_type = cached["data"]["rf_type_tag"]
                rf_date = cached["data"]["rf_as_of"]
            else:
                try:
                    r = _HTTP_SESSION.get(
                        "https://query1.finance.yahoo.com/v8/finance/chart/%5ETNX?interval=1d&range=5d",
                        timeout=6,
                    )
                    if r.status_code == 200:
                        res_list = r.json().get("chart", {}).get("result", [])
                        if res_list:
                            meta = res_list[0].get("meta", {})
                            val = meta.get("regularMarketPrice")
                            if val and 0.5 <= float(val) <= 15.0:
                                rf = float(val) / 100.0
                                src = "Yahoo Finance (^TNX)"
                                rf_type = "REPORTED"
                                ts_list = res_list[0].get("timestamp") or []
                                if ts_list:
                                    rf_date = datetime.utcfromtimestamp(int(ts_list[-1])).strftime("%Y-%m-%d")
                except Exception:
                    pass
                _YIELD_CACHE[m] = {
                    "ts": now_ts,
                    "data": {"risk_free_rate": rf, "source": src, "rf_type_tag": rf_type, "rf_as_of": rf_date},
                }
        erp = erp_override if erp_override is not None else 0.045
        return {
            "risk_free_rate": rf,
            "risk_free_pct": round(rf * 100.0, 2),
            "erp": erp,
            "erp_pct": round(erp * 100.0, 2),
            "source": src,
            "rf_type_tag": rf_type,
            "rf_as_of": rf_date,
            "erp_source": "User Input (ASSUMPTION)" if erp_override is not None else "ASSUMPTION (User-adjustable default 4.5%)",
        }

    # India 10-Year G-Sec Yield from FRED (INDIRLTLT01STM, cached 7d in MacroSeriesCache) or User Input
    erp = erp_override if erp_override is not None else 0.060
    if rf_override is not None:
        return {
            "risk_free_rate": rf_override,
            "risk_free_pct": round(rf_override * 100.0, 2),
            "erp": erp,
            "erp_pct": round(erp * 100.0, 2),
            "source": "User Input (ASSUMPTION)",
            "rf_type_tag": "ASSUMPTION",
            "rf_as_of": "User Input",
            "erp_source": "User Input (ASSUMPTION)" if erp_override is not None else "ASSUMPTION (User-adjustable default 6.0%)",
        }

    now_ts = time.time()
    cached = _YIELD_CACHE.get(m)
    if cached and (now_ts - cached["ts"] < 3600):
        d = cached["data"]
        return {
            "risk_free_rate": d["risk_free_rate"],
            "risk_free_pct": round(d["risk_free_rate"] * 100.0, 2),
            "erp": erp,
            "erp_pct": round(erp * 100.0, 2),
            "source": d["source"],
            "rf_type_tag": d["rf_type_tag"],
            "rf_as_of": d["rf_as_of"],
            "erp_source": "User Input (ASSUMPTION)" if erp_override is not None else "ASSUMPTION (User-adjustable default 6.0%)",
        }

    stale_rf: Optional[float] = None
    stale_dt: Optional[str] = None
    stale_src: Optional[str] = None
    db = SessionLocal()
    try:
        row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == "INDIA_10Y_GSEC").first()
        if row and isinstance(row.data_json, dict) and row.data_json.get("rate"):
            stale_rf = float(row.data_json["rate"])
            stale_dt = str(row.data_json.get("date") or "")
            stale_src = f"FRED Series INDIRLTLT01STM — India 10Y G-Sec ({stale_dt})"
            if row.fetched_at and (datetime.utcnow() - row.fetched_at) < timedelta(days=7):
                _YIELD_CACHE[m] = {
                    "ts": now_ts,
                    "data": {"risk_free_rate": stale_rf, "source": stale_src, "rf_type_tag": "REPORTED", "rf_as_of": stale_dt},
                }
                return {
                    "risk_free_rate": stale_rf,
                    "risk_free_pct": round(stale_rf * 100.0, 2),
                    "erp": erp,
                    "erp_pct": round(erp * 100.0, 2),
                    "source": stale_src,
                    "rf_type_tag": "REPORTED",
                    "rf_as_of": stale_dt,
                    "erp_source": "User Input (ASSUMPTION)" if erp_override is not None else "ASSUMPTION (User-adjustable default 6.0%)",
                }
    except Exception:
        pass
    finally:
        db.close()

    rf: Optional[float] = None
    rf_date: str = ""
    rf_src: str = ""
    rf_type = "REPORTED"
    try:
        fred_url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=INDIRLTLT01STM&cosd=2024-01-01"
        r = _HTTP_SESSION.get(fred_url, timeout=8)
        if r.status_code == 200 and r.text:
            lines = [ln.strip() for ln in r.text.strip().splitlines() if ln.strip() and not ln.strip().endswith(".")]
            if len(lines) >= 2 and "," in lines[-1]:
                dt_str, val_str = lines[-1].split(",", 1)
                v = float(val_str) / 100.0
                if 0.02 <= v <= 0.15:
                    rf = round(v, 4)
                    rf_date = dt_str.strip()
                    rf_src = f"FRED Series INDIRLTLT01STM — India 10Y G-Sec ({rf_date})"
    except Exception:
        pass

    if rf is not None:
        db = SessionLocal()
        try:
            payload = {"rate": rf, "source": f"FRED INDIRLTLT01STM ({rf_date})", "date": rf_date}
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == "INDIA_10Y_GSEC").first()
            if row:
                row.data_json = payload
                row.fetched_at = datetime.utcnow()
            else:
                db.add(MacroSeriesCache(series_id="INDIA_10Y_GSEC", data_json=payload, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    elif stale_rf is not None:
        rf = stale_rf
        rf_date = stale_dt or "Cached"
        rf_src = stale_src or f"FRED Series INDIRLTLT01STM ({rf_date})"
    else:
        rf = 0.070
        rf_date = "Model Input"
        rf_src = "ASSUMPTION (Fallback 7.0% — FRED INDIRLTLT01STM unavailable)"
        rf_type = "ASSUMPTION"

    _YIELD_CACHE[m] = {
        "ts": now_ts,
        "data": {"risk_free_rate": rf, "source": rf_src, "rf_type_tag": rf_type, "rf_as_of": rf_date},
    }
    return {
        "risk_free_rate": rf,
        "risk_free_pct": round(rf * 100.0, 2),
        "erp": erp,
        "erp_pct": round(erp * 100.0, 2),
        "source": rf_src,
        "rf_type_tag": rf_type,
        "rf_as_of": rf_date,
        "erp_source": "User Input (ASSUMPTION)" if erp_override is not None else "ASSUMPTION (User-adjustable default 6.0%)",
    }


def _fetch_yf_consensus(ticker_obj: yf.Ticker) -> Dict[str, Any]:
    """Extract revenue_estimate consensus from Yahoo Finance (ESTIMATE with analyst count & date)."""
    out: Dict[str, Any] = {"available": False, "as_of": datetime.utcnow().strftime("%Y-%m-%d"), "source": "Yahoo Finance (Analyst Estimates)", "type_tag": "ESTIMATE"}
    try:
        rev_est = ticker_obj.revenue_estimate
        if rev_est is not None and not rev_est.empty:
            out["available"] = True
            for period_key in ("0q", "+1q", "0y", "+1y"):
                if period_key in rev_est.index:
                    row = rev_est.loc[period_key]
                    avg_v = row.get("avg")
                    low_v = row.get("low")
                    high_v = row.get("high")
                    n_an = row.get("numberOfAnalysts")
                    g_v = row.get("growth")
                    out[period_key] = {
                        "avg": float(avg_v) if avg_v is not None and not math.isnan(float(avg_v)) else None,
                        "low": float(low_v) if low_v is not None and not math.isnan(float(low_v)) else None,
                        "high": float(high_v) if high_v is not None and not math.isnan(float(high_v)) else None,
                        "analysts": int(n_an) if n_an is not None and not math.isnan(float(n_an)) else None,
                        "growth": float(g_v) if g_v is not None and not math.isnan(float(g_v)) else None,
                    }
    except Exception:
        pass
    return out


def _fetch_us_quote_and_beta(symbol: str) -> Dict[str, Any]:
    """Fetch current US price, market cap, beta, shares, EPS & revenue consensus strictly from Yahoo Finance."""
    sym = symbol.upper().strip()
    price = mcap = sector = industry = beta = yf_shares = None
    trailing_eps = forward_eps = trailing_pe = forward_pe = analyst_opinions = None
    price_as_of = datetime.utcnow().strftime("%Y-%m-%d")
    consensus: Dict[str, Any] = {"available": False}

    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range=5d"
        r = _HTTP_SESSION.get(url, timeout=6)
        if r.status_code == 200:
            res = r.json().get("chart", {}).get("result", [])
            if res:
                meta = res[0].get("meta", {})
                if meta.get("regularMarketPrice") is not None:
                    price = float(meta["regularMarketPrice"])
                ts_list = res[0].get("timestamp") or []
                if ts_list:
                    price_as_of = datetime.utcfromtimestamp(int(ts_list[-1])).strftime("%Y-%m-%d")
    except Exception:
        pass

    try:
        t = yf.Ticker(sym, session=_HTTP_SESSION)
        info = t.info or {}
        if not price:
            price = info.get("currentPrice") or info.get("regularMarketPrice")
        if info.get("marketCap") is not None:
            mcap = float(info["marketCap"])
        if info.get("beta") is not None:
            beta = float(info["beta"])
        if info.get("sharesOutstanding") is not None:
            yf_shares = float(info["sharesOutstanding"])
        sector = info.get("sector")
        industry = info.get("industry")
        trailing_eps = float(info["trailingEps"]) if info.get("trailingEps") is not None else None
        forward_eps = float(info["forwardEps"]) if info.get("forwardEps") is not None else None
        trailing_pe = float(info["trailingPE"]) if info.get("trailingPE") is not None else None
        forward_pe = float(info["forwardPE"]) if info.get("forwardPE") is not None else None
        analyst_opinions = int(info["numberOfAnalystOpinions"]) if info.get("numberOfAnalystOpinions") is not None else None
        consensus = _fetch_yf_consensus(t)
    except Exception:
        pass

    return {
        "price": float(price) if price is not None else None,
        "price_as_of": price_as_of,
        "market_cap": mcap,
        "beta": beta,
        "yf_shares": yf_shares,
        "sector": sector,
        "industry": industry,
        "trailing_eps": trailing_eps,
        "forward_eps": forward_eps,
        "trailing_pe": trailing_pe,
        "forward_pe": forward_pe,
        "analyst_opinions": analyst_opinions,
        "consensus": consensus,
    }


FINANCIAL_KEYWORDS = {"bank", "insurance", "financial services", "capital markets", "credit services", "mortgage"}


def _is_financial(sector: Optional[str], industry: Optional[str]) -> bool:
    txt = f"{sector or ''} {industry or ''}".lower()
    return any(k in txt for k in FINANCIAL_KEYWORDS)


def build_three_statement_dcf_model(
    symbol: str,
    discount_rate_override: Optional[float] = None,
    terminal_growth_override: Optional[float] = None,
    exit_multiple_override: Optional[float] = None,
    rf_override: Optional[float] = None,
    beta_override: Optional[float] = None,
    erp_override: Optional[float] = None,
    cost_of_debt_override: Optional[float] = None,
    debt_weight_override: Optional[float] = None,
    year1_rev_override: Optional[float] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Build the Linked 3-Statement DCF, WACC breakdown, Reconciliation Checks,
    Moat Scorecard, and Buffet Layer 1 Hard Filters for US (SEC EDGAR + Yahoo Finance)
    or India (Yahoo Finance Ind-AS) equities with complete Phase 1 provenance.
    """
    sym = symbol.upper().strip()
    rec = get_ticker_record(sym)
    ytd_info: Dict[str, Any] = {"quarters_reported": 0, "remaining_quarters": 0}
    guidance_8k: Dict[str, Any] = {"available": False, "source": "SEC EDGAR 8-K (Item 2.02)", "note": "Not applicable"}
    q_info: Dict[str, Any] = {}
    consensus: Dict[str, Any] = {"available": False}
    latest_accn: Optional[str] = None
    price_as_of: str = datetime.utcnow().strftime("%Y-%m-%d")
    restatement_info: Dict[str, Any] = {"has_amendments": False, "amendment_count": 0, "restated_annual_periods": []}

    # Determine market (IN if .NS/.BO or market=='IN')
    if sym.endswith((".NS", ".BO")) or (rec and rec.get("market") == "IN"):
        market = "IN"
        currency = "INR"
        currency_symbol = "₹"
        raw_stmt = fetch_india_financials(sym, force_refresh=force_refresh)
        if not raw_stmt.get("is_india_filer"):
            return {
                "symbol": sym,
                "market": "IN",
                "currency": "INR",
                "available": False,
                "sec_status": "Non-SEC Filer (Ind-AS)",
                "error": raw_stmt.get("error") or "No Ind-AS financial statements available.",
                "market_price": raw_stmt.get("market_price"),
            }
        annual = raw_stmt["annual"]
        ttm = raw_stmt["ttm"]
        price = raw_stmt.get("market_price")
        yf_mcap = raw_stmt.get("yf_market_cap")
        beta = raw_stmt.get("beta")
        yf_shares = ttm.get("diluted_shares")
        sector = raw_stmt.get("sector") or (rec.get("sector") if rec else None)
        industry = raw_stmt.get("industry")
        entity_name = raw_stmt.get("entity_name") or sym
        filing_source = raw_stmt.get("filing_source") or "Yahoo Finance (Ind-AS Annual Statements)"
        latest_filing_date = raw_stmt.get("latest_filed_date")
        cik_or_isin = raw_stmt.get("isin") or (rec.get("cik_or_isin") if rec else None)
        promoter_holding_pct = raw_stmt.get("promoter_holding_pct")
        div_yield_pct = raw_stmt.get("dividend_yield_pct")
        q_info = {
            "trailing_eps": raw_stmt.get("trailing_eps"),
            "forward_eps": raw_stmt.get("forward_eps"),
            "trailing_pe": raw_stmt.get("trailing_pe"),
            "forward_pe": raw_stmt.get("forward_pe"),
            "analyst_opinions": raw_stmt.get("analyst_opinions"),
        }
    else:
        market = "US"
        currency = "USD"
        currency_symbol = "$"
        q_info = _fetch_us_quote_and_beta(sym)
        price_as_of = q_info.get("price_as_of") or price_as_of
        consensus = q_info.get("consensus") or {"available": False}
        facts = get_sec_company_facts(sym, force_refresh=force_refresh)
        if not facts.get("is_sec_filer"):
            return {
                "symbol": sym,
                "market": "US",
                "currency": "USD",
                "available": False,
                "sec_status": "Non-SEC Filer",
                "error": f"No SEC EDGAR CompanyFacts filing available for {sym}.",
                "market_price": q_info.get("price"),
            }
        pit = build_point_in_time_financials(facts)
        annual = pit["annual"]
        ttm = pit["ttm"]
        ytd_info = pit.get("ytd") or ytd_info
        price = q_info.get("price")
        yf_mcap = q_info.get("market_cap")
        beta = q_info.get("beta")
        yf_shares = q_info.get("yf_shares")
        sector = q_info.get("sector") or (rec.get("sector") if rec else None)
        industry = q_info.get("industry")
        entity_name = pit.get("entity_name") or (rec.get("company_name") if rec else sym)
        filing_source = "SEC EDGAR 10-K / 10-Q"
        latest_filing_date = pit.get("latest_filed_date")
        latest_accn = pit.get("latest_accn") or ttm.get("latest_accn")
        cik_or_isin = pit.get("cik")
        restatement_info = pit.get("restatement_info") or restatement_info
        promoter_holding_pct = None
        div_yield_pct = None
        guidance_8k = get_latest_8k_guidance(cik_or_isin, sym, force_refresh=force_refresh)

    # 1. Automated Accounting Sanity Checks (Audit Gate)
    audit_gate = run_accounting_sanity_checks(
        annual_rows=annual,
        ttm=ttm,
        filing_source=filing_source,
        latest_filing_date=latest_filing_date,
        market_price=price,
        yf_market_cap=yf_mcap,
        yf_shares=yf_shares,
    )
    diluted_shares = audit_gate.get("recommended_shares") or ttm.get("diluted_shares")
    if market == "US" and sym in ("BRK-B", "BRK.B") and diluted_shares and diluted_shares < 10_000_000:
        diluted_shares = diluted_shares * 1500.0

    # Market Cap in native currency (USD or INR): keep aligned to Price × Diluted Shares
    if price and diluted_shares:
        market_cap = float(price) * float(diluted_shares)
        market_cap_basis = "Calculated (Spot Price × Diluted Shares)"
    else:
        market_cap = yf_mcap
        market_cap_basis = "Yahoo Finance Market Cap"
    is_fin = _is_financial(sector, industry)

    # 2. Historical 5-Year Baseline Drivers & Side-by-Side Comparison (Simple vs Rev-Weighted vs FY vs TTM)
    last5 = annual[-5:]
    tax_rates = [r["effective_tax_rate"] for r in last5 if r.get("effective_tax_rate") is not None]

    # NWC Driver Days (DSO, DIO, DPO)
    dsos, dios, dpos = [], [], []
    for r in last5:
        rev_r = r.get("revenue")
        cogs_r = r.get("cost_of_revenue")
        if rev_r and rev_r > 0 and r.get("accounts_receivable") is not None:
            dsos.append(min(180.0, max(0.0, (r["accounts_receivable"] / rev_r) * 365.0)))
        if cogs_r and cogs_r > 0:
            if r.get("inventory") is not None:
                dios.append(min(240.0, max(0.0, (r["inventory"] / cogs_r) * 365.0)))
            if r.get("accounts_payable") is not None:
                dpos.append(min(240.0, max(0.0, (r["accounts_payable"] / cogs_r) * 365.0)))

    avg_tax_rate = sum(tax_rates) / len(tax_rates) if tax_rates else (0.25 if market == "IN" else 0.21)
    avg_dso = sum(dsos) / len(dsos) if dsos else 35.0
    avg_dio = sum(dios) / len(dios) if dios else 0.0
    avg_dpo = sum(dpos) / len(dpos) if dpos else 35.0

    # Per-year & 5Y/10Y Ratios (ROE, ROIC/ROCE, D/E, Interest Coverage, CAGRs)
    roes, roics, fcfs_5y = [], [], []
    enriched_annual: List[Dict[str, Any]] = []
    for r in annual:
        ni = r.get("net_income")
        eq = r.get("stockholders_equity")
        ebit = r.get("operating_income")
        debt = r.get("total_debt") or 0.0
        cash = r.get("cash_and_equivalents") or 0.0
        ta = r.get("total_assets")
        cl = r.get("current_liabilities")
        tx = r.get("effective_tax_rate") if r.get("effective_tax_rate") is not None else avg_tax_rate
        fcf_r = r.get("free_cash_flow")

        roe_r = (_safe_div(ni, eq) * 100.0) if (ni is not None and eq and eq > 0) else None
        roic_r = None
        if ebit is not None and eq is not None:
            ic = debt + eq - cash
            if ic > 0:
                roic_r = (ebit * (1.0 - tx) / ic) * 100.0
        if roic_r is None and ebit is not None and ta is not None and cl is not None and (ta - cl) > 0:
            roic_r = (ebit / (ta - cl)) * 100.0

        de_r = _safe_div(r.get("total_debt"), eq) if (r.get("total_debt") is not None and eq and eq > 0) else None
        icov_r = _safe_div(ebit, r.get("interest_expense")) if (ebit is not None and r.get("interest_expense") and r["interest_expense"] > 0) else None
        cr_r = _safe_div(r.get("current_assets"), cl) if (r.get("current_assets") is not None and cl and cl > 0) else None

        enriched_annual.append({
            **r,
            "roe_pct": round(roe_r, 2) if roe_r is not None else None,
            "roic_pct": round(roic_r, 2) if roic_r is not None else None,
            "debt_to_equity": round(de_r, 3) if de_r is not None else None,
            "interest_coverage": round(icov_r, 2) if icov_r is not None else None,
            "current_ratio": round(cr_r, 2) if cr_r is not None else None,
        })

    for r in enriched_annual[-5:]:
        if r.get("roe_pct") is not None:
            roes.append(r["roe_pct"])
        if r.get("roic_pct") is not None:
            roics.append(r["roic_pct"])
        if r.get("free_cash_flow") is not None:
            fcfs_5y.append(r["free_cash_flow"])

    roe_5y_avg = (sum(roes) / len(roes)) if roes else None
    roic_5y_avg = (sum(roics) / len(roics)) if roics else None
    roic_10y_vals = [r["roic_pct"] for r in enriched_annual[-10:] if r.get("roic_pct") is not None]
    roic_10y_avg_strict = (sum(roic_10y_vals) / len(roic_10y_vals)) if roic_10y_vals else None
    roic_10y_avg = roic_10y_avg_strict if roic_10y_avg_strict is not None else roic_5y_avg
    roic_latest = next((r["roic_pct"] for r in reversed(enriched_annual) if r.get("roic_pct") is not None), None)

    def _span_cagr(key: str, target_yrs: int) -> Optional[float]:
        valid = [(r["fiscal_year"], r[key]) for r in enriched_annual if r.get(key) is not None]
        if len(valid) < 2:
            return None
        end_yr, end_v = valid[-1]
        best = None
        best_diff = 999
        for yr, v in valid[:-1]:
            span = end_yr - yr
            if span >= max(2, target_yrs - 2):
                d = abs(span - target_yrs)
                if d < best_diff:
                    best_diff = d
                    best = (yr, v)
        if not best:
            best = valid[0]
        return _cagr(end_v, best[1], max(1, end_yr - best[0]))

    rev_cagr_5y = _span_cagr("revenue", 5)
    rev_cagr_10y = _span_cagr("revenue", 10)
    ni_cagr_5y = _span_cagr("net_income", 5)
    fcf_cagr_5y = _span_cagr("free_cash_flow", 5)

    latest_ann = enriched_annual[-1] if enriched_annual else {}

    # Quantitative Moat Evidence Metrics (Phase 3)
    roic_trend = "Insufficient Data"
    roic_trend_delta_pp = None
    if len(roics) >= 2:
        mid_r = max(1, len(roics) // 2)
        early_roic = sum(roics[:mid_r]) / len(roics[:mid_r])
        late_roic = sum(roics[mid_r:]) / len(roics[mid_r:])
        roic_trend_delta_pp = round(late_roic - early_roic, 2)
        if roic_trend_delta_pp >= 2.0:
            roic_trend = "Expanding"
        elif roic_trend_delta_pp <= -2.0:
            roic_trend = "Contracting"
        else:
            roic_trend = "Stable"

    gm_list_5y = [
        (float(r["gross_profit"]) / float(r["revenue"])) * 100.0
        for r in last5
        if r.get("gross_profit") is not None and r.get("revenue") and float(r["revenue"]) > 0
    ]
    gross_margin_std_5y_pct = None
    if len(gm_list_5y) >= 3:
        gm_mu = sum(gm_list_5y) / len(gm_list_5y)
        gross_margin_std_5y_pct = round(math.sqrt(sum((x - gm_mu) ** 2 for x in gm_list_5y) / len(gm_list_5y)), 2)

    rd_val = ttm.get("rd_expense")
    rd_rev = ttm.get("revenue")
    if rd_val is None or not rd_rev:
        rd_val = latest_ann.get("rd_expense")
        rd_rev = latest_ann.get("revenue")
    rd_intensity_pct = round((float(rd_val) / float(rd_rev)) * 100.0, 2) if (rd_val is not None and rd_rev and float(rd_rev) > 0) else None

    reinv_rows = [
        r for r in last5
        if r.get("operating_income") is not None and r.get("capex") is not None and r.get("depreciation_amortization") is not None
    ]
    reinvestment_rate_pct = None
    reinvestment_basis = None
    if reinv_rows:
        nopat_sum = sum(
            float(r["operating_income"]) * (1.0 - (r.get("effective_tax_rate") if r.get("effective_tax_rate") is not None else avg_tax_rate))
            for r in reinv_rows
        )
        net_reinv_sum = sum(max(0.0, float(r["capex"]) - float(r["depreciation_amortization"])) for r in reinv_rows)
        if nopat_sum > 0:
            reinvestment_rate_pct = round((net_reinv_sum / nopat_sum) * 100.0, 1)
            reinvestment_basis = "Net CapEx (CapEx - D&A) ÷ NOPAT (5Y)"
    if reinvestment_rate_pct is None:
        ocf_cap_rows = [r for r in last5 if r.get("capex") is not None and r.get("operating_cash_flow") is not None]
        if ocf_cap_rows and sum(float(r["operating_cash_flow"]) for r in ocf_cap_rows) > 0:
            reinvestment_rate_pct = round(
                (sum(float(r["capex"]) for r in ocf_cap_rows) / sum(float(r["operating_cash_flow"]) for r in ocf_cap_rows)) * 100.0,
                1,
            )
            reinvestment_basis = "Gross CapEx ÷ Operating Cash Flow (5Y)"

    fcf_conv_rows = [r for r in last5 if r.get("free_cash_flow") is not None and r.get("net_income") is not None]
    fcf_conversion_pct = None
    if len(fcf_conv_rows) >= 2:
        ni_sum_5y = sum(float(r["net_income"]) for r in fcf_conv_rows)
        if ni_sum_5y > 0:
            fcf_conversion_pct = round((sum(float(r["free_cash_flow"]) for r in fcf_conv_rows) / ni_sum_5y) * 100.0, 1)

    # Latest solvency & cash balances (explicitly documenting marketable securities)
    base_period = ttm.get("period_label") or f"FY{latest_ann.get('fiscal_year')} ({latest_ann.get('period_end')})"
    ttm_eq = ttm.get("stockholders_equity") or latest_ann.get("stockholders_equity")
    ttm_debt = ttm.get("total_debt") if ttm.get("total_debt") is not None else (latest_ann.get("total_debt") or 0.0)
    ttm_cash_only = ttm.get("cash_and_equivalents") if ttm.get("cash_and_equivalents") is not None else (latest_ann.get("cash_and_equivalents") or 0.0)
    ttm_cash = (
        ttm.get("cash_and_marketable_securities")
        if ttm.get("cash_and_marketable_securities") is not None
        else ttm_cash_only
    )
    cash_definition = ttm.get("cash_definition") or "Cash & cash equivalents only"
    cash_type_tag = ttm.get("cash_type_tag") or "REPORTED"
    ttm_mi = ttm.get("minority_interest") if ttm.get("minority_interest") is not None else (latest_ann.get("minority_interest") or 0.0)
    ttm_ebit = ttm.get("operating_income") if ttm.get("operating_income") is not None else latest_ann.get("operating_income")
    ttm_int = ttm.get("interest_expense") if ttm.get("interest_expense") is not None else latest_ann.get("interest_expense")
    ttm_rev = ttm.get("revenue") or latest_ann.get("revenue")

    de_ratio = _safe_div(ttm_debt, ttm_eq) if (ttm_debt is not None and ttm_eq and ttm_eq > 0) else None
    debt_free = bool(ttm_ebit and ttm_ebit > 0 and (ttm_debt or 0) == 0 and not (ttm_int and ttm_int > 0))
    int_cov = _safe_div(ttm_ebit, ttm_int) if (ttm_ebit is not None and ttm_int and ttm_int > 0) else None
    curr_ratio = _safe_div(ttm.get("current_assets"), ttm.get("current_liabilities"))
    # Strict Phase 1 rule: compute all TTM margins from the EXACT SAME TTM revenue & period
    gp_margin_ttm_pct = (_safe_div(ttm.get("gross_profit"), ttm_rev) * 100.0) if (ttm.get("gross_profit") is not None and ttm_rev) else None
    op_margin_pct = (_safe_div(ttm_ebit, ttm_rev) * 100.0) if (ttm_ebit is not None and ttm_rev) else None
    ebitda_margin_ttm_pct = (_safe_div(ttm.get("ebitda"), ttm_rev) * 100.0) if (ttm.get("ebitda") is not None and ttm_rev) else None
    fcf_margin_pct = (_safe_div(ttm.get("free_cash_flow"), ttm_rev) * 100.0) if (ttm.get("free_cash_flow") is not None and ttm_rev) else None

    # 3. Market-Specific WACC Build (editable per-input + Beta > 1.50 flag)
    rf_info = get_market_risk_free_rate(market, rf_override=rf_override, erp_override=erp_override)
    rf = rf_info["risk_free_rate"]
    erp = rf_info["erp"]

    raw_beta = float(beta) if (beta is not None and float(beta) > 0) else None
    if beta_override is not None and beta_override > 0:
        eff_beta = float(beta_override)
        beta_source_txt = "User Input (ASSUMPTION)"
    elif raw_beta is not None:
        eff_beta = raw_beta
        beta_source_txt = "Yahoo Finance (5Y Monthly)"
    else:
        eff_beta = 1.0
        beta_source_txt = "ASSUMPTION (Fallback 1.00 — Beta unavailable)"

    beta_high_flag = bool(eff_beta > 1.5)
    beta_low_flag = bool(eff_beta < 0.5)
    if beta_high_flag:
        beta_flag_note = (
            f"Beta ({eff_beta:.2f}) exceeds 1.50 — elevated historical volatility increases Cost of Equity and valuation sensitivity."
        )
    elif beta_low_flag:
        beta_flag_note = (
            f"Beta ({eff_beta:.2f}) is below 0.50 — unusually low Yahoo Finance 5Y beta lowers Cost of Equity and raises Perpetuity IV sensitivity; consider applying a Beta override below."
        )
    else:
        beta_flag_note = None
    cost_of_equity = rf + eff_beta * erp

    if cost_of_debt_override is not None:
        pre_tax_kd = max(0.0, min(0.25, float(cost_of_debt_override)))
        kd_source_txt = "User Input (ASSUMPTION)"
    elif ttm_int and ttm_debt and ttm_debt > 0:
        raw_kd = _safe_div(ttm_int, ttm_debt)
        pre_tax_kd = max(rf, min(0.18, raw_kd or (rf + 0.015)))
        kd_source_txt = "Calculated (TTM Interest Expense ÷ Total Debt, floored at Rf)"
    else:
        pre_tax_kd = rf + 0.015
        kd_source_txt = "ASSUMPTION (Rf + 150 bps credit spread — no debt/interest reported)"
    after_tax_kd = pre_tax_kd * (1.0 - avg_tax_rate)

    if debt_weight_override is not None:
        w_d = max(0.0, min(0.90, float(debt_weight_override)))
        w_e = 1.0 - w_d
        weights_source_txt = "User Input (ASSUMPTION)"
    else:
        eq_weight = market_cap if (market_cap and market_cap > 0) else (ttm_eq or 1.0)
        debt_weight = ttm_debt or 0.0
        total_cap = max(1.0, eq_weight + debt_weight)
        w_e = eq_weight / total_cap
        w_d = debt_weight / total_cap
        weights_source_txt = "Market Cap vs Filing Total Debt"

    computed_wacc = max(0.065, min(0.22, w_e * cost_of_equity + w_d * after_tax_kd))
    wacc = discount_rate_override if discount_rate_override is not None else computed_wacc

    # Terminal Perpetuity Growth benchmarked against Risk-Free Rate / Long-Term Nominal GDP
    nominal_gdp_cap_pct = 4.5 if market == "US" else 9.0
    max_term_g = min(0.035, rf - 0.005) if market == "US" else min(0.055, rf - 0.01)
    default_term_g = max(0.02, min(max_term_g, 0.025 if market == "US" else 0.045))
    term_g = min(wacc - 0.015, terminal_growth_override if terminal_growth_override is not None else default_term_g)
    term_g = max(0.01, term_g)

    # 3b. Operating Driver Comparison Table (Simple 5Y Mean vs Rev-Weighted 5Y Mean vs Latest FY vs TTM vs Model 5Y Fade)
    def _driver_stats(num_key: str, default_pct: float) -> Dict[str, Any]:
        pairs = [
            (float(r[num_key]), float(r["revenue"]))
            for r in last5
            if r.get(num_key) is not None and r.get("revenue") and float(r["revenue"]) > 0
        ]
        simple = (sum((v / rv) * 100.0 for v, rv in pairs) / len(pairs)) if pairs else None
        tot_rv = sum(rv for _, rv in pairs)
        rev_w = (sum(v for v, _ in pairs) / tot_rv * 100.0) if (pairs and tot_rv > 0) else None

        lat_v = latest_ann.get(num_key)
        lat_rv = latest_ann.get("revenue")
        latest_fy_v = (float(lat_v) / float(lat_rv) * 100.0) if (lat_v is not None and lat_rv and float(lat_rv) > 0) else None

        ttm_v = ttm.get(num_key)
        ttm_pct_v = (float(ttm_v) / float(ttm_rev) * 100.0) if (ttm_v is not None and ttm_rev and float(ttm_rev) > 0) else None

        start_pct = ttm_pct_v if ttm_pct_v is not None else (latest_fy_v if latest_fy_v is not None else (rev_w if rev_w is not None else default_pct))
        long_run_pct = rev_w if rev_w is not None else (simple if simple is not None else start_pct)
        return {
            "simple_5y_mean_pct": round(simple, 2) if simple is not None else None,
            "rev_weighted_5y_mean_pct": round(rev_w, 2) if rev_w is not None else None,
            "latest_fy_pct": round(latest_fy_v, 2) if latest_fy_v is not None else None,
            "ttm_pct": round(ttm_pct_v, 2) if ttm_pct_v is not None else None,
            "model_start_pct": round(start_pct, 2),
            "model_long_run_pct": round(long_run_pct, 2),
        }

    gp_drv = _driver_stats("gross_profit", 40.0)
    ebitda_drv = _driver_stats("ebitda", 22.0)
    ebit_drv = _driver_stats("operating_income", 18.0)
    da_drv = _driver_stats("depreciation_amortization", 4.0)
    capex_drv = _driver_stats("capex", da_drv["model_start_pct"])

    # Maintain backward-compat averages aligned with 5Y Rev-Weighted Mean / Faded Model
    avg_gp_margin = gp_drv["model_long_run_pct"] / 100.0
    avg_ebitda_margin = ebitda_drv["model_long_run_pct"] / 100.0
    avg_da_pct = da_drv["model_long_run_pct"] / 100.0
    avg_capex_pct = capex_drv["model_long_run_pct"] / 100.0

    # Growth-linked CapEx intensity (Excess CapEx over D&A per $1 of historical revenue growth)
    excess_capex_sum = 0.0
    pos_rev_delta_sum = 0.0
    valid_cap_rows = [
        r for r in last5
        if r.get("capex") is not None and r.get("depreciation_amortization") is not None and r.get("revenue") and r["revenue"] > 0
    ]
    for r in valid_cap_rows:
        excess_capex_sum += max(0.0, float(r["capex"]) - float(r["depreciation_amortization"]))
    for i in range(1, len(valid_cap_rows)):
        pos_rev_delta_sum += max(0.0, float(valid_cap_rows[i]["revenue"]) - float(valid_cap_rows[i - 1]["revenue"]))
    if pos_rev_delta_sum > 0 and excess_capex_sum > 0:
        growth_capex_per_dollar_rev = min(0.35, max(0.0, excess_capex_sum / pos_rev_delta_sum))
    else:
        growth_capex_per_dollar_rev = min(0.25, max(0.0, (capex_drv["model_start_pct"] - da_drv["model_start_pct"]) / 100.0))

    driver_comparison = {
        "rows": [
            {"metric": "Gross Margin %", **gp_drv, "fade_rule": "Linear 5Y fade: Latest TTM/FY (Yr 1) → 5Y Rev-Weighted Mean (Yr 5)"},
            {"metric": "EBITDA Margin %", **ebitda_drv, "fade_rule": "Linear 5Y fade: Latest TTM/FY (Yr 1) → 5Y Rev-Weighted Mean (Yr 5)"},
            {"metric": "Operating Margin %", **ebit_drv, "fade_rule": "Derived as Faded EBITDA Margin - Faded D&A %"},
            {"metric": "D&A % of Revenue", **da_drv, "fade_rule": "Linear 5Y fade: Latest TTM/FY (Yr 1) → 5Y Rev-Weighted Mean (Yr 5)"},
            {"metric": "CapEx % of Revenue", **capex_drv, "fade_rule": f"Maintenance CapEx + Growth CapEx ({round(growth_capex_per_dollar_rev * 100.0, 2)}% of ΔRevenue)"},
        ],
        "verdict_driver_basis": (
            "Base Case linearly fades Gross Margin, EBITDA Margin, and D&A % of Revenue over Years 1–5 from "
            "latest TTM (or latest FY when TTM unavailable) toward the 5-Year Revenue-Weighted Mean, while CapEx and Working Capital scale with revenue growth. "
            "This faded Base Case path drives the valuation range."
        ),
        "growth_capex_per_dollar_rev_pct": round(growth_capex_per_dollar_rev * 100.0, 2),
        "type_tag": "CALCULATED / ASSUMPTION",
    }

    # 4. Linked 3-Statement Forecast (Base Year = TTM; Year 1 anchored to YTD + 8-K + Yahoo Consensus)
    base_rev = ttm_rev
    hist_g = ((rev_cagr_5y or 8.0) / 100.0) * 0.85
    stage1_rev_g = max(0.02, min(0.18 if market == "IN" else 0.15, hist_g))

    ytd_rev = ytd_info.get("revenue") if ytd_info.get("quarters_reported") else None
    guided_q_rev = guidance_8k.get("guided_revenue") if guidance_8k.get("available") else None
    q_rep = int(ytd_info.get("quarters_reported") or 0)
    rem_q = int(ytd_info.get("remaining_quarters") or 0)
    ytd_plus_guided_rev = (ytd_rev + guided_q_rev) if (ytd_rev is not None and guided_q_rev is not None) else None

    c_0y = consensus.get("0y") or {}
    c_1y = consensus.get("+1y") or {}
    yf_0y_avg = c_0y.get("avg")
    yf_1y_avg = c_1y.get("avg")
    yf_1y_g = c_1y.get("growth")

    anchor_basis = "5Y Revenue CAGR (faded)"
    anchor_type_tag = "ASSUMPTION"
    yr1_rev_target: Optional[float] = None

    if year1_rev_override is not None and year1_rev_override > 0:
        yr1_rev_target = float(year1_rev_override)
        anchor_basis = "User Input Year 1 Revenue Override"
        anchor_type_tag = "ASSUMPTION"
    elif q_rep > 0:
        # Active current FY in progress: anchor Year 1 to YTD reported + 8-K guidance and Yahoo 0y consensus
        if rem_q == 1 and ytd_plus_guided_rev is not None:
            yr1_rev_target = max(ytd_plus_guided_rev, yf_0y_avg or 0.0)
            anchor_basis = (
                f"YTD {q_rep}Q Reported ({_fmt_curr(ytd_rev, market)}) + 8-K Q4 Guidance ({_fmt_curr(guided_q_rev, market)})"
                + (f" & Yahoo 0y Consensus ({_fmt_curr(yf_0y_avg, market)}, {c_0y.get('analysts')} analysts)" if yf_0y_avg else "")
            )
            anchor_type_tag = "REPORTED + ESTIMATE" if yf_0y_avg else "REPORTED"
        elif yf_0y_avg and ytd_plus_guided_rev:
            yr1_rev_target = max(yf_0y_avg, ytd_plus_guided_rev)
            anchor_basis = (
                f"Yahoo 0y Consensus ({_fmt_curr(yf_0y_avg, market)}, {c_0y.get('analysts')} analysts) floored by "
                f"YTD {q_rep}Q + 8-K Next-Q Guidance ({_fmt_curr(ytd_plus_guided_rev, market)})"
            )
            anchor_type_tag = "ESTIMATE"
        elif yf_0y_avg and (not ytd_rev or yf_0y_avg >= ytd_rev):
            yr1_rev_target = yf_0y_avg
            anchor_basis = f"Yahoo Finance 0y Consensus ({_fmt_curr(yf_0y_avg, market)}, {c_0y.get('analysts')} analysts)"
            anchor_type_tag = "ESTIMATE"
        elif ytd_plus_guided_rev:
            yr1_rev_target = ytd_plus_guided_rev
            anchor_basis = f"YTD {q_rep}Q Reported + 8-K Guidance ({_fmt_curr(ytd_plus_guided_rev, market)})"
            anchor_type_tag = "REPORTED"
        elif ytd_rev and base_rev:
            annualized = ytd_rev * (4.0 / q_rep)
            yr1_rev_target = max(annualized, base_rev * (1.0 + stage1_rev_g))
            anchor_basis = f"Annualized YTD {q_rep}Q / TTM CAGR"
            anchor_type_tag = "CALCULATED"
    elif yf_0y_avg and base_rev and yf_0y_avg > base_rev:
        yr1_rev_target = yf_0y_avg
        anchor_basis = f"Yahoo Finance 0y Consensus ({_fmt_curr(yf_0y_avg, market)}, {c_0y.get('analysts')} analysts)"
        anchor_type_tag = "ESTIMATE"

    base_ar = ttm.get("accounts_receivable") if ttm.get("accounts_receivable") is not None else ((base_rev or 0.0) / 365.0 * avg_dso)
    base_inv = ttm.get("inventory") if ttm.get("inventory") is not None else 0.0
    base_ap = ttm.get("accounts_payable") if ttm.get("accounts_payable") is not None else (((base_rev or 0.0) * (1.0 - avg_gp_margin)) / 365.0 * avg_dpo)
    base_nwc = (base_ar or 0.0) + (base_inv or 0.0) - (base_ap or 0.0)
    base_ppe = ttm.get("ppe_net") if ttm.get("ppe_net") is not None else ((base_rev or 0.0) * 0.25)

    forecast_rows: List[Dict[str, Any]] = []
    pv_ufcf_sum = 0.0
    ebitda_yr5 = None
    ufcf_yr5 = None
    intrinsic_perp_sh = None
    intrinsic_exit_sh = None
    ev_perp = None
    ev_exit = None
    eq_perp = None
    eq_exit = None
    tv_perp = None
    tv_exit = None
    pv_tv_perp = None
    pv_tv_exit = None

    cur_ebitda = ttm.get("ebitda")
    cur_ev = (market_cap + ttm_debt - ttm_cash) if (market_cap and ttm_debt is not None and ttm_cash is not None) else None
    cur_ev_ebitda = _safe_div(cur_ev, cur_ebitda) if (cur_ev and cur_ebitda and cur_ebitda > 0) else None
    default_exit_mult = min(18.0, max(9.0, (cur_ev_ebitda * 0.85) if cur_ev_ebitda else 12.0))
    exit_multiple = exit_multiple_override if exit_multiple_override is not None else round(default_exit_mult, 1)

    year1_revenue_check: Dict[str, Any] = {
        "status": "NOT_APPLICABLE",
        "withhold_verdict": False,
        "ytd_reported": ytd_rev,
        "quarters_reported": q_rep,
        "guided_remaining_q": guided_q_rev,
        "implied_floor": ytd_plus_guided_rev or ytd_rev,
        "year1_forecast": None,
        "yahoo_0y_consensus": yf_0y_avg,
        "yahoo_0y_analysts": c_0y.get("analysts"),
        "anchor_basis": anchor_basis,
        "warning": None,
    }

    def _project_and_value(
        *,
        yr1_growth: float,
        yr2_start_growth: float,
        const_rev_growth: Optional[float] = None,
        gp_start_pct: float = gp_drv["model_start_pct"],
        gp_end_pct: float = gp_drv["model_long_run_pct"],
        ebitda_start_pct: float = ebitda_drv["model_start_pct"],
        ebitda_end_pct: float = ebitda_drv["model_long_run_pct"],
        da_start_pct: float = da_drv["model_start_pct"],
        da_end_pct: float = da_drv["model_long_run_pct"],
        capex_start_pct: float = capex_drv["model_start_pct"],
        capex_end_pct: float = capex_drv["model_long_run_pct"],
        wacc_val: float = wacc,
        term_g_val: float = term_g,
        exit_mult_val: float = exit_multiple,
        build_rows: bool = False,
    ) -> Dict[str, Any]:
        prev_rev = float(base_rev)
        prev_nwc = float(base_nwc)
        prev_ppe = float(base_ppe or (base_rev * 0.25))
        cur_debt = float(ttm_debt or 0.0)
        base_fy = int(latest_ann.get("fiscal_year") or datetime.utcnow().year)
        rows: List[Dict[str, Any]] = []
        pv_sum = 0.0
        ebitda_y5 = None
        ufcf_y5 = None

        for t_yr in range(1, 6):
            if const_rev_growth is not None:
                g_t = const_rev_growth
                rev_t = prev_rev * (1.0 + g_t)
            elif t_yr == 1:
                g_t = yr1_growth
                rev_t = float(yr1_rev_target) if (yr1_rev_target and abs(yr1_growth - ((yr1_rev_target / base_rev) - 1.0)) < 1e-9) else (prev_rev * (1.0 + g_t))
            else:
                fade_g = (t_yr - 2) / 3.0
                g_t = yr2_start_growth * (1.0 - fade_g * 0.65) + term_g_val * (fade_g * 0.65)
                rev_t = prev_rev * (1.0 + g_t)

            fade_m = (t_yr - 1) / 4.0
            gp_m = (gp_start_pct + fade_m * (gp_end_pct - gp_start_pct)) / 100.0
            ebitda_m = (ebitda_start_pct + fade_m * (ebitda_end_pct - ebitda_start_pct)) / 100.0
            da_m = (da_start_pct + fade_m * (da_end_pct - da_start_pct)) / 100.0
            capex_m = (capex_start_pct + fade_m * (capex_end_pct - capex_start_pct)) / 100.0

            cogs_t = rev_t * (1.0 - gp_m)
            gp_t = rev_t - cogs_t
            ebitda_t = rev_t * ebitda_m
            da_t = rev_t * da_m
            ebit_t = ebitda_t - da_t
            opex_ex_da_t = gp_t - ebitda_t
            interest_t = cur_debt * pre_tax_kd
            pretax_t = ebit_t - interest_t
            tax_t = max(0.0, pretax_t * avg_tax_rate)
            ni_t = pretax_t - tax_t

            ar_t = (rev_t / 365.0) * avg_dso
            inv_t = (cogs_t / 365.0) * avg_dio
            ap_t = (cogs_t / 365.0) * avg_dpo
            nwc_t = ar_t + inv_t - ap_t
            dnwc_t = nwc_t - prev_nwc

            delta_rev_t = max(0.0, rev_t - prev_rev)
            maint_capex_t = rev_t * min(capex_m, da_m)
            growth_capex_t = delta_rev_t * growth_capex_per_dollar_rev
            capex_t = maint_capex_t + growth_capex_t
            ppe_t = max(0.0, prev_ppe + capex_t - da_t)

            nopat_t = ebit_t * (1.0 - avg_tax_rate)
            ufcf_t = nopat_t + da_t - capex_t - dnwc_t
            pv_t = ufcf_t / pow(1.0 + wacc_val, t_yr)
            pv_sum += pv_t

            if build_rows:
                rows.append({
                    "year_label": f"FY{base_fy + t_yr}E",
                    "growth_pct": round(g_t * 100.0, 2),
                    "gross_margin_pct": round(gp_m * 100.0, 2),
                    "ebitda_margin_pct": round(ebitda_m * 100.0, 2),
                    "revenue": round(rev_t, 0),
                    "cogs": round(cogs_t, 0),
                    "gross_profit": round(gp_t, 0),
                    "opex_ex_da": round(opex_ex_da_t, 0),
                    "ebitda": round(ebitda_t, 0),
                    "depreciation_amortization": round(da_t, 0),
                    "ebit": round(ebit_t, 0),
                    "interest_expense": round(interest_t, 0),
                    "taxes": round(tax_t, 0),
                    "net_income": round(ni_t, 0),
                    "accounts_receivable": round(ar_t, 0),
                    "inventory": round(inv_t, 0),
                    "accounts_payable": round(ap_t, 0),
                    "nwc": round(nwc_t, 0),
                    "delta_nwc": round(dnwc_t, 0),
                    "maintenance_capex": round(maint_capex_t, 0),
                    "growth_capex": round(growth_capex_t, 0),
                    "capex": round(capex_t, 0),
                    "ppe_net": round(ppe_t, 0),
                    "nopat": round(nopat_t, 0),
                    "unlevered_fcf": round(ufcf_t, 0),
                    "present_value_ufcf": round(pv_t, 0),
                    "is_projected": True,
                    "anchor_note": anchor_basis if t_yr == 1 else "Growth & margins faded linearly",
                })

            prev_rev = rev_t
            prev_nwc = nwc_t
            prev_ppe = ppe_t
            ebitda_y5 = ebitda_t
            ufcf_y5 = ufcf_t

        tv_p = pv_tv_p = ev_p = eq_p = iv_p = None
        if ufcf_y5 is not None and (wacc_val - term_g_val) > 0.005:
            tv_p = (ufcf_y5 * (1.0 + term_g_val)) / (wacc_val - term_g_val)
            pv_tv_p = tv_p / pow(1.0 + wacc_val, 5)
            ev_p = pv_sum + pv_tv_p
            eq_p = ev_p + (ttm_cash or 0.0) - (ttm_debt or 0.0) - (ttm_mi or 0.0)
            iv_p = eq_p / diluted_shares

        tv_e = pv_tv_e = ev_e = eq_e = iv_e = None
        if ebitda_y5 is not None and ebitda_y5 > 0:
            tv_e = ebitda_y5 * exit_mult_val
            pv_tv_e = tv_e / pow(1.0 + wacc_val, 5)
            ev_e = pv_sum + pv_tv_e
            eq_e = ev_e + (ttm_cash or 0.0) - (ttm_debt or 0.0) - (ttm_mi or 0.0)
            iv_e = eq_e / diluted_shares

        cands = [v for v in (iv_p, iv_e) if v is not None and v > 0]
        iv_blend = (sum(cands) / len(cands)) if cands else None
        implied_g_exit = None
        if tv_e is not None and ufcf_y5 is not None and (tv_e + ufcf_y5) > 0:
            implied_g_exit = ((tv_e * wacc_val - ufcf_y5) / (tv_e + ufcf_y5)) * 100.0

        yr5_rev = rows[-1]["revenue"] if rows else prev_rev
        cagr_5y = ((yr5_rev / base_rev) ** 0.2 - 1.0) * 100.0 if (base_rev and yr5_rev > 0) else None

        return {
            "rows": rows,
            "pv_ufcf_sum": pv_sum,
            "ebitda_yr5": ebitda_y5,
            "ufcf_yr5": ufcf_y5,
            "tv_perp": tv_p,
            "pv_tv_perp": pv_tv_p,
            "ev_perp": ev_p,
            "eq_perp": eq_p,
            "iv_perp": iv_p,
            "tv_exit": tv_e,
            "pv_tv_exit": pv_tv_e,
            "ev_exit": ev_e,
            "eq_exit": eq_e,
            "iv_exit": iv_e,
            "iv_blended": iv_blend,
            "implied_g_exit_pct": round(implied_g_exit, 2) if implied_g_exit is not None else None,
            "cagr_5y_pct": round(cagr_5y, 2) if cagr_5y is not None else None,
        }

    scenarios_data: Dict[str, Any] = {}
    sensitivity_grid: Dict[str, Any] = {}
    reverse_dcf_data: Dict[str, Any] = {}
    implied_g_from_exit_pct: Optional[float] = None
    exit_implied_growth_exceeds_gdp = False
    exit_implied_growth_warning: Optional[str] = None
    base_cagr_5y_pct: Optional[float] = None

    if base_rev and base_rev > 0 and diluted_shares and diluted_shares > 0 and not is_fin:
        # Year 1 growth anchored to yr1_rev_target if available; Years 2..5 fade toward terminal_growth
        yr1_g = ((yr1_rev_target / base_rev) - 1.0) if (yr1_rev_target and base_rev) else stage1_rev_g
        stage1_rev_g = yr1_g
        yr2_start_g = (
            min(0.45, max(term_g, float(yf_1y_g)))
            if (yf_1y_g is not None and float(yf_1y_g) > 0)
            else min(0.30, max(term_g, yr1_g * 0.70))
        )

        base_proj = _project_and_value(
            yr1_growth=yr1_g,
            yr2_start_growth=yr2_start_g,
            wacc_val=wacc,
            term_g_val=term_g,
            exit_mult_val=exit_multiple,
            build_rows=True,
        )
        forecast_rows = base_proj["rows"]
        pv_ufcf_sum = base_proj["pv_ufcf_sum"]
        ebitda_yr5 = base_proj["ebitda_yr5"]
        ufcf_yr5 = base_proj["ufcf_yr5"]
        base_cagr_5y_pct = base_proj["cagr_5y_pct"]

        # Guardrail Check: Year 1 Revenue must NOT fall below YTD reported + guided remaining quarters
        y1_actual_forecast = forecast_rows[0]["revenue"]
        year1_revenue_check["year1_forecast"] = y1_actual_forecast
        required_floor = ytd_plus_guided_rev if ytd_plus_guided_rev is not None else ytd_rev
        if required_floor is not None:
            if y1_actual_forecast < required_floor * 0.999:
                year1_revenue_check["status"] = "FAIL"
                year1_revenue_check["withhold_verdict"] = True
                year1_revenue_check["warning"] = (
                    f"Year 1 forecast revenue ({_fmt_curr(y1_actual_forecast, market)}) is below "
                    f"reported YTD + guided remaining quarters ({_fmt_curr(required_floor, market)}). Valuation verdict withheld."
                )
            else:
                year1_revenue_check["status"] = "PASS"
                year1_revenue_check["note"] = (
                    f"Year 1 ({_fmt_curr(y1_actual_forecast, market)}) >= YTD + guided floor ({_fmt_curr(required_floor, market)})."
                )

        if not year1_revenue_check["withhold_verdict"]:
            tv_perp = base_proj["tv_perp"]
            pv_tv_perp = base_proj["pv_tv_perp"]
            ev_perp = base_proj["ev_perp"]
            eq_perp = base_proj["eq_perp"]
            intrinsic_perp_sh = base_proj["iv_perp"]

            tv_exit = base_proj["tv_exit"]
            pv_tv_exit = base_proj["pv_tv_exit"]
            ev_exit = base_proj["ev_exit"]
            eq_exit = base_proj["eq_exit"]
            intrinsic_exit_sh = base_proj["iv_exit"]

            implied_g_from_exit_pct = base_proj["implied_g_exit_pct"]
            if implied_g_from_exit_pct is not None and implied_g_from_exit_pct > nominal_gdp_cap_pct:
                exit_implied_growth_exceeds_gdp = True
                exit_implied_growth_warning = (
                    f"Exit multiple ({exit_multiple}x EBITDA) implies a perpetuity growth rate of "
                    f"{implied_g_from_exit_pct:.2f}% at {wacc * 100.0:.2f}% WACC, exceeding the long-run "
                    f"nominal GDP benchmark ({nominal_gdp_cap_pct:.1f}%)."
                )

            # Bear / Base / Bull Scenarios (with explicit stated assumptions)
            bear_wacc = min(0.22, wacc + 0.010)
            bear_term_g = max(0.01, term_g - 0.005)
            bear_exit = max(4.0, round(exit_multiple - 2.0, 1))
            bear_yr2_g = max(bear_term_g, yr2_start_g * 0.65)
            bear_ebitda_end = max(4.0, ebitda_drv["model_long_run_pct"] - 3.0)
            bear_proj = _project_and_value(
                yr1_growth=yr1_g,
                yr2_start_growth=bear_yr2_g,
                ebitda_end_pct=bear_ebitda_end,
                wacc_val=bear_wacc,
                term_g_val=bear_term_g,
                exit_mult_val=bear_exit,
                build_rows=True,
            )

            bull_wacc = max(0.065, wacc - 0.0075)
            bull_term_g = min(bull_wacc - 0.015, nominal_gdp_cap_pct / 100.0, term_g + 0.0025)
            bull_exit = min(30.0, round(exit_multiple + 2.0, 1))
            bull_yr2_g = min(0.45, max(bull_term_g, yr2_start_g * 1.25))
            bull_ebitda_end = min(85.0, ebitda_drv["model_long_run_pct"] + 2.0)
            bull_proj = _project_and_value(
                yr1_growth=yr1_g,
                yr2_start_growth=bull_yr2_g,
                ebitda_end_pct=bull_ebitda_end,
                wacc_val=bull_wacc,
                term_g_val=bull_term_g,
                exit_mult_val=bull_exit,
                build_rows=True,
            )

            def _scen_entry(label: str, proj: Dict[str, Any], w_v: float, tg_v: float, ex_v: float, eb_end: float, rule_note: str) -> Dict[str, Any]:
                iv_b = proj["iv_blended"]
                up = round(((iv_b - price) / price) * 100.0, 1) if (iv_b and price and price > 0) else None
                return {
                    "label": label,
                    "iv_perpetuity": round(proj["iv_perp"], 2) if proj["iv_perp"] else None,
                    "iv_exit_multiple": round(proj["iv_exit"], 2) if proj["iv_exit"] else None,
                    "iv_blended": round(iv_b, 2) if iv_b else None,
                    "upside_vs_price_pct": up,
                    "assumptions": {
                        "cagr_5y_pct": proj["cagr_5y_pct"],
                        "yr5_ebitda_margin_pct": round(eb_end, 2),
                        "wacc_pct": round(w_v * 100.0, 2),
                        "terminal_growth_pct": round(tg_v * 100.0, 2),
                        "exit_multiple": ex_v,
                        "rule": rule_note,
                    },
                    "type_tag": "ASSUMPTION",
                }

            scenarios_data = {
                "bear": _scen_entry(
                    "Bear Case", bear_proj, bear_wacc, bear_term_g, bear_exit, bear_ebitda_end,
                    "Yr2–5 growth 0.65x Base, Yr5 EBITDA -300 bps, WACC +100 bps, g -50 bps, Exit -2.0x",
                ),
                "base": _scen_entry(
                    "Base Case", base_proj, wacc, term_g, exit_multiple, ebitda_drv["model_long_run_pct"],
                    "YTD+8K Yr1 + faded Yr2–5 growth, 5Y margin fade to rev-weighted mean, Base WACC/g/Exit",
                ),
                "bull": _scen_entry(
                    "Bull Case", bull_proj, bull_wacc, bull_term_g, bull_exit, bull_ebitda_end,
                    "Yr2–5 growth 1.25x Base, Yr5 EBITDA +200 bps, WACC -75 bps, g +25 bps, Exit +2.0x",
                ),
            }

            # Sensitivity Grid: WACC 8%–14% vs Terminal Growth 2%–3% (Perpetuity Growth DCF)
            wacc_axis = [8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0]
            tg_axis = [2.0, 2.25, 2.5, 2.75, 3.0]
            base_w_pct = round(wacc * 100.0, 2)
            base_g_pct = round(term_g * 100.0, 2)
            closest_w = min(wacc_axis, key=lambda x: abs(x - base_w_pct)) if 7.25 <= base_w_pct <= 14.75 else None
            closest_g = min(tg_axis, key=lambda x: abs(x - base_g_pct)) if 1.75 <= base_g_pct <= 3.25 else None
            grid_rows = []
            for w_pct in wacc_axis:
                cells = []
                for g_pct in tg_axis:
                    cell_proj = _project_and_value(
                        yr1_growth=yr1_g,
                        yr2_start_growth=yr2_start_g,
                        wacc_val=w_pct / 100.0,
                        term_g_val=g_pct / 100.0,
                        exit_mult_val=exit_multiple,
                        build_rows=False,
                    )
                    iv_c = round(cell_proj["iv_perp"], 2) if cell_proj["iv_perp"] is not None else None
                    up_c = round(((iv_c - price) / price) * 100.0, 1) if (iv_c is not None and price and price > 0) else None
                    cells.append({
                        "wacc_pct": w_pct,
                        "term_g_pct": g_pct,
                        "iv_per_share": iv_c,
                        "upside_pct": up_c,
                        "is_base_cell": bool(closest_w == w_pct and closest_g == g_pct),
                    })
                grid_rows.append({"wacc_pct": w_pct, "cells": cells})

            sensitivity_grid = {
                "wacc_values_pct": wacc_axis,
                "term_g_values_pct": tg_axis,
                "rows": grid_rows,
                "base_wacc_pct": base_w_pct,
                "base_term_g_pct": base_g_pct,
                "market_price": round(price, 2) if price else None,
                "currency_symbol": currency_symbol,
                "method": "Perpetuity Growth DCF (IV / share)",
                "type_tag": "CALCULATED",
            }

            # Reverse DCF (Bisection on Perpetuity Growth DCF at Base WACC & Term g)
            if price and price > 0 and (wacc - term_g) > 0.005:
                def _eval_rev_cagr(g_const: float) -> Optional[float]:
                    return _project_and_value(
                        yr1_growth=g_const,
                        yr2_start_growth=g_const,
                        const_rev_growth=g_const,
                        wacc_val=wacc,
                        term_g_val=term_g,
                        exit_mult_val=exit_multiple,
                        build_rows=False,
                    )["iv_perp"]

                def _solve_bisect(fn, lo: float, hi: float, target: float) -> tuple[Optional[float], Optional[str]]:
                    v_lo = fn(lo)
                    v_hi = fn(hi)
                    if v_lo is None or v_hi is None:
                        return None, "Insufficient positive terminal cash flow to solve."
                    if v_lo <= v_hi:
                        if target < v_lo:
                            return None, f"Below search floor ({lo * 100:.0f}% yields {currency_symbol}{v_lo:,.2f})"
                        if target > v_hi:
                            return None, f"Above search cap ({hi * 100:.0f}% yields {currency_symbol}{v_hi:,.2f})"
                        for _ in range(44):
                            mid = 0.5 * (lo + hi)
                            v_mid = fn(mid)
                            if v_mid is None:
                                break
                            if v_mid < target:
                                lo = mid
                            else:
                                hi = mid
                        sol = 0.5 * (lo + hi)
                    else:
                        if target > v_lo or target < v_hi:
                            return None, "Market price outside monotonic solution bounds."
                        for _ in range(44):
                            mid = 0.5 * (lo + hi)
                            v_mid = fn(mid)
                            if v_mid is None:
                                break
                            if v_mid > target:
                                lo = mid
                            else:
                                hi = mid
                        sol = 0.5 * (lo + hi)
                    check_v = fn(sol)
                    if check_v is None or abs(check_v - target) / target > 0.02:
                        return None, "Could not converge within 2% of market price."
                    return sol, None

                sol_g, g_note = _solve_bisect(_eval_rev_cagr, -0.20, 0.80, float(price))

                def _eval_ebitda_end(eb_end_pct: float) -> Optional[float]:
                    return _project_and_value(
                        yr1_growth=yr1_g,
                        yr2_start_growth=yr2_start_g,
                        ebitda_end_pct=eb_end_pct,
                        wacc_val=wacc,
                        term_g_val=term_g,
                        exit_mult_val=exit_multiple,
                        build_rows=False,
                    )["iv_perp"]

                sol_m, m_note = _solve_bisect(_eval_ebitda_end, 2.0, 90.0, float(price))

                reverse_dcf_data = {
                    "current_price": round(price, 2),
                    "implied_5y_rev_cagr_pct": round(sol_g * 100.0, 2) if sol_g is not None else None,
                    "rev_cagr_note": g_note or f"Constant 5Y revenue CAGR yielding {currency_symbol}{price:,.2f} under Base WACC ({round(wacc * 100, 2)}%) & g ({round(term_g * 100, 2)}%)",
                    "base_5y_rev_cagr_pct": base_cagr_5y_pct,
                    "implied_yr5_ebitda_margin_pct": round(sol_m, 2) if sol_m is not None else None,
                    "ebitda_margin_note": m_note or f"Year 5 EBITDA margin yielding {currency_symbol}{price:,.2f} holding Base revenue growth",
                    "base_yr5_ebitda_margin_pct": ebitda_drv["model_long_run_pct"],
                    "method_note": "Reverse-solved against Perpetuity Growth 3-Statement DCF at Base WACC and terminal growth.",
                    "type_tag": "CALCULATED",
                }

    # EPS (GAAP Diluted TTM) & P/E computed from that EXACT SAME EPS
    sec_eps_dil = ttm.get("eps_diluted")
    calc_eps_dil = _safe_div(ttm.get("net_income"), diluted_shares) if (ttm.get("net_income") is not None and diluted_shares) else None
    eps_ttm = sec_eps_dil if sec_eps_dil is not None else calc_eps_dil
    eps_type_tag = "REPORTED" if sec_eps_dil is not None else "CALCULATED"
    eps_basis = "GAAP Diluted (SEC 10-K/10-Q)" if market == "US" else "Ind-AS Diluted / Net Income per Share"
    pe_gaap_ttm = round(price / eps_ttm, 2) if (price and eps_ttm and eps_ttm > 0) else None

    bvps = _safe_div(ttm_eq, diluted_shares) if (ttm_eq and diluted_shares) else None
    graham_iv = round(math.sqrt(22.5 * eps_ttm * bvps), 2) if (eps_ttm and eps_ttm > 0 and bvps and bvps > 0) else None
    epv_iv = round(eps_ttm / wacc, 2) if (eps_ttm and eps_ttm > 0) else None

    # Primary Intrinsic Value (withheld if Year 1 revenue check fails!)
    if year1_revenue_check["withhold_verdict"]:
        intrinsic_value = None
        iv_method = "WITHHELD — Year 1 Revenue Check Failed"
    else:
        dcf_candidates = [v for v in [intrinsic_perp_sh, intrinsic_exit_sh] if v is not None and v > 0]
        if dcf_candidates:
            intrinsic_value = sum(dcf_candidates) / len(dcf_candidates)
            iv_method = "3-Statement DCF (Perp + Exit Blended)" if len(dcf_candidates) == 2 else "3-Statement DCF"
        elif is_fin and graham_iv:
            intrinsic_value = graham_iv
            iv_method = "Graham Number (Financial Sector)"
        else:
            intrinsic_value = epv_iv or graham_iv
            iv_method = "Normalized EPV / Graham"

    margin_of_safety_pct = None
    if intrinsic_value and intrinsic_value > 0 and price and price > 0:
        margin_of_safety_pct = round(((intrinsic_value - price) / intrinsic_value) * 100.0, 1)

    # 5. Economic Moat Score (0-10) & Buffett Layer 1 Hard Filters
    moat_score = 0
    moat_reasons: List[str] = []
    if roe_5y_avg and roe_5y_avg >= 20:
        moat_score += 2
        moat_reasons.append("5Y Avg ROE ≥ 20% confirms pricing power")
    elif roe_5y_avg and roe_5y_avg >= 15:
        moat_score += 1
    if roic_5y_avg and roic_5y_avg >= 20:
        moat_score += 2
        moat_reasons.append("5Y Avg ROIC ≥ 20% signals high capital efficiency")
    elif roic_5y_avg and roic_5y_avg >= 15:
        moat_score += 1
    if de_ratio is not None and de_ratio <= 0.30:
        moat_score += 2
        moat_reasons.append("Conservative leverage (D/E ≤ 0.30)")
    elif de_ratio is not None and de_ratio <= 0.50:
        moat_score += 1
    if op_margin_pct and op_margin_pct >= 18:
        moat_score += 2
        moat_reasons.append("High Operating Margin (≥ 18%) protects cash flows")
    elif op_margin_pct and op_margin_pct >= 12:
        moat_score += 1
    if rev_cagr_5y and rev_cagr_5y >= 10:
        moat_score += 1
        moat_reasons.append("5Y Revenue CAGR ≥ 10%")
    if fcfs_5y and all(v > 0 for v in fcfs_5y):
        moat_score += 1
        moat_reasons.append("Consistent positive Free Cash Flow across all 5 years")

    moat_score = min(10, moat_score)
    moat_type = "Wide Moat" if moat_score >= 8 else "Narrow Moat" if moat_score >= 5 else "No Clear Moat"

    # Layer 1 Checks
    min_mcap = 5e8 if market == "US" else 5e9  # $500M US vs Rs 500 Cr (5e9 INR) India
    f_mcap = (market_cap or 0) >= min_mcap
    f_roe = roe_5y_avg is not None and roe_5y_avg > 15.0
    f_roic = roic_5y_avg is not None and roic_5y_avg > 15.0
    f_de = True if is_fin else (de_ratio is not None and de_ratio <= 0.50)
    f_ic = True if (is_fin or debt_free) else (int_cov is not None and int_cov > 4.0)
    f_sales = rev_cagr_5y is not None and rev_cagr_5y > 10.0
    f_profit = ni_cagr_5y is not None and ni_cagr_5y > 10.0
    f_fcf = len(fcfs_5y) >= 3 and all(v > 0 for v in fcfs_5y)
    f_mos = margin_of_safety_pct is not None and margin_of_safety_pct >= 30.0

    quality_score = sum([1 if x else 0 for x in [f_roe, f_roic, f_de, f_fcf, f_mos]])
    if year1_revenue_check["withhold_verdict"]:
        buffet_pass = False
    else:
        buffet_pass = all([f_mcap, f_roe, f_roic, f_de, f_ic, f_sales, f_profit, f_mos])

    ttm_meta = ttm.get("audit_meta") or {}
    eps_meta = ttm_meta.get("eps_diluted") or ttm_meta.get("net_income") or {}
    rev_meta = ttm_meta.get("revenue") or {}
    enterprise_value = (
        (float(market_cap) + float(ttm_debt) - float(ttm_cash))
        if (market_cap is not None and ttm_debt is not None and ttm_cash is not None)
        else None
    )

    bear_iv = scenarios_data.get("bear", {}).get("iv_blended")
    base_iv_v = round(intrinsic_value, 2) if intrinsic_value else None
    bull_iv = scenarios_data.get("bull", {}).get("iv_blended")
    perp_iv_r = round(intrinsic_perp_sh, 2) if intrinsic_perp_sh else None
    exit_iv_r = round(intrinsic_exit_sh, 2) if intrinsic_exit_sh else None
    range_vals = [v for v in (bear_iv, base_iv_v, bull_iv, perp_iv_r, exit_iv_r) if v is not None and v > 0]
    valuation_range = {
        "bear_iv": bear_iv,
        "base_iv": base_iv_v,
        "bull_iv": bull_iv,
        "base_perp_iv": perp_iv_r,
        "base_exit_iv": exit_iv_r,
        "range_low": min(range_vals) if range_vals else None,
        "range_high": max(range_vals) if range_vals else None,
        "market_price": round(price, 2) if price else None,
        "currency_symbol": currency_symbol,
        "withheld": bool(year1_revenue_check["withhold_verdict"]),
        "type_tag": "CALCULATED",
    }

    model = {
        "available": True,
        "symbol": sym,
        "company_name": entity_name,
        "market": market,
        "exchange": rec.get("exchange") if rec else ("NSE" if sym.endswith(".NS") else "US"),
        "index_tags": rec.get("index_tags", []) if rec else [],
        "cik_or_isin": cik_or_isin,
        "cik_label": f"CIK {cik_or_isin}" if (market == "US" and cik_or_isin) else cik_or_isin,
        "currency": currency,
        "currency_symbol": currency_symbol,
        "sector": sector,
        "industry": industry,
        "is_financial": is_fin,
        "base_period": base_period,
        "latest_filing_date": latest_filing_date,
        "latest_accession_number": latest_accn,
        "market_price": round(price, 2) if price else None,
        "price_as_of": price_as_of,
        "market_cap": round(market_cap, 0) if market_cap else None,
        "market_cap_basis": market_cap_basis,
        "yf_basic_market_cap": round(yf_mcap, 0) if yf_mcap else None,
        "enterprise_value": round(enterprise_value, 0) if enterprise_value is not None else None,
        "diluted_shares": round(diluted_shares, 0) if diluted_shares else None,
        "shares_basis": ttm.get("shares_basis") or audit_gate.get("unit_split_note"),
        "shares_tag": ttm.get("shares_tag"),
        "shares_accn": ttm.get("shares_accn"),
        "shares_filed_date": ttm.get("shares_filed_date"),
        "cash_definition": cash_definition,
        "cash_type_tag": cash_type_tag,
        "cash_includes_marketable_securities": bool(ttm.get("cash_includes_marketable_securities")),
        "promoter_holding_pct": promoter_holding_pct,
        "dividend_yield_pct": div_yield_pct,
        "restatement_info": restatement_info,
        "verdict_withheld": year1_revenue_check["withhold_verdict"],
        "year1_revenue_check": year1_revenue_check,
        "ytd_summary": ytd_info,
        "guidance_8k": guidance_8k,
        "yahoo_consensus": consensus,
        "verification_badge": audit_gate,
        "ttm_snapshot": {
            "period_label": base_period,
            "period_end": ttm.get("period_end"),
            "latest_filed_date": ttm.get("latest_filed_date") or latest_filing_date,
            "latest_accn": latest_accn,
            "revenue": round(ttm_rev, 0) if ttm_rev is not None else None,
            "cost_of_revenue": round(ttm.get("cost_of_revenue"), 0) if ttm.get("cost_of_revenue") is not None else None,
            "gross_profit": round(ttm.get("gross_profit"), 0) if ttm.get("gross_profit") is not None else None,
            "operating_income": round(ttm_ebit, 0) if ttm_ebit is not None else None,
            "depreciation_amortization": round(ttm.get("depreciation_amortization"), 0) if ttm.get("depreciation_amortization") is not None else None,
            "ebitda": round(cur_ebitda, 0) if cur_ebitda is not None else None,
            "net_income": round(ttm.get("net_income"), 0) if ttm.get("net_income") is not None else None,
            "operating_cash_flow": round(ttm.get("operating_cash_flow"), 0) if ttm.get("operating_cash_flow") is not None else None,
            "capex": round(ttm.get("capex"), 0) if ttm.get("capex") is not None else None,
            "free_cash_flow": round(ttm.get("free_cash_flow"), 0) if ttm.get("free_cash_flow") is not None else None,
            "cash_and_equivalents": round(ttm_cash_only, 0) if ttm_cash_only is not None else 0,
            "short_term_investments": round(ttm.get("short_term_investments"), 0) if ttm.get("short_term_investments") is not None else 0,
            "cash_and_marketable_securities": round(ttm_cash, 0) if ttm_cash is not None else 0,
            "total_debt": round(ttm_debt, 0) if ttm_debt is not None else 0,
            "minority_interest": round(ttm_mi, 0) if ttm_mi is not None else 0,
            "stockholders_equity": round(ttm_eq, 0) if ttm_eq is not None else None,
            "eps_diluted": round(eps_ttm, 2) if eps_ttm is not None else None,
            "eps_basis": eps_basis,
            "eps_type_tag": eps_type_tag,
            "pe_gaap_ttm": pe_gaap_ttm,
            "audit_meta": ttm_meta,
        },
        "wacc_breakdown": {
            "market": market,
            "risk_free_rate_pct": rf_info["risk_free_pct"],
            "risk_free_source": rf_info["source"],
            "rf_type_tag": rf_info.get("rf_type_tag", "ASSUMPTION"),
            "rf_as_of": rf_info.get("rf_as_of"),
            "rf_is_override": rf_override is not None,
            "equity_risk_premium_pct": rf_info["erp_pct"],
            "erp_source": rf_info.get("erp_source", "ASSUMPTION"),
            "erp_is_override": erp_override is not None,
            "beta": round(eff_beta, 2),
            "beta_reported": round(raw_beta, 2) if raw_beta is not None else None,
            "beta_window": "5Y Monthly (Yahoo Finance)",
            "beta_source": beta_source_txt,
            "beta_is_override": beta_override is not None,
            "beta_high_flag": beta_high_flag,
            "beta_low_flag": beta_low_flag,
            "beta_flag_note": beta_flag_note,
            "cost_of_equity_pct": round(cost_of_equity * 100.0, 2),
            "pre_tax_cost_of_debt_pct": round(pre_tax_kd * 100.0, 2),
            "cost_of_debt_source": kd_source_txt,
            "kd_is_override": cost_of_debt_override is not None,
            "effective_tax_rate_pct": round(avg_tax_rate * 100.0, 1),
            "after_tax_cost_of_debt_pct": round(after_tax_kd * 100.0, 2),
            "equity_weight_pct": round(w_e * 100.0, 1),
            "debt_weight_pct": round(w_d * 100.0, 1),
            "weights_source": weights_source_txt,
            "weights_is_override": debt_weight_override is not None,
            "computed_wacc_pct": round(computed_wacc * 100.0, 2),
            "wacc_pct": round(wacc * 100.0, 2),
            "wacc_is_override": discount_rate_override is not None,
            "terminal_growth_pct": round(term_g * 100.0, 2),
            "nominal_gdp_cap_pct": nominal_gdp_cap_pct,
            "exit_ebitda_multiple": exit_multiple,
        },
        "driver_comparison": driver_comparison,
        "valuation_range": valuation_range,
        "scenarios": scenarios_data,
        "reverse_dcf": reverse_dcf_data,
        "sensitivity_grid": sensitivity_grid,
        "historical_baseline": {
            "base_period": base_period,
            "revenue_cagr_5y_pct": round(rev_cagr_5y, 2) if rev_cagr_5y is not None else None,
            "revenue_cagr_10y_pct": round(rev_cagr_10y, 2) if rev_cagr_10y is not None else None,
            "net_income_cagr_5y_pct": round(ni_cagr_5y, 2) if ni_cagr_5y is not None else None,
            "fcf_cagr_5y_pct": round(fcf_cagr_5y, 2) if fcf_cagr_5y is not None else None,
            "gross_margin_5y_pct": gp_drv["simple_5y_mean_pct"],
            "gross_margin_rev_weighted_5y_pct": gp_drv["rev_weighted_5y_mean_pct"],
            "ebitda_margin_5y_pct": ebitda_drv["simple_5y_mean_pct"],
            "ebitda_margin_rev_weighted_5y_pct": ebitda_drv["rev_weighted_5y_mean_pct"],
            "gross_margin_ttm_pct": gp_drv["ttm_pct"],
            "ebitda_margin_ttm_pct": ebitda_drv["ttm_pct"],
            "operating_margin_ttm_pct": round(op_margin_pct, 2) if op_margin_pct is not None else None,
            "fcf_margin_ttm_pct": round(fcf_margin_pct, 2) if fcf_margin_pct is not None else None,
            "da_pct_revenue": da_drv["model_long_run_pct"],
            "capex_pct_revenue": capex_drv["model_long_run_pct"],
            "growth_capex_per_dollar_rev_pct": round(growth_capex_per_dollar_rev * 100.0, 2),
            "base_nwc_pct_revenue": round((base_nwc / base_rev) * 100.0, 2) if (base_rev and base_rev > 0) else None,
            "dso_days": round(avg_dso, 1),
            "dio_days": round(avg_dio, 1),
            "dpo_days": round(avg_dpo, 1),
            "roe_5y_avg_pct": round(roe_5y_avg, 2) if roe_5y_avg is not None else None,
            "roic_5y_avg_pct": round(roic_5y_avg, 2) if roic_5y_avg is not None else None,
            "roic_10y_avg_pct": round(roic_10y_avg, 2) if roic_10y_avg is not None else None,
            "roic_10y_avg_strict_pct": round(roic_10y_avg_strict, 2) if roic_10y_avg_strict is not None else None,
            "roic_latest_pct": round(roic_latest, 2) if roic_latest is not None else None,
            "roic_trend": roic_trend,
            "roic_trend_delta_pp": roic_trend_delta_pp,
            "gross_margin_std_5y_pct": gross_margin_std_5y_pct,
            "rd_intensity_pct": rd_intensity_pct,
            "reinvestment_rate_pct": reinvestment_rate_pct,
            "reinvestment_basis": reinvestment_basis,
            "fcf_conversion_pct": fcf_conversion_pct,
            "roe_5y_years": len(roes),
            "roic_5y_years": len(roics),
            "roic_10y_years": len(roic_10y_vals),
            "fiscal_years_available": len(enriched_annual),
            "debt_free": debt_free,
            "debt_to_equity": round(de_ratio, 3) if de_ratio is not None else None,
            "interest_coverage": round(int_cov, 2) if int_cov is not None else None,
            "current_ratio": round(curr_ratio, 2) if curr_ratio is not None else None,
            "eps_gaap_ttm": round(eps_ttm, 2) if eps_ttm is not None else None,
            "eps_basis": eps_basis,
            "eps_period": base_period,
            "eps_type_tag": eps_type_tag,
            "pe_gaap_ttm": pe_gaap_ttm,
            "eps_yf_forward": q_info.get("forward_eps"),
            "pe_yf_forward": q_info.get("forward_pe"),
            "analyst_opinions": q_info.get("analyst_opinions"),
        },
        "dcf_valuation": {
            "base_period": base_period,
            "intrinsic_value_per_share": round(intrinsic_value, 2) if intrinsic_value else None,
            "intrinsic_value_perpetuity": round(intrinsic_perp_sh, 2) if intrinsic_perp_sh else None,
            "intrinsic_value_exit_multiple": round(intrinsic_exit_sh, 2) if intrinsic_exit_sh else None,
            "graham_number": graham_iv,
            "epv_value": epv_iv,
            "iv_method": iv_method,
            "margin_of_safety_pct": margin_of_safety_pct,
            "buy_zone_max": round(intrinsic_value * 0.70, 2) if intrinsic_value else None,
            "ev_perpetuity": round(ev_perp, 0) if ev_perp else None,
            "ev_exit_multiple": round(ev_exit, 0) if ev_exit else None,
            "eq_perpetuity": round(eq_perp, 0) if eq_perp is not None else None,
            "eq_exit_multiple": round(eq_exit, 0) if eq_exit is not None else None,
            "tv_perpetuity": round(tv_perp, 0) if tv_perp else None,
            "tv_exit_multiple": round(tv_exit, 0) if tv_exit else None,
            "eps_ttm": round(eps_ttm, 2) if eps_ttm is not None else None,
            "eps_basis": eps_basis,
            "eps_period": base_period,
            "eps_accn": eps_meta.get("accn"),
            "eps_filed_date": eps_meta.get("filed"),
            "eps_tag": eps_meta.get("tag"),
            "eps_type_tag": eps_type_tag,
            "pe_gaap_ttm": pe_gaap_ttm,
            "bvps": round(bvps, 2) if bvps is not None else None,
            "stage1_rev_growth_pct": round(stage1_rev_g * 100.0, 2),
            "year1_anchor_basis": anchor_basis,
            "year1_anchor_type_tag": anchor_type_tag,
            "current_ev_ebitda": round(cur_ev_ebitda, 2) if cur_ev_ebitda is not None else None,
            "pv_ufcf_5y": round(pv_ufcf_sum, 0) if pv_ufcf_sum else None,
            "pv_terminal_perp": round(pv_tv_perp, 0) if pv_tv_perp else None,
            "pv_terminal_exit": round(pv_tv_exit, 0) if pv_tv_exit else None,
            "cash_and_equivalents_only": round(ttm_cash_only, 0) if ttm_cash_only is not None else 0,
            "short_term_investments": round(ttm.get("short_term_investments"), 0) if ttm.get("short_term_investments") is not None else 0,
            "cash_and_equivalents": round(ttm_cash, 0) if ttm_cash is not None else 0,
            "cash_definition": cash_definition,
            "total_debt": round(ttm_debt, 0) if ttm_debt is not None else 0,
            "minority_interest": round(ttm_mi, 0) if ttm_mi is not None else 0,
            "owner_earnings_ttm": round(ttm.get("owner_earnings"), 0) if ttm.get("owner_earnings") is not None else None,
            "free_cash_flow_ttm": round(ttm.get("free_cash_flow"), 0) if ttm.get("free_cash_flow") is not None else None,
            "implied_g_from_exit_pct": implied_g_from_exit_pct,
            "nominal_gdp_cap_pct": nominal_gdp_cap_pct,
            "exit_implied_growth_exceeds_gdp": exit_implied_growth_exceeds_gdp,
            "exit_implied_growth_warning": exit_implied_growth_warning,
            "verdict_withheld": year1_revenue_check["withhold_verdict"],
        },
        "forecast_3statement": forecast_rows,
        "historical_3statement_audit": enriched_annual[-6:],
        "moat_analysis": {
            "moat_score": moat_score,
            "moat_type": moat_type,
            "moat_reasons": moat_reasons,
            "quality_score": quality_score,
            "max_quality_score": 5,
            "consistent_positive_fcf": f_fcf,
            "buffet_pass": buffet_pass,
            "criteria": {
                "market_cap": {"pass": f_mcap, "label": f"≥ {'$500M' if market == 'US' else '₹500 Cr'}"},
                "roe_5y": {"pass": f_roe, "value": round(roe_5y_avg, 1) if roe_5y_avg is not None else None, "threshold": ">15%"},
                "roic_5y": {"pass": f_roic, "value": round(roic_5y_avg, 1) if roic_5y_avg is not None else None, "threshold": ">15%"},
                "de_ratio": {"pass": f_de, "value": round(de_ratio, 2) if de_ratio is not None else None, "threshold": "≤0.5", "note": "Exempt (Financial)" if is_fin else None},
                "int_cov": {"pass": f_ic, "value": round(int_cov, 1) if int_cov is not None else None, "threshold": ">4x", "note": "Exempt (Financial)" if is_fin else None},
                "sales_growth": {"pass": f_sales, "value": round(rev_cagr_5y, 1) if rev_cagr_5y is not None else None, "threshold": ">10%"},
                "profit_growth": {"pass": f_profit, "value": round(ni_cagr_5y, 1) if ni_cagr_5y is not None else None, "threshold": ">10%"},
                "consistent_fcf": {"pass": f_fcf, "value": f"{sum(1 for v in fcfs_5y if v > 0)}/{len(fcfs_5y)} yrs"},
                "margin_of_safety": {"pass": f_mos, "value": margin_of_safety_pct, "threshold": "≥30%"},
            },
        },
        "updated_at": datetime.utcnow().isoformat(),
    }

    # Phase 7 Automatic Identity & Period Reconciliation Checks (withhold verdict on any FAIL)
    reconciliation_checks = run_phase7_reconciliation_checks(
        market=market,
        currency_symbol=currency_symbol,
        market_price=model.get("market_price"),
        diluted_shares=model.get("diluted_shares"),
        market_cap=model.get("market_cap"),
        enterprise_value=model.get("enterprise_value"),
        total_debt=model["ttm_snapshot"].get("total_debt"),
        cash_and_marketable_securities=model["ttm_snapshot"].get("cash_and_marketable_securities"),
        eps_ttm=model["dcf_valuation"].get("eps_ttm"),
        pe_gaap_ttm=model["dcf_valuation"].get("pe_gaap_ttm"),
        ttm_snapshot=model["ttm_snapshot"],
        historical_baseline=model["historical_baseline"],
    )
    model["reconciliation_checks"] = reconciliation_checks

    verdict_withhold_reasons: List[str] = []
    if year1_revenue_check["withhold_verdict"] and year1_revenue_check.get("warning"):
        verdict_withhold_reasons.append(year1_revenue_check["warning"])
    if reconciliation_checks.get("withhold_verdict"):
        verdict_withhold_reasons.extend(reconciliation_checks.get("failed_reasons") or [])

    combined_withheld = bool(year1_revenue_check["withhold_verdict"]) or bool(reconciliation_checks.get("withhold_verdict"))
    model["verdict_withheld"] = combined_withheld
    model["verdict_withhold_reasons"] = verdict_withhold_reasons
    if combined_withheld:
        model["dcf_valuation"]["intrinsic_value_per_share"] = None
        model["dcf_valuation"]["margin_of_safety_pct"] = None
        model["dcf_valuation"]["buy_zone_max"] = None
        model["dcf_valuation"]["verdict_withheld"] = True
        if not year1_revenue_check["withhold_verdict"]:
            model["dcf_valuation"]["iv_method"] = "WITHHELD — Automatic Reconciliation Check Failed"
        model["valuation_range"]["base_iv"] = None
        model["valuation_range"]["withheld"] = True
        model["moat_analysis"]["buffet_pass"] = False

    # Buffet Layer 1 / 2 / 3 signals (config-driven thresholds; N/A instead of invented values)
    try:
        from services.buffet_layers import evaluate_buffet_layers
        layers = evaluate_buffet_layers(model, force_refresh=force_refresh)
        model["buffet_layers"] = layers
        model["moat_analysis"]["buffet_pass"] = layers["layer1"]["pass"] and not combined_withheld
        model["moat_analysis"]["moat_source"] = layers["layer2"]["moat_type"]
        model["moat_analysis"]["criteria"] = {
            c["key"]: {
                "pass": c["pass"],
                "status": c["status"],
                "label": c["label"],
                "value": c["display"],
                "threshold": c["threshold"],
                "note": c.get("note"),
                "blocking": c["blocking"],
                "tag": c["tag"],
            }
            for c in layers["layer1"]["checks"]
        }
        model["moat_analysis"]["quality_score"] = layers["layer1"]["counts"]["passed"]
        model["moat_analysis"]["max_quality_score"] = layers["layer1"]["counts"]["total"]
    except Exception as exc:
        logger.warning(f"buffet layer evaluation failed for {sym}: {exc}")
        model["buffet_layers"] = None

    merged_tags = {**(latest_ann.get("audit_tags") or {}), **(ttm.get("audit_tags") or {})}
    model["valuation_methodology"] = _build_valuation_methodology(
        model=model,
        ttm=ttm,
        merged_tags=merged_tags,
        rf_info=rf_info,
        audit_gate=audit_gate,
        ytd_info=ytd_info,
        guidance_8k=guidance_8k,
        consensus=consensus,
        year1_revenue_check=year1_revenue_check,
        discount_rate_override=discount_rate_override,
        terminal_growth_override=terminal_growth_override,
        exit_multiple_override=exit_multiple_override,
    )
    model["research_quality_score"] = compute_research_quality_score(model)
    return model


def _fmt_curr(val: Optional[float], market: str) -> str:
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return "N/A"
    v = float(val)
    if market == "IN":
        cr = v / 1e7
        return f"₹{cr:,.1f} Cr"
    av = abs(v)
    sign = "-" if v < 0 else ""
    if av >= 1e12:
        return f"{sign}${av / 1e12:.2f}T"
    if av >= 1e9:
        return f"{sign}${av / 1e9:.2f}B"
    if av >= 1e6:
        return f"{sign}${av / 1e6:.1f}M"
    return f"{sign}${av:,.0f}"


def _build_valuation_methodology(
    model: Dict[str, Any],
    ttm: Dict[str, Any],
    merged_tags: Dict[str, Any],
    rf_info: Dict[str, Any],
    audit_gate: Dict[str, Any],
    ytd_info: Dict[str, Any],
    guidance_8k: Dict[str, Any],
    consensus: Dict[str, Any],
    year1_revenue_check: Dict[str, Any],
    discount_rate_override: Optional[float],
    terminal_growth_override: Optional[float],
    exit_multiple_override: Optional[float],
) -> Dict[str, Any]:
    """Build transparent Valuation Assumptions, Complete Phase 1 Data Provenance, and 5-Step IV Derivation."""
    market = model["market"]
    sym = model["symbol"]
    cur_sym = model["currency_symbol"]
    currency = model.get("currency", "USD")
    units_label = f"{currency} (exact)" if market == "US" else f"{currency} (Crores / exact)"
    is_fin = bool(model.get("is_financial"))
    dcf = model.get("dcf_valuation", {}) or {}
    wacc_b = model.get("wacc_breakdown", {}) or {}
    hb = model.get("historical_baseline", {}) or {}
    forecast = model.get("forecast_3statement", []) or []
    layers = model.get("buffet_layers") or {}
    val_verdict = (layers.get("valuation") or {}) if layers else {}

    filing_src = audit_gate.get("filing_source") or ("SEC EDGAR 10-K / 10-Q" if market == "US" else "Yahoo Finance (Ind-AS)")
    filed_dt = model.get("latest_filing_date") or audit_gate.get("latest_filing_date") or "Latest Filing"
    accn_latest = model.get("latest_accession_number") or "N/A"
    cik_raw = model.get("cik_or_isin") or sym
    cik_label = model.get("cik_label") or cik_raw
    base_period = model.get("base_period") or "TTM / Latest FY"
    primary_doc_source = (
        f"Sourced from SEC EDGAR ({cik_label}, {filing_src})"
        if market == "US"
        else f"Sourced from Yahoo Finance Ind-AS ({sym})"
    )
    as_of_day = model.get("price_as_of") or str(model.get("updated_at") or datetime.utcnow().isoformat())[:10]

    def _px(x: Optional[float]) -> str:
        return f"{cur_sym}{x:,.2f}" if x is not None else "N/A"

    ttm_meta = ttm.get("audit_meta") or {}
    def _meta(key: str):
        return ttm_meta.get(key) or {}

    base_rev = ttm.get("revenue")
    ttm_ebit = ttm.get("operating_income")
    ttm_da = ttm.get("depreciation_amortization")
    ttm_ebitda = ttm.get("ebitda")
    ttm_ni = ttm.get("net_income")

    iv = dcf.get("intrinsic_value_per_share")
    iv_perp = dcf.get("intrinsic_value_perpetuity")
    iv_exit = dcf.get("intrinsic_value_exit_multiple")
    graham = dcf.get("graham_number")
    epv = dcf.get("epv_value")
    iv_method = dcf.get("iv_method") or "3-Statement DCF"
    price = model.get("market_price")
    mos_pct = dcf.get("margin_of_safety_pct")
    buy_zone = dcf.get("buy_zone_max")
    shares = model.get("diluted_shares")
    shares_str = f"{shares / 1e6:,.2f}M shares" if shares else "N/A"

    ar_tag = merged_tags.get("accounts_receivable") or "N/A"
    inv_tag = merged_tags.get("inventory") or "N/A"
    ap_tag = merged_tags.get("accounts_payable") or "N/A"
    cash_tag = _meta("cash_and_equivalents").get("tag") or merged_tags.get("cash_and_equivalents") or "N/A"
    sti_tag = _meta("short_term_investments").get("tag") or merged_tags.get("short_term_investments")
    debt_tag = merged_tags.get("total_debt") or " + ".join(
        t for t in (merged_tags.get("long_term_debt"), merged_tags.get("short_term_debt")) if t
    ) or "N/A"
    mi_tag = merged_tags.get("minority_interest") or "0 / Not Reported"
    sh_tag = model.get("shares_tag") or merged_tags.get("diluted_shares") or "WeightedAverageNumberOfDilutedSharesOutstanding"
    quote_src = "Sourced from Yahoo Finance (Chart / Ticker Info)"
    rf_series = (
        "^TNX"
        if market == "US"
        else ("FRED: INDIRLTLT01STM" if rf_info.get("rf_type_tag") == "REPORTED" else "User Input / Model Assumption")
    )

    rev_m = _meta("revenue")
    ebitda_m = _meta("operating_income")
    capex_m = _meta("capex")
    cash_m = _meta("cash_and_equivalents")
    eq_m = _meta("stockholders_equity")

    data_sources: List[Dict[str, Any]] = [
        make_provenance(
            value=base_rev,
            display=_fmt_curr(base_rev, market),
            source=primary_doc_source,
            reporting_period=rev_m.get("reporting_period") or base_period,
            filing_date=rev_m.get("filed") or filed_dt,
            accession_number=rev_m.get("accn") or accn_latest,
            currency=currency,
            units=units_label,
            type_tag="CALCULATED" if rev_m.get("is_ttm") else "REPORTED",
            xbrl_tag=rev_m.get("tag") or merged_tags.get("revenue") or "N/A",
            cik=cik_label,
            adjustments=(
                f"Rolled TTM = FY10-K ({_fmt_curr(rev_m.get('ann_val'), market)}) + YTD 10-Q ({_fmt_curr(rev_m.get('ytd_val'), market)}) - Prior YTD ({_fmt_curr(rev_m.get('prior_ytd_val'), market)})"
                if rev_m.get("is_ttm")
                else "Direct from latest annual filing"
            ),
        ) | {"input": "Base Revenue (TTM Rolled)", "tag_or_series": rev_m.get("tag") or merged_tags.get("revenue") or "N/A"},
        make_provenance(
            value=ttm_ebitda,
            display=f"EBITDA {_fmt_curr(ttm_ebitda, market)} (OpInc {_fmt_curr(ttm_ebit, market)} + D&A {_fmt_curr(ttm_da, market)}) · GP {hb.get('gross_margin_ttm_pct')}% · EBITDA {hb.get('ebitda_margin_ttm_pct')}%",
            source=primary_doc_source,
            reporting_period=base_period,
            filing_date=ebitda_m.get("filed") or filed_dt,
            accession_number=ebitda_m.get("accn") or accn_latest,
            currency=currency,
            units=units_label,
            type_tag="CALCULATED",
            xbrl_tag=" + ".join(t for t in (_meta("operating_income").get("tag"), _meta("depreciation_amortization").get("tag")) if t) or "N/A",
            cik=cik_label,
            adjustments="EBITDA = GAAP Operating Income + Cash-Flow Statement D&A; margins computed over same TTM revenue",
        ) | {"input": "GAAP Op. Income, Cash-Flow D&A & TTM EBITDA", "tag_or_series": " + ".join(t for t in (_meta("operating_income").get("tag"), _meta("depreciation_amortization").get("tag")) if t) or "N/A"},
        make_provenance(
            value=dcf.get("eps_ttm"),
            display=f"EPS {_px(dcf.get('eps_ttm'))} ({dcf.get('eps_basis')}) · P/E {dcf.get('pe_gaap_ttm') or 'N/A'}x",
            source=primary_doc_source,
            reporting_period=dcf.get("eps_period") or base_period,
            filing_date=dcf.get("eps_filed_date") or filed_dt,
            accession_number=dcf.get("eps_accn") or accn_latest,
            currency=currency,
            units=f"{currency} / share",
            type_tag=dcf.get("eps_type_tag") or "REPORTED",
            xbrl_tag=dcf.get("eps_tag") or "us-gaap:EarningsPerShareDiluted",
            cik=cik_label,
            adjustments="P/E = Live Yahoo Price ÷ same GAAP Diluted EPS (TTM)",
        ) | {"input": "EPS (GAAP Diluted, TTM) & Aligned P/E", "tag_or_series": dcf.get("eps_tag") or "us-gaap:EarningsPerShareDiluted"},
    ]

    if ytd_info.get("quarters_reported"):
        data_sources.append(
            make_provenance(
                value=ytd_info.get("revenue"),
                display=f"{_fmt_curr(ytd_info.get('revenue'), market)} ({ytd_info.get('quarters_reported')}Q YTD ended {ytd_info.get('period_end')})",
                source=primary_doc_source,
                reporting_period=f"{ytd_info.get('quarters_reported')}Q YTD ended {ytd_info.get('period_end')}",
                filing_date=ytd_info.get("filed_date"),
                accession_number=ytd_info.get("accession_number"),
                currency=currency,
                units=units_label,
                type_tag="REPORTED",
                xbrl_tag=ytd_info.get("tag") or "us-gaap:Revenues",
                cik=cik_label,
                adjustments="None (reported cumulative YTD from latest 10-Q)",
            ) | {"input": f"Current FY YTD Revenue ({ytd_info.get('quarters_reported')}Q Reported)", "tag_or_series": ytd_info.get("tag") or "us-gaap:Revenues"}
        )

    if guidance_8k.get("available"):
        data_sources.append(
            make_provenance(
                value=guidance_8k.get("guided_revenue"),
                display=f"{_fmt_curr(guidance_8k.get('guided_revenue'), market)} ({guidance_8k.get('guidance_period')})",
                source=f"Sourced from SEC EDGAR 8-K Item 2.02 ({cik_label})",
                reporting_period=guidance_8k.get("guidance_period") or "Next Quarter",
                filing_date=guidance_8k.get("filing_date"),
                accession_number=guidance_8k.get("accession_number"),
                currency=currency,
                units=units_label,
                type_tag="REPORTED",
                xbrl_tag=guidance_8k.get("document") or "Exhibit 99 / Press Release",
                cik=cik_label,
                adjustments="Midpoint when management states a range (+/- % or low-high)",
            ) | {"input": "Management Next-Quarter Revenue Guidance (8-K)", "tag_or_series": guidance_8k.get("document") or "8-K Item 2.02"}
        )

    c_0y = (consensus or {}).get("0y") or {}
    if c_0y.get("avg") is not None:
        data_sources.append(
            make_provenance(
                value=c_0y.get("avg"),
                display=f"{_fmt_curr(c_0y.get('avg'), market)} ({c_0y.get('analysts') or '?'} analysts, as of {consensus.get('as_of')})",
                source="Sourced from Yahoo Finance (Analyst Revenue Consensus)",
                reporting_period="Current Fiscal Year Consensus (0y)",
                filing_date=consensus.get("as_of"),
                accession_number="N/A (Consensus)",
                currency=currency,
                units=units_label,
                type_tag="ESTIMATE",
                xbrl_tag="ticker.revenue_estimate['0y']",
                cik=cik_label,
                analyst_count=c_0y.get("analysts"),
                as_of=consensus.get("as_of"),
                adjustments=f"Consensus mean across {c_0y.get('analysts') or 'N/A'} analysts (Low {_fmt_curr(c_0y.get('low'), market)} – High {_fmt_curr(c_0y.get('high'), market)})",
            ) | {"input": "Yahoo Finance Revenue Consensus (0y)", "tag_or_series": f"revenue_estimate['0y'] ({c_0y.get('analysts')} analysts)"}
        )

    data_sources.extend([
        make_provenance(
            value=ttm.get("capex"),
            display=f"CapEx {_fmt_curr(ttm.get('capex'), market)} ({hb.get('capex_pct_revenue')}% 5Y) · D&A {_fmt_curr(ttm_da, market)} ({hb.get('da_pct_revenue')}% 5Y)",
            source=primary_doc_source,
            reporting_period=base_period,
            filing_date=capex_m.get("filed") or filed_dt,
            accession_number=capex_m.get("accn") or accn_latest,
            currency=currency,
            units=units_label,
            type_tag="CALCULATED",
            xbrl_tag=" / ".join(t for t in (merged_tags.get("capex"), merged_tags.get("depreciation_amortization")) if t) or "N/A",
            cik=cik_label,
            adjustments="CapEx normalized positive; 5Y average % of revenue used for projection",
        ) | {"input": "CapEx & Cash-Flow D&A", "tag_or_series": " / ".join(t for t in (merged_tags.get("capex"), merged_tags.get("depreciation_amortization")) if t) or "N/A"},
        make_provenance(
            value=None,
            display=f"DSO {hb.get('dso_days')}d · DIO {hb.get('dio_days')}d · DPO {hb.get('dpo_days')}d",
            source=primary_doc_source,
            reporting_period="5-Year Historical Average",
            filing_date=filed_dt,
            accession_number=accn_latest,
            currency="Days",
            units="Days",
            type_tag="CALCULATED",
            xbrl_tag=f"AR: {ar_tag}; Inv: {inv_tag}; AP: {ap_tag}",
            cik=cik_label,
            adjustments="DSO capped 0–180d; DIO/DPO capped 0–240d",
        ) | {"input": "Working Capital Cycle (AR / Inv / AP)", "tag_or_series": f"AR: {ar_tag}; Inv: {inv_tag}; AP: {ap_tag}"},
        make_provenance(
            value=dcf.get("cash_and_equivalents"),
            display=f"Cash & Mkt Sec {_fmt_curr(dcf.get('cash_and_equivalents'), market)} · Debt {_fmt_curr(dcf.get('total_debt'), market)} · MI {_fmt_curr(dcf.get('minority_interest'), market)}",
            source=primary_doc_source,
            reporting_period=cash_m.get("reporting_period") or f"As of {cash_m.get('end') or filed_dt}",
            filing_date=cash_m.get("filed") or filed_dt,
            accession_number=cash_m.get("accn") or accn_latest,
            currency=currency,
            units=units_label,
            type_tag=model.get("cash_type_tag") or "REPORTED",
            xbrl_tag=f"Cash: {cash_tag}" + (f" + {sti_tag}" if sti_tag else "") + f"; Debt: {debt_tag}",
            cik=cik_label,
            adjustments=model.get("cash_definition") or "None",
        ) | {"input": "Cash, Marketable Securities, Debt & MI", "tag_or_series": f"Cash: {cash_tag}" + (f" + {sti_tag}" if sti_tag else "") + f"; Debt: {debt_tag}"},
        make_provenance(
            value=shares,
            display=shares_str,
            source=primary_doc_source if model.get("shares_accn") else quote_src,
            reporting_period=model.get("shares_basis") or base_period,
            filing_date=model.get("shares_filed_date") or filed_dt,
            accession_number=model.get("shares_accn") or accn_latest,
            currency="Shares",
            units="Diluted shares (exact)",
            type_tag="REPORTED",
            xbrl_tag=sh_tag,
            cik=cik_label,
            adjustments="Selected unrounded weighted-average diluted share count from latest 10-Q/10-K over rounded DEI cover-page count when rounded",
        ) | {"input": "Diluted Shares Outstanding", "tag_or_series": sh_tag},
        make_provenance(
            value=price,
            display=f"{_px(price)} · β = {wacc_b.get('beta')}",
            source=quote_src,
            reporting_period=f"Spot Quote ({as_of_day})",
            filing_date=as_of_day,
            accession_number="N/A (Market Quote)",
            currency=currency,
            units=f"{currency} / share",
            type_tag="REPORTED",
            xbrl_tag=f"{sym} (regularMarketPrice / beta)",
            cik=cik_label,
            as_of=as_of_day,
            adjustments="Beta clamped 0.50–2.00 for WACC" if wacc_b.get("beta_reported") != wacc_b.get("beta") else "None",
        ) | {"input": "Live Market Price & Beta (β)", "tag_or_series": f"{sym} (regularMarketPrice / beta)"},
        make_provenance(
            value=wacc_b.get("risk_free_rate_pct"),
            display=f"{wacc_b.get('risk_free_rate_pct')}%",
            source=rf_info.get("source") or "Yahoo Finance (^TNX)",
            reporting_period=f"10-Year Yield ({rf_info.get('rf_as_of') or as_of_day})",
            filing_date=rf_info.get("rf_as_of") or as_of_day,
            accession_number="N/A (Market Yield)",
            currency="%",
            units="Annual %",
            type_tag=rf_info.get("rf_type_tag") or "REPORTED",
            xbrl_tag=rf_series,
            cik=cik_label,
            as_of=rf_info.get("rf_as_of") or as_of_day,
            adjustments="None",
        ) | {"input": "10-Year Risk-Free Rate (Rf)", "tag_or_series": rf_series},
        make_provenance(
            value=wacc_b.get("equity_risk_premium_pct"),
            display=f"{wacc_b.get('equity_risk_premium_pct')}%",
            source=rf_info.get("erp_source") or "ASSUMPTION (User Input)",
            reporting_period="Long-Term Forward ERP",
            filing_date="N/A (Model Input)",
            accession_number="N/A (Model Input)",
            currency="%",
            units="Annual %",
            type_tag="ASSUMPTION",
            xbrl_tag="User-configurable ERP constant",
            cik=cik_label,
            adjustments="Modeling assumption (user override supported)",
        ) | {"input": "Equity Risk Premium (ERP)", "tag_or_series": "User-configurable ERP constant"},
    ])

    # Valuation Assumptions Table
    s1_g = dcf.get("stage1_rev_growth_pct")
    yr5_g = forecast[-1]["growth_pct"] if forecast else wacc_b.get("terminal_growth_pct")
    cur_mult = dcf.get("current_ev_ebitda")
    drv_map = {r["metric"]: r for r in ((model.get("driver_comparison") or {}).get("rows") or [])}
    gp_r = drv_map.get("Gross Margin %") or {}
    eb_r = drv_map.get("EBITDA Margin %") or {}
    da_r = drv_map.get("D&A % of Revenue") or {}

    assumptions = [
        {
            "parameter": f"Base Revenue ({base_period})",
            "value": _fmt_curr(base_rev, market),
            "rule_or_source": f"Rolled trailing 12-month revenue ({base_period}, filed {filed_dt})",
            "data_source": f"{primary_doc_source} [{rev_m.get('tag') or 'Revenue'}, accn {rev_m.get('accn') or accn_latest}]",
            "tag": "CALCULATED" if rev_m.get("is_ttm") else "REPORTED",
        },
        {
            "parameter": "Year 1 Revenue Anchor & Yr 2–5 Fade",
            "value": f"{_fmt_curr(forecast[0]['revenue'], market) if forecast else 'N/A'} ({s1_g}% vs TTM) → {yr5_g}% Yr 5",
            "rule_or_source": f"Year 1 anchored to {dcf.get('year1_anchor_basis')}; Years 2–5 fade toward terminal growth {wacc_b.get('terminal_growth_pct')}%",
            "data_source": "SEC 10-Q YTD + 8-K Item 2.02 Guidance + Yahoo Finance Consensus",
            "tag": dcf.get("year1_anchor_type_tag") or "ASSUMPTION",
        },
        {
            "parameter": "Gross & EBITDA Margins (5Y Fade)",
            "value": f"Yr 1 EBITDA {eb_r.get('model_start_pct')}% → Yr 5 {eb_r.get('model_long_run_pct')}% (GP {gp_r.get('model_start_pct')}% → {gp_r.get('model_long_run_pct')}%)",
            "rule_or_source": "Base Case fades linearly over 5Y from latest TTM/FY to 5Y Rev-Weighted Mean; EBITDA = GAAP OpInc + CF D&A",
            "data_source": f"{primary_doc_source} [OpInc + CF D&A, COGS]",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Growth-Linked CapEx & D&A Fade",
            "value": f"Maint. ≤ {da_r.get('model_long_run_pct')}% · Growth CapEx {hb.get('growth_capex_per_dollar_rev_pct')}% of ΔRev",
            "rule_or_source": "Maintenance CapEx scales with revenue (capped at faded D&A %); Growth CapEx scales with positive ΔRevenue",
            "data_source": f"{primary_doc_source} [CapEx, D&A, Tax {wacc_b.get('effective_tax_rate_pct')}%]",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Working Capital Cycle (DSO / DIO / DPO)",
            "value": f"{hb.get('dso_days')}d / {hb.get('dio_days')}d / {hb.get('dpo_days')}d",
            "rule_or_source": "5-Year average receivable, inventory, and payable days driving annual ΔNWC",
            "data_source": f"{primary_doc_source} [AR: {ar_tag}, Inv: {inv_tag}, AP: {ap_tag}]",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Discount Rate (WACC)",
            "value": f"{wacc_b.get('wacc_pct')}%{' (User Override)' if discount_rate_override is not None else ''}",
            "rule_or_source": (
                f"We ({wacc_b.get('equity_weight_pct')}%) × Ke ({wacc_b.get('cost_of_equity_pct')}% = Rf {wacc_b.get('risk_free_rate_pct')}% + β {wacc_b.get('beta')} × ERP {wacc_b.get('equity_risk_premium_pct')}%) "
                f"+ Wd ({wacc_b.get('debt_weight_pct')}%) × Kd after-tax ({wacc_b.get('after_tax_cost_of_debt_pct')}%)"
            ),
            "data_source": f"{rf_info.get('source')} · Yahoo Finance β · User/Model ERP",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Terminal Perpetuity Growth (g)",
            "value": f"{wacc_b.get('terminal_growth_pct')}%{' (User Override)' if terminal_growth_override is not None else ''}",
            "rule_or_source": f"Capped below 10Y Risk-Free Rate ({wacc_b.get('risk_free_rate_pct')}%) and WACC - 1.5%",
            "data_source": f"{rf_info.get('source')}",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Terminal Exit EV/EBITDA Multiple",
            "value": f"{wacc_b.get('exit_ebitda_multiple')}x{' (User Override)' if exit_multiple_override is not None else ''}",
            "rule_or_source": (
                f"0.85 × current EV/EBITDA ({cur_mult}x), clamped cleanly between 9.0x and 18.0x"
                if cur_mult is not None
                else "Default 12.0x EV/EBITDA (clamped 9.0x–18.0x)"
            ),
            "data_source": f"Yahoo Finance Price ({sym}) & {primary_doc_source} EBITDA",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Cash & Equivalents Bridge Rule",
            "value": _fmt_curr(dcf.get("cash_and_equivalents"), market),
            "rule_or_source": model.get("cash_definition") or "Cash & cash equivalents",
            "data_source": f"{primary_doc_source} [Cash: {cash_tag}" + (f" + {sti_tag}" if sti_tag else "") + "]",
            "tag": model.get("cash_type_tag") or "REPORTED",
        },
    ]

    last_f = forecast[-1] if forecast else {}
    ufcf_y5 = last_f.get("unlevered_fcf")
    ebitda_y5 = last_f.get("ebitda")
    pv_5y = dcf.get("pv_ufcf_5y")
    pv_tv_p = dcf.get("pv_terminal_perp")
    pv_tv_e = dcf.get("pv_terminal_exit")
    ev_p = dcf.get("ev_perpetuity")
    ev_e = dcf.get("ev_exit_multiple")
    eq_p = dcf.get("eq_perpetuity")
    eq_e = dcf.get("eq_exit_multiple")
    tv_p = dcf.get("tv_perpetuity")
    tv_e = dcf.get("tv_exit_multiple")
    cash_v = dcf.get("cash_and_equivalents") or 0
    debt_v = dcf.get("total_debt") or 0
    mi_v = dcf.get("minority_interest") or 0
    eps_v = dcf.get("eps_ttm")
    bvps_v = dcf.get("bvps")

    verdict_txt = val_verdict.get("label") or val_verdict.get("verdict") or (
        "Verdict Withheld" if year1_revenue_check.get("withhold_verdict")
        else (f"MoS {mos_pct}%" if mos_pct is not None else "N/A")
    )

    if year1_revenue_check.get("withhold_verdict"):
        steps = [
            {
                "step": 1,
                "title": "Year 1 Revenue Guardrail Check (FAILED — Verdict Withheld)",
                "formula": "Year 1 Forecast Revenue ≥ YTD Reported Revenue + Guided Remaining Quarters",
                "calculation": year1_revenue_check.get("warning") or "Year 1 forecast below reported YTD + guidance floor.",
                "result": "VERDICT WITHHELD",
                "sources": f"{primary_doc_source} · SEC 8-K Item 2.02 · Yahoo Finance Consensus",
                "tag": "CALCULATED",
            }
        ]
    elif is_fin or not forecast:
        steps = [
            {
                "step": 1,
                "title": "5-Year Unlevered Free Cash Flow Projection",
                "formula": "UFCF = NOPAT + D&A - CapEx - ΔNWC",
                "calculation": (
                    "Skipped for Banking/Financial sector because interest & working capital are core operating inventory; Free Cash Flow does not represent distributable equity value."
                    if is_fin
                    else "Insufficient multi-year revenue / share history to project linked 5-year cash flows."
                ),
                "result": "Skipped (Financials)" if is_fin else "N/A",
                "sources": f"{primary_doc_source} ({base_period}, sector classification)",
                "tag": "CALCULATED",
            },
            {
                "step": 2,
                "title": "Discount Rate & Equity Earnings Power Basis",
                "formula": "Ke = Rf + β × ERP | WACC = We×Ke + Wd×Kd(1-t)",
                "calculation": f"Equity cost Ke = {wacc_b.get('cost_of_equity_pct')}%, WACC = {wacc_b.get('wacc_pct')}%",
                "result": f"WACC {wacc_b.get('wacc_pct')}%",
                "sources": f"{rf_info.get('source')} · Yahoo Finance β · User/Model ERP",
                "tag": "ASSUMPTION",
            },
            {
                "step": 3,
                "title": "Balance Sheet & Per-Share Equity Inputs",
                "formula": "EPS = GAAP Diluted TTM EPS | BVPS = Stockholders Equity ÷ Diluted Shares",
                "calculation": f"Net Income {_fmt_curr(ttm_ni, market)} / Equity {_fmt_curr(ttm.get('stockholders_equity'), market)} across {shares_str}",
                "result": f"EPS {_px(eps_v)} · BVPS {_px(bvps_v)}",
                "sources": f"{primary_doc_source} [{dcf.get('eps_tag') or 'EPS'}, {eq_m.get('tag') or 'Equity'}]",
                "tag": dcf.get("eps_type_tag") or "REPORTED",
            },
            {
                "step": 4,
                "title": "Intrinsic Value Calculation",
                "formula": "Graham = √(22.5 × EPS × BVPS) | EPV = EPS ÷ WACC",
                "calculation": (
                    f"Graham = √(22.5 × {_px(eps_v)} × {_px(bvps_v)}) = {_px(graham)} · EPV = {_px(eps_v)} ÷ {wacc_b.get('wacc_pct')}% = {_px(epv)}"
                    if eps_v and bvps_v
                    else f"Method used: {iv_method}"
                ),
                "result": f"{_px(iv)} ({iv_method})",
                "sources": f"{primary_doc_source} · {rf_info.get('source')}",
                "tag": "ASSUMPTION",
            },
            {
                "step": 5,
                "title": "Market Price Comparison & Valuation Verdict",
                "formula": "MoS = (IV - Price) ÷ IV · Buy Zone ≤ 0.70 × IV",
                "calculation": f"IV {_px(iv)} vs Live Price {_px(price)} → Buy Zone Max {_px(buy_zone)} (MoS {mos_pct}%)" if price else "Live market price unavailable",
                "result": verdict_txt,
                "sources": f"{quote_src} ({sym}) · buffet_config JSON",
                "tag": "ASSUMPTION",
            },
        ]
    else:
        steps = [
            {
                "step": 1,
                "title": "5-Year Linked Unlevered Free Cash Flows (Base = TTM)",
                "formula": "PV(5Y UFCF) = Σ [ (NOPAT_t + D&A_t - CapEx_t - ΔNWC_t) ÷ (1 + WACC)^t ]",
                "calculation": (
                    f"Base {base_period} ({_fmt_curr(base_rev, market)}); Yr 1 {forecast[0]['year_label']} anchored to {_fmt_curr(forecast[0]['revenue'], market)} ({dcf.get('year1_anchor_basis')}); "
                    f"Yr 5 Revenue {_fmt_curr(last_f.get('revenue'), market)}, EBITDA {_fmt_curr(ebitda_y5, market)}, "
                    f"Yr 5 UFCF {_fmt_curr(ufcf_y5, market)}, discounted at WACC {wacc_b.get('wacc_pct')}%"
                ),
                "result": _fmt_curr(pv_5y, market),
                "sources": f"{primary_doc_source} (accn {accn_latest}) · SEC 8-K Guidance · Yahoo Consensus",
                "tag": "ASSUMPTION",
            },
            {
                "step": 2,
                "title": "WACC, Terminal Value & Enterprise Value",
                "formula": "EV_perp = PV(5Y) + PV[UFCF_Yr5×(1+g)÷(WACC-g)] | EV_exit = PV(5Y) + PV[EBITDA_Yr5×Mult]",
                "calculation": (
                    f"WACC {wacc_b.get('wacc_pct')}% (Rf {wacc_b.get('risk_free_rate_pct')}% + β {wacc_b.get('beta')} × ERP {wacc_b.get('equity_risk_premium_pct')}%) | "
                    f"Perp (g={wacc_b.get('terminal_growth_pct')}%): TV {_fmt_curr(tv_p, market)} → EV {_fmt_curr(ev_p, market)} | "
                    f"Exit ({wacc_b.get('exit_ebitda_multiple')}x): TV {_fmt_curr(tv_e, market)} → EV {_fmt_curr(ev_e, market)}"
                ),
                "result": f"EV_perp {_fmt_curr(ev_p, market)} · EV_exit {_fmt_curr(ev_e, market)}",
                "sources": f"{rf_info.get('source')} · Yahoo Finance β · User/Model ERP",
                "tag": "ASSUMPTION",
            },
            {
                "step": 3,
                "title": "Enterprise Value to Equity Value Bridge",
                "formula": "Equity Value = Enterprise Value + Cash & Marketable Securities - Total Debt - Minority Interest",
                "calculation": (
                    f"+ Cash & Mkt Sec {_fmt_curr(cash_v, market)} - Debt {_fmt_curr(debt_v, market)} - MI {_fmt_curr(mi_v, market)} → "
                    f"Eq_perp = {_fmt_curr(eq_p, market)} · Eq_exit = {_fmt_curr(eq_e, market)}"
                ),
                "result": f"Eq_perp {_fmt_curr(eq_p, market)} · Eq_exit {_fmt_curr(eq_e, market)}",
                "sources": f"{primary_doc_source} [Cash: {cash_tag}" + (f" + {sti_tag}" if sti_tag else "") + f"; Debt: {debt_tag}; MI: {mi_tag}]",
                "tag": model.get("cash_type_tag") or "CALCULATED",
            },
            {
                "step": 4,
                "title": "Per-Share Value & Blending Cross-Check",
                "formula": "Blended IV = (Perpetuity IV + Exit Multiple IV) ÷ 2 (Equity ÷ Unrounded Diluted Shares)",
                "calculation": (
                    f"Divided by {shares_str} ({model.get('shares_basis') or sh_tag}): Perp IV = {_px(iv_perp)}, Exit IV = {_px(iv_exit)} → "
                    f"Mean = {_px(iv)} (Cross-checks: Graham √(22.5×EPS×BVPS) = {_px(graham)}, EPV = {_px(epv)})"
                ),
                "result": f"{_px(iv)} / share",
                "sources": f"{primary_doc_source} [{sh_tag}, accn {model.get('shares_accn') or accn_latest}]",
                "tag": "CALCULATED",
            },
            {
                "step": 5,
                "title": "Market Price Comparison & Valuation Verdict",
                "formula": "Margin of Safety = (IV - Price) ÷ IV · Buy Zone ≤ 0.70 × IV",
                "calculation": (
                    f"Intrinsic Value {_px(iv)} vs Yahoo Finance Price {_px(price)} ({as_of_day}) → Buy Zone Max {_px(buy_zone)} (MoS {mos_pct}%)"
                    if price
                    else "Live market price unavailable"
                ),
                "result": verdict_txt,
                "sources": f"{quote_src} ({sym}) · buffet_config JSON",
                "tag": "ASSUMPTION",
            },
        ]

    # Plain-English Narrative Explaining How Intrinsic Value Was Derived
    if year1_revenue_check.get("withhold_verdict"):
        narrative = (
            f"Valuation verdict for {sym} is WITHHELD because Year 1 projected revenue "
            f"failed the sanity check against reported YTD revenue plus 8-K management guidance: "
            f"{year1_revenue_check.get('warning')}"
        )
    elif iv is None:
        narrative = f"Intrinsic Value could not be computed for {sym} because sufficient historical filing data or diluted share counts were unavailable."
    elif "Blended" in iv_method:
        narrative = (
            f"We valued {sym} at {_px(iv)} per share from a {base_period} base ({_fmt_curr(base_rev, market)}), averaging Perpetuity Growth ({_px(iv_perp)}, g = {wacc_b.get('terminal_growth_pct')}%) "
            f"and {wacc_b.get('exit_ebitda_multiple')}x Exit EV/EBITDA ({_px(iv_exit)}) at {wacc_b.get('wacc_pct')}% WACC. "
            f"Year 1 revenue is anchored to {dcf.get('year1_anchor_basis')}. Historical financials come from {primary_doc_source} (accn {accn_latest}, filed {filed_dt}), "
            f"bridged with {_fmt_curr(cash_v, market)} cash & marketable securities, {_fmt_curr(debt_v, market)} debt, and {shares_str}; against Yahoo Finance price {_px(price)}, verdict is {verdict_txt}."
        )
    elif is_fin:
        narrative = (
            f"Because {sym} operates in the Financial/Banking sector where debt and interest are core operating items, standard Unlevered 3-Statement DCF is bypassed in favor of Graham's equity-based formula √(22.5 × EPS × BVPS) using {primary_doc_source}. "
            f"This yields an Intrinsic Value of {_px(iv)} per share vs Yahoo Finance price {_px(price)} ({verdict_txt})."
        )
    elif "Normalized EPV" in iv_method or "Graham" in iv_method:
        narrative = (
            f"We derived {sym}'s Intrinsic Value of {_px(iv)} per share using {iv_method} (EPS {_px(eps_v)}, WACC {wacc_b.get('wacc_pct')}%, BVPS {_px(bvps_v)}) sourced from {primary_doc_source} and {rf_info.get('source')}. "
            f"Compared against Yahoo Finance price {_px(price)}, the verdict is {verdict_txt}."
        )
    else:
        narrative = (
            f"We derived {sym}'s Intrinsic Value of {_px(iv)} per share using {iv_method} at a {wacc_b.get('wacc_pct')}% WACC from {primary_doc_source} and {rf_info.get('source')}. "
            f"Compared against Yahoo Finance price {_px(price)}, the verdict is {verdict_txt}."
        )

    return {
        "summary_narrative": narrative,
        "method_used": iv_method,
        "is_financial_override": is_fin,
        "data_sources": data_sources,
        "assumptions": assumptions,
        "steps": steps,
    }
