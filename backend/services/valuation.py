"""
Fundamental Ratios, Buffett Valuation & Macro Indicator Engine
==============================================================
Combines normalized SEC EDGAR Company Facts data with Yahoo Finance live/historical
price data to compute:
  - Profitability: ROE, ROIC / ROCE, Operating Margin, FCF Margin (10Y + TTM)
  - Solvency & Safety: Debt-to-Equity, Interest Coverage, Current Ratio
  - Multi-Year Growth: 5Y & 10Y Revenue, Net Income, and FCF CAGRs
  - Buffett Valuation: Owner Earnings, 10-Year DCF Intrinsic Value, Margin of Safety %
  - Buffett Quality Screen Flag (5Y ROE>15%, 5Y ROIC>15%, D/E<=0.5, +FCF, >=30% MoS)
  - Macro Buffett Indicator (^W5000 Wilshire 5000 / FRED US GDP)
"""

from __future__ import annotations

import math
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests

from database import SessionLocal, MacroSeriesCache
from services.sec_edgar import (
    get_sec_company_facts,
    build_point_in_time_financials,
)

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "*/*",
})

def _safe_div(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None or b is None or b == 0:
        return None
    return a / b


def _cagr(end_val: Optional[float], start_val: Optional[float], years: int) -> Optional[float]:
    """Compound Annual Growth Rate returned as percentage (e.g. 12.5 for 12.5%)."""
    if end_val is None or start_val is None or years <= 0:
        return None
    if start_val <= 0 or end_val <= 0:
        return None
    try:
        return (pow(end_val / start_val, 1.0 / years) - 1.0) * 100.0
    except Exception:
        return None


def fetch_yahoo_live_price(ticker: str) -> Dict[str, Any]:
    """Fetch current delayed/live price via Yahoo Finance v8 chart endpoint (rate-limit safe)."""
    t = ticker.upper().strip()
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&range=5d"
        r = _HTTP_SESSION.get(url, timeout=8)
        if r.status_code == 200:
            res = r.json().get("chart", {}).get("result", [])
            if res:
                meta = res[0].get("meta", {})
                price = meta.get("regularMarketPrice")
                prev = meta.get("chartPreviousClose") or meta.get("previousClose")
                chg_pct = ((price - prev) / prev * 100.0) if (price and prev and prev != 0) else None
                return {
                    "price": float(price) if price is not None else None,
                    "prev_close": float(prev) if prev is not None else None,
                    "change_pct": round(chg_pct, 2) if chg_pct is not None else None,
                    "currency": meta.get("currency", "USD"),
                    "exchange": meta.get("exchangeName"),
                    "data_freshness": "DELAYED",
                }
    except Exception:
        pass
    return {"price": None, "currency": "USD", "data_freshness": "DELAYED"}


def compute_ratios_and_valuation_from_pit(
    pit_data: Dict[str, Any],
    market_price: Optional[float],
    discount_rate: float = 0.10,
    terminal_growth: float = 0.03,
    terminal_multiple: Optional[float] = None,
    shares_override: Optional[float] = None,
    fcf_basis: str = "fcf",
) -> Dict[str, Any]:
    """
    Pure quantitative valuation & ratio engine operating on a Point-in-Time SEC snapshot.
    Shared by both live Stock Analysis and historical Split-Aware Backtesting.
    """
    if not pit_data or not pit_data.get("is_sec_filer"):
        return {
            "is_sec_filer": False,
            "sec_status": "Non-SEC Filer",
        }

    annual = pit_data.get("annual", [])
    ttm = pit_data.get("ttm", {})

    # Annotate each annual row with ROE, ROIC/ROCE, Operating Margin, FCF Margin, D/E, Current Ratio, Interest Coverage
    enriched_annual: List[Dict[str, Any]] = []
    for row in annual:
        rev = row.get("revenue")
        ebit = row.get("operating_income")
        ni = row.get("net_income")
        fcf = row.get("free_cash_flow")
        eq = row.get("stockholders_equity")
        debt = row.get("total_debt")
        cash = row.get("cash_and_equivalents") or 0.0
        ta = row.get("total_assets")
        ca = row.get("current_assets")
        cl = row.get("current_liabilities")
        int_exp = row.get("interest_expense")
        eff_tax = row.get("effective_tax_rate")
        tax_rate = eff_tax if eff_tax is not None else 0.21

        roe = (_safe_div(ni, eq) * 100.0) if (ni is not None and eq and eq > 0) else None

        # ROIC = NOPAT / Invested Capital; fallback to ROCE = EBIT / (Total Assets - Current Liabilities)
        roic = None
        if ebit is not None and eq is not None:
            invested_capital = (debt or 0.0) + eq - cash
            if invested_capital > 0:
                nopat = ebit * (1.0 - tax_rate)
                roic = (nopat / invested_capital) * 100.0
        if roic is None and ebit is not None and ta is not None and cl is not None:
            cap_emp = ta - cl
            if cap_emp > 0:
                roic = (ebit / cap_emp) * 100.0

        op_margin = (_safe_div(ebit, rev) * 100.0) if (ebit is not None and rev and rev > 0) else None
        fcf_margin = (_safe_div(fcf, rev) * 100.0) if (fcf is not None and rev and rev > 0) else None
        de_ratio = _safe_div(debt, eq) if (debt is not None and eq and eq > 0) else None
        current_ratio = _safe_div(ca, cl) if (ca is not None and cl and cl > 0) else None
        int_cov = _safe_div(ebit, int_exp) if (ebit is not None and int_exp and int_exp > 0) else None

        enriched_annual.append({
            **row,
            "roe_pct": round(roe, 2) if roe is not None else None,
            "roic_pct": round(roic, 2) if roic is not None else None,
            "operating_margin_pct": round(op_margin, 2) if op_margin is not None else None,
            "fcf_margin_pct": round(fcf_margin, 2) if fcf_margin is not None else None,
            "debt_to_equity": round(de_ratio, 3) if de_ratio is not None else None,
            "current_ratio": round(current_ratio, 2) if current_ratio is not None else None,
            "interest_coverage": round(int_cov, 2) if int_cov is not None else None,
        })

    # TTM Ratios
    ttm_rev = ttm.get("revenue")
    ttm_ebit = ttm.get("operating_income")
    ttm_ni = ttm.get("net_income")
    ttm_fcf = ttm.get("free_cash_flow")
    ttm_oe = ttm.get("owner_earnings")
    ttm_eq = ttm.get("stockholders_equity")
    ttm_debt = ttm.get("total_debt")
    ttm_cash = ttm.get("cash_and_equivalents") or 0.0
    ttm_ta = ttm.get("total_assets")
    ttm_ca = ttm.get("current_assets")
    ttm_cl = ttm.get("current_liabilities")
    ttm_int = ttm.get("interest_expense")
    ttm_tax_o = ttm.get("income_tax_expense")
    ttm_ptx_o = ttm.get("pretax_income")
    ttm_tax_rate = (
        max(0.0, min(0.45, ttm_tax_o / ttm_ptx_o))
        if (ttm_tax_o is not None and ttm_ptx_o and ttm_ptx_o > 0)
        else 0.21
    )

    ttm_roe = (_safe_div(ttm_ni, ttm_eq) * 100.0) if (ttm_ni is not None and ttm_eq and ttm_eq > 0) else None
    ttm_roic = None
    if ttm_ebit is not None and ttm_eq is not None:
        ic = (ttm_debt or 0.0) + ttm_eq - ttm_cash
        if ic > 0:
            ttm_roic = ((ttm_ebit * (1.0 - ttm_tax_rate)) / ic) * 100.0
    if ttm_roic is None and ttm_ebit is not None and ttm_ta is not None and ttm_cl is not None:
        ce = ttm_ta - ttm_cl
        if ce > 0:
            ttm_roic = (ttm_ebit / ce) * 100.0

    ttm_op_margin = (_safe_div(ttm_ebit, ttm_rev) * 100.0) if (ttm_ebit is not None and ttm_rev and ttm_rev > 0) else None
    ttm_fcf_margin = (_safe_div(ttm_fcf, ttm_rev) * 100.0) if (ttm_fcf is not None and ttm_rev and ttm_rev > 0) else None
    ttm_de = _safe_div(ttm_debt, ttm_eq) if (ttm_debt is not None and ttm_eq and ttm_eq > 0) else None
    ttm_curr_ratio = _safe_div(ttm_ca, ttm_cl) if (ttm_ca is not None and ttm_cl and ttm_cl > 0) else None
    ttm_int_cov = _safe_div(ttm_ebit, ttm_int) if (ttm_ebit is not None and ttm_int and ttm_int > 0) else None

    # Multi-Year Averages (last 5 annual periods)
    last5 = enriched_annual[-5:]
    roe_5y_vals = [r["roe_pct"] for r in last5 if r.get("roe_pct") is not None]
    roic_5y_vals = [r["roic_pct"] for r in last5 if r.get("roic_pct") is not None]
    fcf_5y_vals = [r["free_cash_flow"] for r in last5 if r.get("free_cash_flow") is not None]

    roe_5y_avg = (sum(roe_5y_vals) / len(roe_5y_vals)) if roe_5y_vals else ttm_roe
    roic_5y_avg = (sum(roic_5y_vals) / len(roic_5y_vals)) if roic_5y_vals else ttm_roic
    consistent_positive_fcf = (
        len(fcf_5y_vals) >= 3
        and all(v > 0 for v in fcf_5y_vals)
        and (ttm_fcf is None or ttm_fcf > 0)
    )

    # CAGRs (5Y and 10Y)
    def _series_cagr(key: str, target_years: int) -> Optional[float]:
        valid = [(r["fiscal_year"], r[key]) for r in enriched_annual if r.get(key) is not None]
        if len(valid) < 2:
            return None
        end_yr, end_v = valid[-1]
        # Find row closest to `end_yr - target_years`
        best = None
        best_diff = 999
        for yr, v in valid[:-1]:
            span = end_yr - yr
            if span >= max(2, target_years - 2):
                diff = abs(span - target_years)
                if diff < best_diff:
                    best_diff = diff
                    best = (yr, v)
        if not best:
            if target_years == 5 and len(valid) >= 4:
                best = valid[0]
            else:
                return None
        span_yrs = end_yr - best[0]
        return _cagr(end_v, best[1], span_yrs)

    rev_cagr_5y = _series_cagr("revenue", 5)
    rev_cagr_10y = _series_cagr("revenue", 10)
    ni_cagr_5y = _series_cagr("net_income", 5)
    ni_cagr_10y = _series_cagr("net_income", 10)
    fcf_cagr_5y = _series_cagr("free_cash_flow", 5)
    fcf_cagr_10y = _series_cagr("free_cash_flow", 10)

    # ── 10-Year Discounted Cash Flow (DCF) Intrinsic Value ─────────────────────
    # Base cash flow: supports TTM FCF (default), 3Y Normalized FCF, or Owner Earnings
    base_fcf = None
    base_fcf_source = "TTM Free Cash Flow"
    pos_3y_fcf = [r["free_cash_flow"] for r in enriched_annual[-3:] if (r.get("free_cash_flow") or 0) > 0]
    if fcf_basis == "owner_earnings" and ttm_oe is not None and ttm_oe > 0:
        base_fcf = ttm_oe
        base_fcf_source = "TTM Owner Earnings"
    elif fcf_basis == "normalized_3y" and pos_3y_fcf:
        base_fcf = sum(pos_3y_fcf) / len(pos_3y_fcf)
        base_fcf_source = "3Y Average Free Cash Flow"
    elif ttm_fcf is not None and ttm_fcf > 0:
        # Smooth against 3Y avg to prevent single-year working-capital spikes from distorting IV
        if pos_3y_fcf:
            avg_3y = sum(pos_3y_fcf) / len(pos_3y_fcf)
            base_fcf = min(ttm_fcf, avg_3y * 1.25) if ttm_fcf > avg_3y * 1.25 else ttm_fcf
        else:
            base_fcf = ttm_fcf
    elif pos_3y_fcf:
        base_fcf = sum(pos_3y_fcf) / len(pos_3y_fcf)
        base_fcf_source = "3Y Average Free Cash Flow"
    elif ttm_oe is not None and ttm_oe > 0:
        base_fcf = ttm_oe
        base_fcf_source = "TTM Owner Earnings"

    # Conservative growth rate estimate for 10Y DCF
    growth_candidates = [g for g in [fcf_cagr_5y, rev_cagr_5y, ni_cagr_5y] if g is not None]
    if growth_candidates:
        # Conservative blend: median/mean clamped between 3% and 15%
        avg_hist_g = sum(growth_candidates) / len(growth_candidates)
        dcf_growth_stage1 = max(0.03, min(0.15, (avg_hist_g / 100.0) * 0.85))
    else:
        dcf_growth_stage1 = 0.06  # conservative default 6%

    # Ensure discount_rate > terminal_growth
    eff_discount = max(0.05, min(0.25, discount_rate))
    eff_term_g = max(0.0, min(eff_discount - 0.015, terminal_growth))

    ticker_upper = str(pit_data.get("ticker") or "").upper()
    shares = shares_override if (shares_override and shares_override > 0) else ttm.get("diluted_shares")
    share_class_note = None
    if not shares_override and ticker_upper in ("BRK-B", "BRK.B") and shares and shares < 10_000_000:
        # Berkshire SEC filings report Class A equivalent shares; 1 Class A = 1,500 Class B shares
        shares = shares * 1500.0
        share_class_note = "Scaled SEC Class A equivalent shares ×1,500 for BRK.B"
    enterprise_dcf = None
    equity_dcf = None
    intrinsic_value_per_share = None
    dcf_projections: List[Dict[str, Any]] = []
    pv_stage_1_10 = 0.0
    pv_terminal = 0.0

    if base_fcf and base_fcf > 0 and shares and shares > 0:
        cf_yr = base_fcf
        for yr_idx in range(1, 11):
            # Years 1-5: Stage 1 conservative growth; Years 6-10: linear fade toward terminal_growth
            if yr_idx <= 5:
                g_yr = dcf_growth_stage1
            else:
                fade_frac = (yr_idx - 5) / 5.0
                g_yr = dcf_growth_stage1 * (1.0 - fade_frac) + eff_term_g * fade_frac
            cf_yr = cf_yr * (1.0 + g_yr)
            pv_yr = cf_yr / pow(1.0 + eff_discount, yr_idx)
            pv_stage_1_10 += pv_yr
            dcf_projections.append({
                "year": yr_idx,
                "growth_pct": round(g_yr * 100.0, 2),
                "projected_fcf": round(cf_yr, 0),
                "present_value": round(pv_yr, 0),
            })

        if terminal_multiple is not None and terminal_multiple > 0:
            tv = cf_yr * terminal_multiple
        else:
            tv = (cf_yr * (1.0 + eff_term_g)) / (eff_discount - eff_term_g)
        pv_terminal = tv / pow(1.0 + eff_discount, 10)
        enterprise_dcf = pv_stage_1_10 + pv_terminal
        net_cash = (ttm_cash or 0.0) - (ttm_debt or 0.0)
        equity_dcf = enterprise_dcf + net_cash
        intrinsic_value_per_share = equity_dcf / shares

    margin_of_safety_pct = None
    upside_pct = None
    if intrinsic_value_per_share and intrinsic_value_per_share > 0 and market_price and market_price > 0:
        margin_of_safety_pct = ((intrinsic_value_per_share - market_price) / intrinsic_value_per_share) * 100.0
        upside_pct = ((intrinsic_value_per_share - market_price) / market_price) * 100.0

    # ── Buffett Quality Screen Criteria ────────────────────────────────────────
    c_roe = roe_5y_avg is not None and roe_5y_avg > 15.0
    c_roic = roic_5y_avg is not None and roic_5y_avg > 15.0
    c_de = ttm_de is not None and ttm_de <= 0.50
    c_fcf = consistent_positive_fcf
    c_mos = margin_of_safety_pct is not None and margin_of_safety_pct >= 30.0

    quality_business_pass = all([c_roe, c_roic, c_de, c_fcf])
    buffett_quality_pass = all([c_roe, c_roic, c_de, c_fcf, c_mos])
    quality_score = sum([1 if x else 0 for x in [c_roe, c_roic, c_de, c_fcf, c_mos]])

    criteria = {
        "roe_5y_gt_15": {
            "label": "5Y Avg ROE > 15%",
            "actual": round(roe_5y_avg, 2) if roe_5y_avg is not None else None,
            "threshold": 15.0,
            "pass": c_roe,
        },
        "roic_5y_gt_15": {
            "label": "5Y Avg ROIC > 15%",
            "actual": round(roic_5y_avg, 2) if roic_5y_avg is not None else None,
            "threshold": 15.0,
            "pass": c_roic,
        },
        "de_lte_0_5": {
            "label": "Debt-to-Equity ≤ 0.5",
            "actual": round(ttm_de, 3) if ttm_de is not None else None,
            "threshold": 0.5,
            "pass": c_de,
        },
        "consistent_positive_fcf": {
            "label": "Consistent Positive FCF",
            "actual": f"{sum(1 for v in fcf_5y_vals if v > 0)}/{len(fcf_5y_vals)} yrs" if fcf_5y_vals else "N/A",
            "threshold": "All positive",
            "pass": c_fcf,
        },
        "margin_of_safety_gte_30": {
            "label": "Margin of Safety ≥ 30%",
            "actual": round(margin_of_safety_pct, 2) if margin_of_safety_pct is not None else None,
            "threshold": 30.0,
            "pass": c_mos,
        },
    }

    return {
        "is_sec_filer": True,
        "sec_status": "SEC EDGAR",
        "ticker": pit_data.get("ticker"),
        "cik": pit_data.get("cik"),
        "entity_name": pit_data.get("entity_name"),
        "latest_filed_date": pit_data.get("latest_filed_date"),
        "market_price": round(market_price, 2) if market_price is not None else None,
        "diluted_shares": shares,
        "share_class_note": share_class_note,
        "market_cap_sec": round(market_price * shares, 0) if (market_price and shares) else None,
        "ratios": {
            "roe_ttm_pct": round(ttm_roe, 2) if ttm_roe is not None else None,
            "roe_5y_avg_pct": round(roe_5y_avg, 2) if roe_5y_avg is not None else None,
            "roic_ttm_pct": round(ttm_roic, 2) if ttm_roic is not None else None,
            "roic_5y_avg_pct": round(roic_5y_avg, 2) if roic_5y_avg is not None else None,
            "operating_margin_pct": round(ttm_op_margin, 2) if ttm_op_margin is not None else None,
            "fcf_margin_pct": round(ttm_fcf_margin, 2) if ttm_fcf_margin is not None else None,
            "debt_to_equity": round(ttm_de, 3) if ttm_de is not None else None,
            "interest_coverage": round(ttm_int_cov, 2) if ttm_int_cov is not None else None,
            "current_ratio": round(ttm_curr_ratio, 2) if ttm_curr_ratio is not None else None,
            "revenue_cagr_5y_pct": round(rev_cagr_5y, 2) if rev_cagr_5y is not None else None,
            "revenue_cagr_10y_pct": round(rev_cagr_10y, 2) if rev_cagr_10y is not None else None,
            "net_income_cagr_5y_pct": round(ni_cagr_5y, 2) if ni_cagr_5y is not None else None,
            "net_income_cagr_10y_pct": round(ni_cagr_10y, 2) if ni_cagr_10y is not None else None,
            "fcf_cagr_5y_pct": round(fcf_cagr_5y, 2) if fcf_cagr_5y is not None else None,
            "fcf_cagr_10y_pct": round(fcf_cagr_10y, 2) if fcf_cagr_10y is not None else None,
        },
        "buffett_valuation": {
            "owner_earnings_ttm": round(ttm_oe, 0) if ttm_oe is not None else None,
            "free_cash_flow_ttm": round(ttm_fcf, 0) if ttm_fcf is not None else None,
            "base_fcf_used": round(base_fcf, 0) if base_fcf is not None else None,
            "base_fcf_source": base_fcf_source,
            "dcf_growth_stage1_pct": round(dcf_growth_stage1 * 100.0, 2),
            "discount_rate_pct": round(eff_discount * 100.0, 2),
            "terminal_growth_pct": round(eff_term_g * 100.0, 2),
            "terminal_multiple": terminal_multiple,
            "pv_stage_1_10": round(pv_stage_1_10, 0) if enterprise_dcf else None,
            "pv_terminal": round(pv_terminal, 0) if enterprise_dcf else None,
            "enterprise_dcf": round(enterprise_dcf, 0) if enterprise_dcf else None,
            "net_cash": round((ttm_cash or 0.0) - (ttm_debt or 0.0), 0),
            "equity_intrinsic_value": round(equity_dcf, 0) if equity_dcf else None,
            "intrinsic_value_per_share": round(intrinsic_value_per_share, 2) if intrinsic_value_per_share else None,
            "margin_of_safety_pct": round(margin_of_safety_pct, 2) if margin_of_safety_pct is not None else None,
            "upside_pct": round(upside_pct, 2) if upside_pct is not None else None,
            "dcf_projections": dcf_projections,
        },
        "quality_screen": {
            "buffett_quality_pass": buffett_quality_pass,
            "quality_business_pass": quality_business_pass,
            "quality_score": quality_score,
            "max_score": 5,
            "criteria": criteria,
        },
        "ttm": ttm,
        "annual_financials": enriched_annual[-10:],
    }


def get_sec_stock_analysis(
    ticker: str,
    discount_rate: float = 0.10,
    terminal_growth: float = 0.03,
    terminal_multiple: Optional[float] = None,
    fcf_basis: str = "fcf",
) -> Dict[str, Any]:
    """
    Full live SEC EDGAR + Yahoo Finance analysis for a single stock ticker.
    """
    t = ticker.upper().strip()
    quote_info = fetch_yahoo_live_price(t)
    facts = get_sec_company_facts(t)

    if not facts.get("is_sec_filer"):
        return {
            "ticker": t,
            "is_sec_filer": False,
            "sec_status": "Non-SEC Filer",
            "message": f"{t} is not a domestic SEC 10-K/10-Q filer (non-US or unmatched ticker).",
            "market_price": quote_info.get("price"),
            "currency": quote_info.get("currency"),
            "data_freshness": "DELAYED",
            "last_updated": datetime.utcnow().isoformat(),
        }

    pit = build_point_in_time_financials(facts)
    result = compute_ratios_and_valuation_from_pit(
        pit,
        market_price=quote_info.get("price"),
        discount_rate=discount_rate,
        terminal_growth=terminal_growth,
        terminal_multiple=terminal_multiple,
        fcf_basis=fcf_basis,
    )
    result["price_change_pct"] = quote_info.get("change_pct")
    result["currency"] = quote_info.get("currency", "USD")
    result["data_freshness"] = "SEC EOD + YF DELAYED"
    result["last_updated"] = datetime.utcnow().isoformat()
    return result


# ─── Macro Buffett Indicator (^W5000 / Official FRED or World Bank US GDP) ──────

FRED_US_GDP_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=GDP&cosd=2024-01-01"
WB_US_GDP_URL = "https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.MKTP.CD?format=json&per_page=5"


def _fetch_official_us_gdp() -> tuple[Optional[float], Optional[str], Optional[str]]:
    """
    Retrieve US Nominal GDP ($ Billions) from official government/multilateral sources
    with MacroSeriesCache (7-day fresh TTL + stale fallback on upstream timeout).
    """
    stale_val: Optional[float] = None
    stale_date: Optional[str] = None
    stale_source: Optional[str] = None
    db = SessionLocal()
    try:
        row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == "US_GDP").first()
        if row and isinstance(row.data_json, dict) and row.data_json.get("value_billions"):
            stale_val = float(row.data_json["value_billions"])
            stale_date = row.data_json.get("date")
            stale_source = row.data_json.get("source") or "FRED (Federal Reserve Bank of St. Louis, Series GDP / BEA)"
            if row.fetched_at and (datetime.utcnow() - row.fetched_at) < timedelta(days=7):
                return stale_val, stale_date, stale_source
    except Exception:
        pass
    finally:
        db.close()

    live_val: Optional[float] = None
    live_date: Optional[str] = None
    live_source: Optional[str] = None

    try:
        r = _HTTP_SESSION.get(FRED_US_GDP_URL, timeout=8)
        if r.status_code == 200 and r.text:
            lines = [ln.strip() for ln in r.text.strip().splitlines() if ln.strip() and not ln.strip().endswith(".")]
            if len(lines) >= 2 and "," in lines[-1]:
                dt_str, val_str = lines[-1].split(",", 1)
                v = float(val_str)
                if v > 1000.0:
                    live_val = round(v, 3)
                    live_date = dt_str.strip()
                    live_source = "FRED (Federal Reserve Bank of St. Louis, Series GDP / BEA)"
    except Exception:
        pass

    if live_val is None:
        try:
            r = _HTTP_SESSION.get(WB_US_GDP_URL, timeout=8)
            if r.status_code == 200:
                payload = r.json()
                entries = payload[1] if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list) else []
                for item in entries:
                    if item.get("value") is not None:
                        live_val = round(float(item["value"]) / 1e9, 3)
                        live_date = str(item.get("date") or "")
                        live_source = "World Bank Official (NY.GDP.MKTP.CD)"
                        break
        except Exception:
            pass

    if live_val is not None:
        db = SessionLocal()
        try:
            payload = {"value_billions": live_val, "date": live_date, "source": live_source}
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == "US_GDP").first()
            if row:
                row.data_json = payload
                row.fetched_at = datetime.utcnow()
            else:
                db.add(MacroSeriesCache(series_id="US_GDP", data_json=payload, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
        return live_val, live_date, live_source

    if stale_val is not None:
        return stale_val, stale_date, f"{stale_source} (cached {stale_date})"
    return None, None, None


def get_macro_buffett_indicator(gdp_trillion_input: Optional[float] = None) -> Dict[str, Any]:
    """
    Compute the US Macro Buffett Indicator using Yahoo Finance (^W5000) and
    official FRED / World Bank US Nominal GDP, or an explicit user override (ASSUMPTION).
    """
    w5000_val: Optional[float] = None
    w5000_date: Optional[str] = None
    try:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/%5EW5000?interval=1d&range=5d"
        r = _HTTP_SESSION.get(url, timeout=8)
        if r.status_code == 200:
            res = r.json().get("chart", {}).get("result", [])
            if res:
                meta = res[0].get("meta", {})
                w5000_val = meta.get("regularMarketPrice")
                ts_list = res[0].get("timestamp") or []
                if ts_list:
                    w5000_date = datetime.utcfromtimestamp(int(ts_list[-1])).strftime("%Y-%m-%d")
    except Exception:
        pass

    gdp_val: Optional[float] = None
    gdp_date: Optional[str] = None
    gdp_source = "Not Available"
    type_tag = "CALCULATED"

    if gdp_trillion_input is not None and gdp_trillion_input > 0:
        gdp_val = float(gdp_trillion_input) * 1000.0
        gdp_date = "User Input"
        gdp_source = "User Input (ASSUMPTION)"
        type_tag = "ASSUMPTION"
    else:
        gdp_val, gdp_date, off_src = _fetch_official_us_gdp()
        if gdp_val is not None and off_src:
            gdp_source = off_src
            type_tag = "CALCULATED"
        else:
            gdp_source = "Official US GDP unavailable"
            type_tag = "ASSUMPTION"

    ratio_pct = None
    regime = "NOT AVAILABLE"
    if w5000_val and gdp_val and gdp_val > 0:
        ratio_pct = round((w5000_val / gdp_val) * 100.0, 1)
        if ratio_pct >= 145.0:
            regime = "SIGNIFICANTLY OVERVALUED"
        elif ratio_pct >= 115.0:
            regime = "MODESTLY OVERVALUED"
        elif ratio_pct >= 85.0:
            regime = "FAIRLY VALUED"
        else:
            regime = "UNDERVALUED"

    return {
        "ratio_pct": ratio_pct,
        "regime": regime,
        "wilshire_5000_billions": round(w5000_val, 2) if w5000_val else None,
        "wilshire_5000_trillions": round(w5000_val / 1000.0, 2) if w5000_val else None,
        "us_gdp_billions": round(gdp_val, 2) if gdp_val else None,
        "us_gdp_trillions": round(gdp_val / 1000.0, 2) if gdp_val else None,
        "gdp_date": gdp_date,
        "gdp_source": gdp_source,
        "market_cap_source": f"Yahoo Finance (^W5000{f', {w5000_date}' if w5000_date else ''})",
        "historical_mean_pct": None,
        "type_tag": type_tag,
        "requires_user_input": gdp_val is None,
        "data_freshness": (
            "DELAYED (^W5000) + USER ASSUMPTION"
            if type_tag == "ASSUMPTION"
            else "DELAYED (^W5000) + OFFICIAL GDP"
        ),
        "last_updated": datetime.utcnow().isoformat(),
    }
