"""
3-Statement Linked DCF Valuation & Market-Specific WACC Engine
=============================================================
Computes institutional, auditable DCF valuations dynamically linked across:
  1. Income Statement  (Revenue -> COGS -> GP -> OpEx -> EBITDA -> D&A -> EBIT -> Int -> Tax -> NI)
  2. Balance Sheet     (AR [DSO], Inventory [DIO], AP [DPO], NWC, PP&E Rollforward, Debt/Cash)
  3. Cash Flow         (NOPAT + D&A - CapEx - dNWC = Unlevered Free Cash Flow)

Market-Specific WACC:
  - US    : 10Y US Treasury (^TNX) + Damodaran US ERP (4.60%) * Beta + After-tax Cost of Debt
  - India : 10Y India G-Sec (FRED INDIRLTLT01STM) + Damodaran India ERP (6.20%) * Beta + Cost of Debt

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
from services.accounting_audit import run_accounting_sanity_checks
from services.india_financials import fetch_india_financials
from services.sec_edgar import get_sec_company_facts, build_point_in_time_financials
from services.ticker_master import get_ticker_record, get_us_screener_snapshot_map

logger = logging.getLogger("three_statement_dcf")

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "*/*",
})

FRED_INDIA_10Y_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=INDIRLTLT01STM"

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


def get_market_risk_free_rate(market: str) -> Dict[str, Any]:
    """
    Fetch live 10-Year Government Bond Yield:
      - US    : ^TNX from Yahoo Finance
      - India : 10Y G-Sec from FRED (INDIRLTLT01STM), cached in SQLite for 24h
    """
    m = market.upper()
    now_ts = time.time()
    cached = _YIELD_CACHE.get(m)
    if cached and (now_ts - cached["ts"] < 3600):
        return cached["data"]

    if m == "US":
        rf = 0.043
        src = "Default US 10Y Treasury"
        try:
            r = _HTTP_SESSION.get(
                "https://query1.finance.yahoo.com/v8/finance/chart/%5ETNX?interval=1d&range=5d",
                timeout=6,
            )
            if r.status_code == 200:
                meta = r.json().get("chart", {}).get("result", [{}])[0].get("meta", {})
                val = meta.get("regularMarketPrice")
                if val and 0.5 <= float(val) <= 15.0:
                    rf = float(val) / 100.0
                    src = "Yahoo Finance (^TNX)"
        except Exception:
            pass
        data = {"risk_free_rate": rf, "risk_free_pct": round(rf * 100.0, 2), "erp": 0.046, "erp_pct": 4.60, "source": src}
        _YIELD_CACHE[m] = {"ts": now_ts, "data": data}
        return data

    # India 10Y G-Sec
    rf = 0.070
    src = "Default India 10Y G-Sec"
    db = SessionLocal()
    try:
        row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == "INDIA_10Y_GSEC").first()
        if row and row.fetched_at and (datetime.utcnow() - row.fetched_at < timedelta(hours=24)):
            rf = float(row.data_json.get("rate", 0.070))
            src = row.data_json.get("source", "FRED (INDIRLTLT01STM)")
        else:
            try:
                r = requests.get(FRED_INDIA_10Y_URL, timeout=10)
                if r.status_code == 200:
                    lines = [ln.strip() for ln in r.text.strip().splitlines() if ln.strip() and not ln.startswith(("observation_date", "DATE"))]
                    for ln in reversed(lines):
                        parts = ln.split(",")
                        if len(parts) >= 2 and parts[1] not in ("", "."):
                            val = float(parts[1])
                            if 2.0 <= val <= 15.0:
                                rf = val / 100.0
                                src = f"FRED INDIRLTLT01STM ({parts[0]})"
                                existing = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == "INDIA_10Y_GSEC").first()
                                payload = {"rate": rf, "source": src, "date": parts[0]}
                                if existing:
                                    existing.data_json = payload
                                    existing.fetched_at = datetime.utcnow()
                                else:
                                    db.add(MacroSeriesCache(series_id="INDIA_10Y_GSEC", data_json=payload, fetched_at=datetime.utcnow()))
                                db.commit()
                            break
            except Exception:
                db.rollback()
    finally:
        db.close()

    data = {"risk_free_rate": rf, "risk_free_pct": round(rf * 100.0, 2), "erp": 0.062, "erp_pct": 6.20, "source": src}
    _YIELD_CACHE[m] = {"ts": now_ts, "data": data}
    return data


def _fetch_us_quote_and_beta(symbol: str) -> Dict[str, Any]:
    """Fetch current US price, market cap, beta, shares via Nasdaq Snapshot + Yahoo Finance."""
    sym = symbol.upper().strip()
    snap_map = get_us_screener_snapshot_map(force_refresh=False)
    snap = snap_map.get(sym, {})

    price = snap.get("price")
    mcap = snap.get("market_cap")
    sector = snap.get("sector")
    industry = snap.get("industry")
    beta = None
    yf_shares = None

    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range=5d"
        r = _HTTP_SESSION.get(url, timeout=6)
        if r.status_code == 200:
            res = r.json().get("chart", {}).get("result", [])
            if res:
                meta = res[0].get("meta", {})
                if meta.get("regularMarketPrice") is not None:
                    price = float(meta["regularMarketPrice"])
    except Exception:
        pass

    # Only pull full yf.info for single-ticker deep analysis (or if beta/sector missing)
    try:
        t = yf.Ticker(sym, session=_HTTP_SESSION)
        info = t.info or {}
        if not price:
            price = info.get("currentPrice") or info.get("regularMarketPrice")
        if not mcap:
            mcap = info.get("marketCap")
        if info.get("beta") is not None:
            beta = float(info["beta"])
        if info.get("sharesOutstanding") is not None:
            yf_shares = float(info["sharesOutstanding"])
        if not sector and info.get("sector"):
            sector = info.get("sector")
        if not industry and info.get("industry"):
            industry = info.get("industry")
    except Exception:
        pass

    return {
        "price": float(price) if price is not None else None,
        "market_cap": float(mcap) if mcap is not None else None,
        "beta": beta,
        "yf_shares": yf_shares,
        "sector": sector,
        "industry": industry,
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
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Build the complete Linked 3-Statement DCF, WACC breakdown, Accounting Audit Gate,
    Moat Scorecard, and Buffet Layer 1 Hard Filters for either a US or Indian equity.
    """
    sym = symbol.upper().strip()
    rec = get_ticker_record(sym)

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
        filing_source = "Ind-AS (NSE/BSE)"
        latest_filing_date = raw_stmt.get("latest_filed_date")
        cik_or_isin = raw_stmt.get("isin") or (rec.get("cik_or_isin") if rec else None)
        promoter_holding_pct = raw_stmt.get("promoter_holding_pct")
        div_yield_pct = raw_stmt.get("dividend_yield_pct")
    else:
        market = "US"
        currency = "USD"
        currency_symbol = "$"
        q_info = _fetch_us_quote_and_beta(sym)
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
        price = q_info.get("price")
        yf_mcap = q_info.get("market_cap")
        beta = q_info.get("beta")
        yf_shares = q_info.get("yf_shares")
        sector = q_info.get("sector") or (rec.get("sector") if rec else None)
        industry = q_info.get("industry")
        entity_name = pit.get("entity_name") or (rec.get("company_name") if rec else sym)
        filing_source = "SEC 10-K / 10-Q"
        latest_filing_date = pit.get("latest_filed_date")
        cik_or_isin = pit.get("cik")
        promoter_holding_pct = None
        div_yield_pct = None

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

    # Market Cap in native currency (USD or INR)
    market_cap = yf_mcap or ((price * diluted_shares) if (price and diluted_shares) else None)
    is_fin = _is_financial(sector, industry)

    # 2. Historical 5-Year Baseline Drivers & Fundamental Ratios
    last5 = annual[-5:]
    rev_vals = [r["revenue"] for r in last5 if r.get("revenue") and r["revenue"] > 0]
    gp_margins = [r["gross_profit"] / r["revenue"] for r in last5 if r.get("gross_profit") is not None and r.get("revenue") and r["revenue"] > 0]
    ebit_margins = [r["operating_income"] / r["revenue"] for r in last5 if r.get("operating_income") is not None and r.get("revenue") and r["revenue"] > 0]
    ebitda_margins = [r["ebitda"] / r["revenue"] for r in last5 if r.get("ebitda") is not None and r.get("revenue") and r["revenue"] > 0]
    da_pcts = [r["depreciation_amortization"] / r["revenue"] for r in last5 if r.get("depreciation_amortization") is not None and r.get("revenue") and r["revenue"] > 0]
    capex_pcts = [r["capex"] / r["revenue"] for r in last5 if r.get("capex") is not None and r.get("revenue") and r["revenue"] > 0]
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

    avg_gp_margin = sum(gp_margins) / len(gp_margins) if gp_margins else 0.40
    avg_ebitda_margin = sum(ebitda_margins) / len(ebitda_margins) if ebitda_margins else (
        (sum(ebit_margins) / len(ebit_margins) + 0.04) if ebit_margins else 0.18
    )
    avg_da_pct = sum(da_pcts) / len(da_pcts) if da_pcts else 0.04
    avg_capex_pct = sum(capex_pcts) / len(capex_pcts) if capex_pcts else avg_da_pct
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

    # Latest solvency ratios
    latest_ann = enriched_annual[-1] if enriched_annual else {}
    ttm_eq = ttm.get("stockholders_equity") or latest_ann.get("stockholders_equity")
    ttm_debt = ttm.get("total_debt") if ttm.get("total_debt") is not None else (latest_ann.get("total_debt") or 0.0)
    ttm_cash = ttm.get("cash_and_equivalents") if ttm.get("cash_and_equivalents") is not None else (latest_ann.get("cash_and_equivalents") or 0.0)
    ttm_mi = ttm.get("minority_interest") if ttm.get("minority_interest") is not None else (latest_ann.get("minority_interest") or 0.0)
    ttm_ebit = ttm.get("operating_income") or latest_ann.get("operating_income")
    ttm_int = ttm.get("interest_expense") or latest_ann.get("interest_expense")

    de_ratio = _safe_div(ttm_debt, ttm_eq) if (ttm_debt is not None and ttm_eq and ttm_eq > 0) else None
    debt_free = bool(ttm_ebit and ttm_ebit > 0 and (ttm_debt or 0) == 0 and not (ttm_int and ttm_int > 0))
    # No placeholder coverage numbers: debt-free companies are flagged instead of shown as e.g. 99x
    int_cov = _safe_div(ttm_ebit, ttm_int) if (ttm_ebit is not None and ttm_int and ttm_int > 0) else None
    curr_ratio = _safe_div(ttm.get("current_assets"), ttm.get("current_liabilities"))
    op_margin_pct = (_safe_div(ttm_ebit, ttm.get("revenue")) * 100.0) if (ttm_ebit is not None and ttm.get("revenue")) else None
    fcf_margin_pct = (_safe_div(ttm.get("free_cash_flow"), ttm.get("revenue")) * 100.0) if (ttm.get("free_cash_flow") is not None and ttm.get("revenue")) else None

    # 3. Market-Specific WACC Calculation
    rf_info = get_market_risk_free_rate(market)
    rf = rf_info["risk_free_rate"]
    erp = rf_info["erp"]
    eff_beta = max(0.5, min(2.0, beta if beta is not None else 1.0))
    cost_of_equity = rf + eff_beta * erp

    raw_kd = (_safe_div(ttm_int, ttm_debt) if (ttm_int and ttm_debt and ttm_debt > 0) else (rf + 0.015))
    pre_tax_kd = max(rf, min(0.14, raw_kd or (rf + 0.015)))
    after_tax_kd = pre_tax_kd * (1.0 - avg_tax_rate)

    eq_weight = market_cap if (market_cap and market_cap > 0) else (ttm_eq or 1.0)
    debt_weight = ttm_debt or 0.0
    total_cap = max(1.0, eq_weight + debt_weight)
    w_e = eq_weight / total_cap
    w_d = debt_weight / total_cap

    computed_wacc = max(0.065, min(0.16, w_e * cost_of_equity + w_d * after_tax_kd))
    wacc = discount_rate_override if discount_rate_override is not None else computed_wacc

    # Terminal Perpetuity Growth capped strictly below Risk-Free Rate / long-term nominal GDP
    max_term_g = min(0.035, rf - 0.005) if market == "US" else min(0.055, rf - 0.01)
    default_term_g = max(0.02, min(max_term_g, 0.025 if market == "US" else 0.045))
    term_g = min(wacc - 0.015, terminal_growth_override if terminal_growth_override is not None else default_term_g)
    term_g = max(0.01, term_g)

    # 4. Linked 3-Statement Forecast (Years 1–5 + Terminal Year)
    base_rev = ttm.get("revenue") or latest_ann.get("revenue")
    hist_g = ((rev_cagr_5y or 8.0) / 100.0) * 0.85
    stage1_rev_g = max(0.02, min(0.18 if market == "IN" else 0.15, hist_g))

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

    # Default exit multiple derived conservatively from market & company quality
    cur_ebitda = ttm.get("ebitda") or (ttm_ebit + (ttm.get("depreciation_amortization") or 0.0) if ttm_ebit else None)
    cur_ev = (market_cap + ttm_debt - ttm_cash) if (market_cap and ttm_debt is not None) else None
    cur_ev_ebitda = _safe_div(cur_ev, cur_ebitda) if (cur_ev and cur_ebitda and cur_ebitda > 0) else None
    default_exit_mult = min(18.0, max(9.0, (cur_ev_ebitda * 0.85) if cur_ev_ebitda else 12.0))
    exit_multiple = exit_multiple_override if exit_multiple_override is not None else round(default_exit_mult, 1)

    if base_rev and base_rev > 0 and diluted_shares and diluted_shares > 0 and not is_fin:
        prev_rev = base_rev
        prev_nwc = base_nwc
        prev_ppe = base_ppe or (base_rev * 0.25)
        cur_debt = ttm_debt or 0.0
        base_fy = int(latest_ann.get("fiscal_year") or datetime.utcnow().year)

        for t_yr in range(1, 6):
            fade = (t_yr - 1) / 4.0
            g_t = stage1_rev_g * (1.0 - fade * 0.45) + term_g * (fade * 0.45)
            rev_t = prev_rev * (1.0 + g_t)
            cogs_t = rev_t * (1.0 - avg_gp_margin)
            gp_t = rev_t - cogs_t
            ebitda_t = rev_t * avg_ebitda_margin
            da_t = rev_t * avg_da_pct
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

            capex_t = rev_t * avg_capex_pct
            ppe_t = max(0.0, prev_ppe + capex_t - da_t)

            nopat_t = ebit_t * (1.0 - avg_tax_rate)
            ufcf_t = nopat_t + da_t - capex_t - dnwc_t
            pv_t = ufcf_t / pow(1.0 + wacc, t_yr)
            pv_ufcf_sum += pv_t

            forecast_rows.append({
                "year_label": f"FY{base_fy + t_yr}E",
                "growth_pct": round(g_t * 100.0, 2),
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
                "capex": round(capex_t, 0),
                "ppe_net": round(ppe_t, 0),
                "nopat": round(nopat_t, 0),
                "unlevered_fcf": round(ufcf_t, 0),
                "present_value_ufcf": round(pv_t, 0),
            })

            prev_rev = rev_t
            prev_nwc = nwc_t
            prev_ppe = ppe_t
            ebitda_yr5 = ebitda_t
            ufcf_yr5 = ufcf_t

        if ufcf_yr5 is not None and (wacc - term_g) > 0.005:
            tv_perp = (ufcf_yr5 * (1.0 + term_g)) / (wacc - term_g)
            pv_tv_perp = tv_perp / pow(1.0 + wacc, 5)
            ev_perp = pv_ufcf_sum + pv_tv_perp
            eq_perp = ev_perp + (ttm_cash or 0.0) - (ttm_debt or 0.0) - (ttm_mi or 0.0)
            intrinsic_perp_sh = eq_perp / diluted_shares

        if ebitda_yr5 is not None and ebitda_yr5 > 0:
            tv_exit = ebitda_yr5 * exit_multiple
            pv_tv_exit = tv_exit / pow(1.0 + wacc, 5)
            ev_exit = pv_ufcf_sum + pv_tv_exit
            eq_exit = ev_exit + (ttm_cash or 0.0) - (ttm_debt or 0.0) - (ttm_mi or 0.0)
            intrinsic_exit_sh = eq_exit / diluted_shares

    # Graham Number & Normalized EPV cross-verification
    eps_ttm = _safe_div(ttm.get("net_income"), diluted_shares) if (ttm.get("net_income") and diluted_shares) else None
    bvps = _safe_div(ttm_eq, diluted_shares) if (ttm_eq and diluted_shares) else None
    graham_iv = round(math.sqrt(22.5 * eps_ttm * bvps), 2) if (eps_ttm and eps_ttm > 0 and bvps and bvps > 0) else None
    epv_iv = round(eps_ttm / wacc, 2) if (eps_ttm and eps_ttm > 0) else None

    # Primary Intrinsic Value: Blended 3-Statement DCF (mean of Perpetuity Growth & Exit Multiple if both valid), fallback to Graham/EPV for Financials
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
    buffet_pass = all([f_mcap, f_roe, f_roic, f_de, f_ic, f_sales, f_profit, f_mos])

    model = {
        "available": True,
        "symbol": sym,
        "company_name": entity_name,
        "market": market,
        "exchange": rec.get("exchange") if rec else ("NSE" if sym.endswith(".NS") else "US"),
        "index_tags": rec.get("index_tags", []) if rec else [],
        "cik_or_isin": cik_or_isin,
        "currency": currency,
        "currency_symbol": currency_symbol,
        "sector": sector,
        "industry": industry,
        "is_financial": is_fin,
        "market_price": round(price, 2) if price else None,
        "market_cap": round(market_cap, 0) if market_cap else None,
        "diluted_shares": round(diluted_shares, 0) if diluted_shares else None,
        "promoter_holding_pct": promoter_holding_pct,
        "dividend_yield_pct": div_yield_pct,
        "verification_badge": audit_gate,
        "wacc_breakdown": {
            "market": market,
            "risk_free_rate_pct": rf_info["risk_free_pct"],
            "risk_free_source": rf_info["source"],
            "equity_risk_premium_pct": rf_info["erp_pct"],
            "beta": round(eff_beta, 2),
            "cost_of_equity_pct": round(cost_of_equity * 100.0, 2),
            "pre_tax_cost_of_debt_pct": round(pre_tax_kd * 100.0, 2),
            "effective_tax_rate_pct": round(avg_tax_rate * 100.0, 1),
            "after_tax_cost_of_debt_pct": round(after_tax_kd * 100.0, 2),
            "equity_weight_pct": round(w_e * 100.0, 1),
            "debt_weight_pct": round(w_d * 100.0, 1),
            "wacc_pct": round(wacc * 100.0, 2),
            "terminal_growth_pct": round(term_g * 100.0, 2),
            "exit_ebitda_multiple": exit_multiple,
        },
        "historical_baseline": {
            "revenue_cagr_5y_pct": round(rev_cagr_5y, 2) if rev_cagr_5y is not None else None,
            "revenue_cagr_10y_pct": round(rev_cagr_10y, 2) if rev_cagr_10y is not None else None,
            "net_income_cagr_5y_pct": round(ni_cagr_5y, 2) if ni_cagr_5y is not None else None,
            "fcf_cagr_5y_pct": round(fcf_cagr_5y, 2) if fcf_cagr_5y is not None else None,
            "gross_margin_5y_pct": round(avg_gp_margin * 100.0, 2),
            "ebitda_margin_5y_pct": round(avg_ebitda_margin * 100.0, 2),
            "da_pct_revenue": round(avg_da_pct * 100.0, 2),
            "capex_pct_revenue": round(avg_capex_pct * 100.0, 2),
            "dso_days": round(avg_dso, 1),
            "dio_days": round(avg_dio, 1),
            "dpo_days": round(avg_dpo, 1),
            "roe_5y_avg_pct": round(roe_5y_avg, 2) if roe_5y_avg is not None else None,
            "roic_5y_avg_pct": round(roic_5y_avg, 2) if roic_5y_avg is not None else None,
            "roic_10y_avg_pct": round(roic_10y_avg, 2) if roic_10y_avg is not None else None,
            "roic_10y_avg_strict_pct": round(roic_10y_avg_strict, 2) if roic_10y_avg_strict is not None else None,
            "roic_latest_pct": round(roic_latest, 2) if roic_latest is not None else None,
            "roe_5y_years": len(roes),
            "roic_5y_years": len(roics),
            "roic_10y_years": len(roic_10y_vals),
            "fiscal_years_available": len(enriched_annual),
            "debt_free": debt_free,
            "operating_margin_ttm_pct": round(op_margin_pct, 2) if op_margin_pct is not None else None,
            "fcf_margin_ttm_pct": round(fcf_margin_pct, 2) if fcf_margin_pct is not None else None,
            "debt_to_equity": round(de_ratio, 3) if de_ratio is not None else None,
            "interest_coverage": round(int_cov, 2) if int_cov is not None else None,
            "current_ratio": round(curr_ratio, 2) if curr_ratio is not None else None,
        },
        "dcf_valuation": {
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
            "bvps": round(bvps, 2) if bvps is not None else None,
            "stage1_rev_growth_pct": round(stage1_rev_g * 100.0, 2),
            "current_ev_ebitda": round(cur_ev_ebitda, 2) if cur_ev_ebitda is not None else None,
            "pv_ufcf_5y": round(pv_ufcf_sum, 0) if pv_ufcf_sum else None,
            "pv_terminal_perp": round(pv_tv_perp, 0) if pv_tv_perp else None,
            "pv_terminal_exit": round(pv_tv_exit, 0) if pv_tv_exit else None,
            "cash_and_equivalents": round(ttm_cash, 0) if ttm_cash is not None else 0,
            "total_debt": round(ttm_debt, 0) if ttm_debt is not None else 0,
            "minority_interest": round(ttm_mi, 0) if ttm_mi is not None else 0,
            "owner_earnings_ttm": round(ttm.get("owner_earnings"), 0) if ttm.get("owner_earnings") is not None else None,
            "free_cash_flow_ttm": round(ttm.get("free_cash_flow"), 0) if ttm.get("free_cash_flow") is not None else None,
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

    # Buffet Layer 1 / 2 / 3 signals (config-driven thresholds; N/A instead of invented values)
    try:
        from services.buffet_layers import evaluate_buffet_layers
        layers = evaluate_buffet_layers(model, force_refresh=force_refresh)
        model["buffet_layers"] = layers
        model["moat_analysis"]["buffet_pass"] = layers["layer1"]["pass"]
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
        merged_tags=merged_tags,
        rf_info=rf_info,
        audit_gate=audit_gate,
        discount_rate_override=discount_rate_override,
        terminal_growth_override=terminal_growth_override,
        exit_multiple_override=exit_multiple_override,
    )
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
    merged_tags: Dict[str, Any],
    rf_info: Dict[str, Any],
    audit_gate: Dict[str, Any],
    discount_rate_override: Optional[float],
    terminal_growth_override: Optional[float],
    exit_multiple_override: Optional[float],
) -> Dict[str, Any]:
    """Build transparent Valuation Assumptions, Exact Data Sources, and 5-Step IV Derivation."""
    market = model["market"]
    sym = model["symbol"]
    cur_sym = model["currency_symbol"]
    is_fin = bool(model.get("is_financial"))
    dcf = model.get("dcf_valuation", {}) or {}
    wacc_b = model.get("wacc_breakdown", {}) or {}
    hb = model.get("historical_baseline", {}) or {}
    forecast = model.get("forecast_3statement", []) or []
    layers = model.get("buffet_layers") or {}
    val_verdict = (layers.get("valuation") or {}) if layers else {}

    filing_src = audit_gate.get("filing_source") or ("SEC 10-K / 10-Q" if market == "US" else "Ind-AS (NSE/BSE)")
    filed_dt = audit_gate.get("latest_filing_date") or "Latest Filing"
    cik_isin = model.get("cik_or_isin") or sym
    primary_doc_source = (
        f"SEC EDGAR {filing_src} (CIK {cik_isin}, filed {filed_dt})"
        if market == "US"
        else f"Yahoo Finance {filing_src} ({sym}, period {filed_dt})"
    )
    as_of_day = str(model.get("updated_at") or datetime.utcnow().isoformat())[:10]

    def _px(x: Optional[float]) -> str:
        return f"{cur_sym}{x:,.2f}" if x is not None else "N/A"

    last_hist = model["historical_3statement_audit"][-1] if model.get("historical_3statement_audit") else {}
    base_rev = last_hist.get("revenue")
    ttm_ebitda = last_hist.get("ebitda") or last_hist.get("operating_income")
    ttm_ni = last_hist.get("net_income")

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
    split_adj = audit_gate.get("unit_split_check") == "ADJUSTED"

    # Raw Input Data Sources Provenance Table
    ar_tag = merged_tags.get("accounts_receivable") or "N/A"
    inv_tag = merged_tags.get("inventory") or "N/A"
    ap_tag = merged_tags.get("accounts_payable") or "N/A"
    cash_tag = merged_tags.get("cash_and_equivalents") or "N/A"
    debt_tag = merged_tags.get("total_debt") or " + ".join(
        t for t in (merged_tags.get("long_term_debt"), merged_tags.get("short_term_debt")) if t
    ) or "N/A"
    mi_tag = merged_tags.get("minority_interest") or "0 / Not Reported"
    sh_tag = merged_tags.get("diluted_shares") or merged_tags.get("common_shares_outstanding") or "sharesOutstanding"
    quote_src = "Yahoo Finance (chart / Ticker.info) + Nasdaq Screener API" if market == "US" else "Yahoo Finance (chart / Ticker.info)"
    rf_series = "^TNX" if market == "US" else "INDIRLTLT01STM"

    data_sources = [
        {
            "input": "Base Revenue (Latest FY / TTM)",
            "value": _fmt_curr(base_rev, market),
            "source": primary_doc_source,
            "tag_or_series": merged_tags.get("revenue") or "N/A",
            "as_of": filed_dt,
        },
        {
            "input": "Operating Income / EBITDA & Margins",
            "value": f"EBITDA {_fmt_curr(ttm_ebitda, market)} · GP {hb.get('gross_margin_5y_pct')}% · EBITDA {hb.get('ebitda_margin_5y_pct')}%",
            "source": primary_doc_source,
            "tag_or_series": " / ".join(t for t in (merged_tags.get("operating_income"), merged_tags.get("ebitda"), merged_tags.get("cost_of_revenue")) if t) or "N/A",
            "as_of": filed_dt,
        },
        {
            "input": "CapEx & D&A",
            "value": f"CapEx {hb.get('capex_pct_revenue')}% rev · D&A {hb.get('da_pct_revenue')}% rev",
            "source": primary_doc_source,
            "tag_or_series": " / ".join(t for t in (merged_tags.get("capex"), merged_tags.get("depreciation_amortization")) if t) or "N/A",
            "as_of": filed_dt,
        },
        {
            "input": "Working Capital (AR / Inv / AP)",
            "value": f"DSO {hb.get('dso_days')}d · DIO {hb.get('dio_days')}d · DPO {hb.get('dpo_days')}d",
            "source": primary_doc_source,
            "tag_or_series": f"AR: {ar_tag}; Inv: {inv_tag}; AP: {ap_tag}",
            "as_of": filed_dt,
        },
        {
            "input": "Cash, Total Debt & Minority Interest",
            "value": f"Cash {_fmt_curr(dcf.get('cash_and_equivalents'), market)} · Debt {_fmt_curr(dcf.get('total_debt'), market)} · MI {_fmt_curr(dcf.get('minority_interest'), market)}",
            "source": primary_doc_source,
            "tag_or_series": f"Cash: {cash_tag}; Debt: {debt_tag}; MI: {mi_tag}",
            "as_of": filed_dt,
        },
        {
            "input": "Diluted Shares Outstanding",
            "value": shares_str,
            "source": f"Yahoo Finance sharesOutstanding (split-aligned; {primary_doc_source})" if split_adj else primary_doc_source,
            "tag_or_series": f"Yahoo sharesOutstanding ({sh_tag})" if split_adj else sh_tag,
            "as_of": as_of_day if split_adj else filed_dt,
        },
        {
            "input": "Live Market Price & Beta (β)",
            "value": f"{_px(price)} · β = {wacc_b.get('beta')}",
            "source": quote_src,
            "tag_or_series": f"{sym} (regularMarketPrice / beta)",
            "as_of": as_of_day,
        },
        {
            "input": "10-Year Risk-Free Rate (Rf)",
            "value": f"{wacc_b.get('risk_free_rate_pct')}%",
            "source": rf_info.get("source") or ("Yahoo Finance ^TNX" if market == "US" else "FRED INDIRLTLT01STM"),
            "tag_or_series": rf_series,
            "as_of": as_of_day,
        },
        {
            "input": "Equity Risk Premium (ERP)",
            "value": f"{wacc_b.get('equity_risk_premium_pct')}%",
            "source": "Aswath Damodaran Country ERP Dataset",
            "tag_or_series": f"Damodaran {'US' if market == 'US' else 'India'} ERP Constant",
            "as_of": "Annual Dataset",
        },
    ]

    # Valuation Assumptions Table
    rev_cagr = hb.get("revenue_cagr_5y_pct")
    s1_g = dcf.get("stage1_rev_growth_pct")
    yr5_g = forecast[-1]["growth_pct"] if forecast else wacc_b.get("terminal_growth_pct")
    cur_mult = dcf.get("current_ev_ebitda")

    assumptions = [
        {
            "parameter": "Base Revenue (TTM / FY)",
            "value": _fmt_curr(base_rev, market),
            "rule_or_source": f"Actual reported trailing/annual revenue ({filed_dt})",
            "data_source": f"{primary_doc_source} [{merged_tags.get('revenue') or 'N/A'}]",
            "tag": "FACT",
        },
        {
            "parameter": "Stage 1 Revenue Growth (Yr 1 → Yr 5 Fade)",
            "value": f"{s1_g}% → {yr5_g}%",
            "rule_or_source": f"85% × 5Y Rev CAGR ({rev_cagr if rev_cagr is not None else 8.0}%), clamped 2%–{'18' if market == 'IN' else '15'}%, fading 45% toward terminal g by Yr 5",
            "data_source": f"{primary_doc_source} [{merged_tags.get('revenue') or 'N/A'}]",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Gross & EBITDA Margins",
            "value": f"GP {hb.get('gross_margin_5y_pct')}% · EBITDA {hb.get('ebitda_margin_5y_pct')}%",
            "rule_or_source": "5-Year historical mean margins held across Yr 1–5 linked income statement",
            "data_source": f"{primary_doc_source} [{merged_tags.get('operating_income') or 'EBIT'} / {merged_tags.get('cost_of_revenue') or 'COGS'}]",
            "tag": "FACT / ASSUMPTION",
        },
        {
            "parameter": "Reinvestment & Effective Tax",
            "value": f"CapEx {hb.get('capex_pct_revenue')}% · D&A {hb.get('da_pct_revenue')}% · Tax {wacc_b.get('effective_tax_rate_pct')}%",
            "rule_or_source": "5-Year historical ratios of revenue and pretax income",
            "data_source": f"{primary_doc_source} [{merged_tags.get('capex') or 'CapEx'}, {merged_tags.get('depreciation_amortization') or 'D&A'}]",
            "tag": "FACT / ASSUMPTION",
        },
        {
            "parameter": "Working Capital Cycle (DSO / DIO / DPO)",
            "value": f"{hb.get('dso_days')}d / {hb.get('dio_days')}d / {hb.get('dpo_days')}d",
            "rule_or_source": "5-Year average receivable, inventory, and payable days driving annual ΔNWC",
            "data_source": f"{primary_doc_source} [AR: {ar_tag}, Inv: {inv_tag}, AP: {ap_tag}]",
            "tag": "FACT / ASSUMPTION",
        },
        {
            "parameter": "Discount Rate (WACC)",
            "value": f"{wacc_b.get('wacc_pct')}%{' (User Override)' if discount_rate_override is not None else ''}",
            "rule_or_source": (
                f"We ({wacc_b.get('equity_weight_pct')}%) × Ke ({wacc_b.get('cost_of_equity_pct')}% = Rf {wacc_b.get('risk_free_rate_pct')}% + β {wacc_b.get('beta')} × ERP {wacc_b.get('equity_risk_premium_pct')}%) "
                f"+ Wd ({wacc_b.get('debt_weight_pct')}%) × Kd after-tax ({wacc_b.get('after_tax_cost_of_debt_pct')}%)"
            ),
            "data_source": f"{rf_info.get('source')} ({rf_series}) · Yahoo β · Damodaran ERP",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Terminal Perpetuity Growth (g)",
            "value": f"{wacc_b.get('terminal_growth_pct')}%{' (User Override)' if terminal_growth_override is not None else ''}",
            "rule_or_source": f"Capped strictly below 10Y Risk-Free Rate ({wacc_b.get('risk_free_rate_pct')}%) and WACC - 1.5%",
            "data_source": f"{rf_info.get('source')} ({rf_series})",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Terminal Exit EV/EBITDA Multiple",
            "value": f"{wacc_b.get('exit_ebitda_multiple')}x{' (User Override)' if exit_multiple_override is not None else ''}",
            "rule_or_source": (
                f"0.85 × current EV/EBITDA ({cur_mult}x), clamped cleanly between 9.0x and 18.0x"
                if cur_mult is not None
                else "Default conservative 12.0x EV/EBITDA (clamped 9.0x–18.0x)"
            ),
            "data_source": f"Yahoo Price ({sym}) & {primary_doc_source} EBITDA",
            "tag": "ASSUMPTION",
        },
        {
            "parameter": "Margin of Safety Buy-Zone Rule",
            "value": "≥ 30% Discount (Buy ≤ 0.70 × IV)",
            "rule_or_source": "Buffet Layer 1 valuation threshold from market config JSON",
            "data_source": f"buffet_config/config_{'us' if market == 'US' else 'india'}.json",
            "tag": "ASSUMPTION",
        },
    ]

    # Step-by-Step Intrinsic Value Derivation (5 Ordered Steps with Sources)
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
        f"MoS {mos_pct}%" if mos_pct is not None else "N/A"
    )

    if is_fin or not forecast:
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
                "sources": f"{primary_doc_source} (sector classification & statement completeness)",
                "tag": "INTERPRETATION",
            },
            {
                "step": 2,
                "title": "Terminal Value (Perpetuity Growth & Exit Multiple)",
                "formula": "TV_perp = UFCF_Yr5 × (1 + g) ÷ (WACC - g) | TV_exit = EBITDA_Yr5 × Exit Multiple",
                "calculation": "Not applied when 3-Statement DCF is bypassed; equity-based Graham & Earnings Power valuation used directly.",
                "result": "Bypassed",
                "sources": f"{rf_info.get('source')} · Yahoo β",
                "tag": "ASSUMPTION",
            },
            {
                "step": 3,
                "title": "Balance Sheet & Per-Share Equity Inputs",
                "formula": "EPS = Net Income ÷ Diluted Shares | BVPS = Stockholders Equity ÷ Diluted Shares",
                "calculation": f"Net Income {_fmt_curr(ttm_ni, market)} / Equity {_fmt_curr(last_hist.get('stockholders_equity'), market)} across {shares_str}",
                "result": f"EPS {_px(eps_v)} · BVPS {_px(bvps_v)}",
                "sources": f"{primary_doc_source} [{merged_tags.get('net_income') or 'NetIncome'}, {merged_tags.get('stockholders_equity') or 'Equity'}]",
                "tag": "FACT",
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
                "sources": f"{primary_doc_source} + {rf_info.get('source')}",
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
                "title": "5-Year Linked Unlevered Free Cash Flows",
                "formula": "PV(5Y UFCF) = Σ [ (NOPAT_t + D&A_t - CapEx_t - ΔNWC_t) ÷ (1 + WACC)^t ]",
                "calculation": (
                    f"{len(forecast)} linked forecast years ({forecast[0]['year_label']}–{last_f['year_label']}); "
                    f"Yr 5 Revenue {_fmt_curr(last_f.get('revenue'), market)}, EBITDA {_fmt_curr(ebitda_y5, market)}, "
                    f"Yr 5 UFCF {_fmt_curr(ufcf_y5, market)}, discounted at WACC {wacc_b.get('wacc_pct')}%"
                ),
                "result": _fmt_curr(pv_5y, market),
                "sources": f"{primary_doc_source} [{merged_tags.get('revenue') or 'Rev'}, {merged_tags.get('capex') or 'CapEx'}, {ar_tag}, {ap_tag}] · {rf_info.get('source')}",
                "tag": "ASSUMPTION",
            },
            {
                "step": 2,
                "title": "Terminal Value & Enterprise Value (Dual Cross-Check)",
                "formula": "EV_perp = PV(5Y) + PV[UFCF_Yr5×(1+g)÷(WACC-g)] | EV_exit = PV(5Y) + PV[EBITDA_Yr5×Mult]",
                "calculation": (
                    f"Perpetuity (g={wacc_b.get('terminal_growth_pct')}%): TV {_fmt_curr(tv_p, market)} → PV(TV) {_fmt_curr(pv_tv_p, market)} + PV(5Y) {_fmt_curr(pv_5y, market)} = EV {_fmt_curr(ev_p, market)} | "
                    f"Exit ({wacc_b.get('exit_ebitda_multiple')}x): TV {_fmt_curr(tv_e, market)} → PV(TV) {_fmt_curr(pv_tv_e, market)} = EV {_fmt_curr(ev_e, market)}"
                ),
                "result": f"EV_perp {_fmt_curr(ev_p, market)} · EV_exit {_fmt_curr(ev_e, market)}",
                "sources": f"{rf_info.get('source')} ({rf_series}) · Yahoo β · Damodaran ERP",
                "tag": "ASSUMPTION",
            },
            {
                "step": 3,
                "title": "Enterprise Value to Equity Value Bridge",
                "formula": "Equity Value = Enterprise Value + Cash & Equivalents - Total Debt - Minority Interest",
                "calculation": (
                    f"+ Cash {_fmt_curr(cash_v, market)} - Debt {_fmt_curr(debt_v, market)} - MI {_fmt_curr(mi_v, market)} → "
                    f"Eq_perp = {_fmt_curr(eq_p, market)} · Eq_exit = {_fmt_curr(eq_e, market)}"
                ),
                "result": f"Eq_perp {_fmt_curr(eq_p, market)} · Eq_exit {_fmt_curr(eq_e, market)}",
                "sources": f"{primary_doc_source} [Cash: {cash_tag}; Debt: {debt_tag}; MI: {mi_tag}]",
                "tag": "FACT",
            },
            {
                "step": 4,
                "title": "Per-Share Value & Blending Cross-Check",
                "formula": "Blended IV = (Perpetuity IV + Exit Multiple IV) ÷ 2 (Equity ÷ Diluted Shares)",
                "calculation": (
                    f"Divided by {shares_str}: Perp IV = {_px(iv_perp)}, Exit IV = {_px(iv_exit)} → "
                    f"Mean = {_px(iv)} (Cross-checks: Graham √(22.5×EPS×BVPS) = {_px(graham)}, EPV = {_px(epv)})"
                ),
                "result": f"{_px(iv)} / share",
                "sources": f"{'Yahoo Finance sharesOutstanding (split-aligned)' if split_adj else primary_doc_source} [{sh_tag}]",
                "tag": "ASSUMPTION",
            },
            {
                "step": 5,
                "title": "Market Price Comparison & Valuation Verdict",
                "formula": "Margin of Safety = (IV - Price) ÷ IV · Buy Zone ≤ 0.70 × IV",
                "calculation": (
                    f"Intrinsic Value {_px(iv)} vs Live Price {_px(price)} → Buy Zone Max {_px(buy_zone)} (MoS {mos_pct}%)"
                    if price
                    else "Live market price unavailable"
                ),
                "result": verdict_txt,
                "sources": f"{quote_src} ({sym}) · buffet_config JSON",
                "tag": "ASSUMPTION",
            },
        ]

    # Plain-English Narrative Explaining How Intrinsic Value Was Derived
    if iv is None:
        narrative = f"Intrinsic Value could not be computed for {sym} because sufficient historical filing data or diluted share counts were unavailable."
    elif "Blended" in iv_method:
        narrative = (
            f"We valued {sym} at {_px(iv)} per share by averaging two linked 5-year 3-Statement DCF terminal models discounted at a market-specific {wacc_b.get('wacc_pct')}% WACC: "
            f"{_px(iv_perp)} from Perpetuity Growth (g = {wacc_b.get('terminal_growth_pct')}%) and {_px(iv_exit)} from a {wacc_b.get('exit_ebitda_multiple')}x Exit EV/EBITDA multiple. "
            f"Historical cash flows & balance sheet figures come from {primary_doc_source}, adjusted for {_fmt_curr(cash_v, market)} cash, {_fmt_curr(debt_v, market)} debt, and {shares_str}; against live Yahoo Finance price {_px(price)}, the verdict is {verdict_txt}."
        )
    elif is_fin:
        narrative = (
            f"Because {sym} operates in the Financial/Banking sector where debt and interest are core operating items, standard Unlevered 3-Statement DCF is bypassed in favor of Graham's equity-based formula √(22.5 × EPS × BVPS) using {primary_doc_source}. "
            f"This yields an Intrinsic Value of {_px(iv)} per share vs live Yahoo Finance price {_px(price)} ({verdict_txt})."
        )
    elif "Normalized EPV" in iv_method or "Graham" in iv_method:
        narrative = (
            f"We derived {sym}'s Intrinsic Value of {_px(iv)} per share using {iv_method} (EPS {_px(eps_v)}, WACC {wacc_b.get('wacc_pct')}%, BVPS {_px(bvps_v)}) sourced from {primary_doc_source} and {rf_info.get('source')}. "
            f"Compared against live price {_px(price)}, the stock carries verdict {verdict_txt}."
        )
    else:
        narrative = (
            f"We derived {sym}'s Intrinsic Value of {_px(iv)} per share using {iv_method} at a {wacc_b.get('wacc_pct')}% WACC from {primary_doc_source} and {rf_info.get('source')}. "
            f"Compared against live Yahoo Finance price {_px(price)}, the verdict is {verdict_txt}."
        )

    return {
        "summary_narrative": narrative,
        "method_used": iv_method,
        "is_financial_override": is_fin,
        "data_sources": data_sources,
        "assumptions": assumptions,
        "steps": steps,
    }
