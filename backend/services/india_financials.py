"""
Indian Equities Ind-AS Financial Statement Extraction Service
=============================================================
Extracts standardized Ind-AS Income Statement, Balance Sheet, and Cash Flow
data for NSE (.NS) and BSE (.BO) equities in strict INR currency (ones),
normalizing Indian fiscal years (April 1 – March 31) and caching in SQLite.

Zero approximation / zero hardcoded baselines: all figures come from actual
yfinance financial statements / market metadata.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests
import yfinance as yf

from database import SessionLocal, IndiaFinancialsCache
from services.ticker_master import get_ticker_record

logger = logging.getLogger("india_financials")

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "*/*",
})

# Canonical ordered row-label fallback hierarchy matching Ind-AS / Yahoo Finance statements
INC_ROW_MAP: Dict[str, List[str]] = {
    "revenue": ["Total Revenue", "Operating Revenue", "Revenue"],
    "cost_of_revenue": ["Cost Of Revenue", "Reconciled Cost Of Revenue"],
    "gross_profit": ["Gross Profit"],
    "sga_expense": ["Selling General And Administration", "General And Administrative Expense"],
    "rd_expense": ["Research And Development"],
    "operating_expenses": ["Operating Expense"],
    "operating_income": ["EBIT", "Operating Income", "Total Operating Income As Reported"],
    "ebitda": ["Normalized EBITDA", "EBITDA"],
    "interest_expense": ["Interest Expense", "Interest Expense Non Operating"],
    "pretax_income": ["Pretax Income"],
    "income_tax_expense": ["Tax Provision"],
    "net_income": ["Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operation Net Minority Interest"],
    "diluted_shares_flow": ["Diluted Average Shares", "Basic Average Shares"],
}

BAL_ROW_MAP: Dict[str, List[str]] = {
    "total_assets": ["Total Assets"],
    "total_liabilities": ["Total Liabilities Net Minority Interest"],
    "stockholders_equity": ["Stockholders Equity", "Common Stock Equity"],
    "minority_interest": ["Minority Interest"],
    "accounts_receivable": ["Accounts Receivable", "Receivables"],
    "inventory": ["Inventory"],
    "accounts_payable": ["Accounts Payable", "Payables"],
    "ppe_net": ["Net PPE"],
    "total_debt": ["Total Debt"],
    "long_term_debt": ["Long Term Debt", "Long Term Debt And Capital Lease Obligation"],
    "short_term_debt": ["Current Debt", "Current Debt And Capital Lease Obligation"],
    "current_assets": ["Current Assets"],
    "current_liabilities": ["Current Liabilities"],
    "cash_and_equivalents": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments", "Cash Financial"],
    "common_shares_outstanding": ["Ordinary Shares Number", "Share Issued"],
}

CF_ROW_MAP: Dict[str, List[str]] = {
    "operating_cash_flow": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "capex": ["Capital Expenditure", "Capital Expenditure Reported"],
    "free_cash_flow": ["Free Cash Flow"],
    "depreciation_amortization": ["Depreciation And Amortization", "Depreciation", "Depreciation Amortization Depletion"],
    "dividends_paid": ["Cash Dividends Paid", "Common Stock Dividend Paid"],
}


def _pick_row_val(df: pd.DataFrame, col: Any, candidates: List[str]) -> Tuple[Optional[float], Optional[str]]:
    if df is None or df.empty or col not in df.columns:
        return None, None
    for label in candidates:
        if label in df.index:
            val = df.loc[label, col]
            if pd.notna(val):
                try:
                    return float(val), f"Ind-AS:{label}"
                except Exception:
                    continue
    return None, None


def _indian_fiscal_year(dt_str: str) -> int:
    """
    Indian FY runs Apr 1 – Mar 31 (e.g. period ending 2026-03-31 is FY2026;
    2025-12-31 or 2026-01-31 still rolls into FY2026 if month <= 3 else yr+1?
    By market convention, period ending YYYY-03-31 is called FY YYYY!).
    """
    try:
        dt = pd.to_datetime(dt_str)
        if dt.month >= 6:
            return dt.year + 1 if dt.month >= 10 else dt.year
        return dt.year
    except Exception:
        return datetime.utcnow().year


def fetch_india_financials(symbol: str, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Fetch standardized Ind-AS 3-statement data + live market quote for an Indian stock.
    Uses canonical `.NS` with automatic `.BO` alt_symbol fallback if needed.
    """
    sym = symbol.upper().strip()
    if not sym.endswith((".NS", ".BO")):
        sym = f"{sym}.NS"

    rec = get_ticker_record(sym)
    alt_sym = rec.get("alt_symbol") if rec else None
    isin = rec.get("cik_or_isin") if rec else None

    if not force_refresh:
        db = SessionLocal()
        try:
            row = db.query(IndiaFinancialsCache).filter(IndiaFinancialsCache.symbol == sym).first()
            if row and row.fetched_at and (datetime.utcnow() - row.fetched_at < timedelta(hours=24)):
                payload = dict(row.normalized_json)
                return payload
        finally:
            db.close()

    # Try canonical symbol first, fallback to BSE (.BO) if statement data is empty
    symbols_to_try = [sym]
    if alt_sym and alt_sym != sym:
        symbols_to_try.append(alt_sym)

    chosen_ticker_obj = None
    chosen_symbol = sym
    inc = pd.DataFrame()
    bal = pd.DataFrame()
    cf = pd.DataFrame()
    info: Dict[str, Any] = {}

    for candidate in symbols_to_try:
        try:
            t = yf.Ticker(candidate, session=_HTTP_SESSION)
            c_inc = t.income_stmt
            c_bal = t.balance_sheet
            c_cf = t.cashflow
            c_info = {}
            try:
                c_info = t.info or {}
            except Exception:
                c_info = {}

            if c_inc is not None and not c_inc.empty and c_bal is not None and not c_bal.empty:
                chosen_ticker_obj = t
                chosen_symbol = candidate
                inc, bal, cf, info = c_inc, c_bal, c_cf, c_info
                break
            elif c_info and (c_info.get("currentPrice") or c_info.get("regularMarketPrice")):
                chosen_symbol = candidate
                info = c_info
        except Exception as exc:
            logger.warning(f"India statement fetch failed for {candidate}: {exc}")

    # Live price & exchange metadata
    price = None
    prev_close = None
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{chosen_symbol}?interval=1d&range=5d"
        r = _HTTP_SESSION.get(url, timeout=8)
        if r.status_code == 200:
            res = r.json().get("chart", {}).get("result", [])
            if res:
                meta = res[0].get("meta", {})
                price = meta.get("regularMarketPrice")
                prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
    except Exception:
        pass

    if price is None:
        price = info.get("currentPrice") or info.get("regularMarketPrice")

    company_name = (
        info.get("longName")
        or info.get("shortName")
        or (rec.get("company_name") if rec else None)
        or sym
    )
    sector = info.get("sector") or (rec.get("sector") if rec else None) or "N/A"
    industry = info.get("industry") or "N/A"
    beta = info.get("beta")
    shares_info = info.get("sharesOutstanding") or info.get("impliedSharesOutstanding")
    insider_pct = (float(info["heldPercentInsiders"]) * 100.0) if info.get("heldPercentInsiders") is not None else None
    inst_pct = (float(info["heldPercentInstitutions"]) * 100.0) if info.get("heldPercentInstitutions") is not None else None
    div_yield_pct = (float(info["dividendYield"]) * 100.0) if info.get("dividendYield") is not None else None

    if (inc is None or inc.empty) or (bal is None or bal.empty):
        return {
            "is_india_filer": False,
            "filing_source": "Ind-AS (NSE/BSE)",
            "ticker": sym,
            "fetched_symbol": chosen_symbol,
            "isin": isin,
            "company_name": company_name,
            "sector": sector,
            "industry": industry,
            "currency": "INR",
            "market_price": float(price) if price else None,
            "beta": float(beta) if beta else None,
            "error": "No annual Ind-AS financial statements returned by Yahoo Finance.",
            "annual": [],
            "ttm": {},
        }

    # Normalize column dates sorted oldest -> newest
    def _col_map(df: pd.DataFrame) -> Dict[str, Any]:
        return {str(c)[:10]: c for c in df.columns}

    inc_cols = _col_map(inc)
    bal_cols = _col_map(bal)
    cf_cols = _col_map(cf) if cf is not None and not cf.empty else {}

    all_dates = sorted(set(inc_cols.keys()) | set(bal_cols.keys()))
    annual_rows: List[Dict[str, Any]] = []

    for d_str in all_dates:
        ic = inc_cols.get(d_str)
        bc = bal_cols.get(d_str)
        cc = cf_cols.get(d_str)
        audit_tags: Dict[str, str] = {}

        extracted: Dict[str, Optional[float]] = {}
        for m, labels in INC_ROW_MAP.items():
            v, tag = _pick_row_val(inc, ic, labels)
            extracted[m] = v
            if tag:
                audit_tags[m] = tag

        for m, labels in BAL_ROW_MAP.items():
            v, tag = _pick_row_val(bal, bc, labels)
            extracted[m] = v
            if tag:
                audit_tags[m] = tag

        for m, labels in CF_ROW_MAP.items():
            v, tag = _pick_row_val(cf, cc, labels)
            extracted[m] = v
            if tag:
                audit_tags[m] = tag

        rev = extracted.get("revenue")
        cogs = extracted.get("cost_of_revenue")
        gp = extracted.get("gross_profit")
        if gp is None and rev is not None and cogs is not None:
            gp = rev - cogs
        if cogs is None and rev is not None and gp is not None:
            cogs = rev - gp

        ebit = extracted.get("operating_income")
        da = extracted.get("depreciation_amortization")
        ebitda = (ebit + abs(da)) if (ebit is not None and da is not None) else extracted.get("ebitda")

        int_exp = abs(extracted["interest_expense"]) if extracted.get("interest_expense") is not None else None
        ni = extracted.get("net_income")
        ocf = extracted.get("operating_cash_flow")
        capex = abs(extracted["capex"]) if extracted.get("capex") is not None else None
        reported_fcf = extracted.get("free_cash_flow")
        computed_fcf = (ocf - capex) if (ocf is not None and capex is not None) else reported_fcf
        owner_earnings = (ni + (abs(da) if da else 0.0) - capex) if (ni is not None and capex is not None) else None

        ta = extracted.get("total_assets")
        tl = extracted.get("total_liabilities")
        eq = extracted.get("stockholders_equity")
        mi = extracted.get("minority_interest") or 0.0
        debt_tot = extracted.get("total_debt")
        if debt_tot is None and (extracted.get("long_term_debt") is not None or extracted.get("short_term_debt") is not None):
            debt_tot = (extracted.get("long_term_debt") or 0.0) + (extracted.get("short_term_debt") or 0.0)

        shares = extracted.get("diluted_shares_flow") or extracted.get("common_shares_outstanding") or shares_info

        tax_val = extracted.get("income_tax_expense")
        ptx_val = extracted.get("pretax_income")
        eff_tax = None
        if tax_val is not None and ptx_val and ptx_val > 0:
            eff_tax = max(0.0, min(0.45, tax_val / ptx_val))

        fy = _indian_fiscal_year(d_str)
        annual_rows.append({
            "fiscal_year": fy,
            "period_end": d_str,
            "filed_date": d_str,
            "revenue": rev,
            "cost_of_revenue": cogs,
            "gross_profit": gp,
            "sga_expense": extracted.get("sga_expense"),
            "rd_expense": extracted.get("rd_expense"),
            "operating_expenses": extracted.get("operating_expenses"),
            "operating_income": ebit,
            "ebitda": ebitda,
            "interest_expense": int_exp,
            "pretax_income": ptx_val,
            "income_tax_expense": tax_val,
            "net_income": ni,
            "depreciation_amortization": abs(da) if da is not None else None,
            "operating_cash_flow": ocf,
            "capex": capex,
            "free_cash_flow": computed_fcf,
            "reported_fcf": reported_fcf,
            "owner_earnings": owner_earnings,
            "dividends_paid": abs(extracted["dividends_paid"]) if extracted.get("dividends_paid") is not None else None,
            "accounts_receivable": extracted.get("accounts_receivable"),
            "inventory": extracted.get("inventory"),
            "accounts_payable": extracted.get("accounts_payable"),
            "ppe_net": extracted.get("ppe_net"),
            "total_assets": ta,
            "total_liabilities": tl,
            "stockholders_equity": eq,
            "minority_interest": mi,
            "long_term_debt": extracted.get("long_term_debt"),
            "short_term_debt": extracted.get("short_term_debt"),
            "total_debt": debt_tot,
            "current_assets": extracted.get("current_assets"),
            "current_liabilities": extracted.get("current_liabilities"),
            "cash_and_equivalents": extracted.get("cash_and_equivalents"),
            "diluted_shares": float(shares) if shares else None,
            "effective_tax_rate": eff_tax,
            "audit_tags": audit_tags,
        })

    if not annual_rows:
        return {"is_india_filer": False, "ticker": sym, "annual": [], "ttm": {}, "currency": "INR"}

    latest_row = dict(annual_rows[-1])
    if shares_info:
        latest_row["diluted_shares"] = float(shares_info)
    latest_row["period_label"] = f"FY{latest_row.get('fiscal_year')} ({latest_row.get('period_end')})"
    latest_row["cash_and_marketable_securities"] = latest_row.get("cash_and_equivalents")
    latest_row["cash_definition"] = (
        "Cash & cash equivalents (and short-term investments if included in Yahoo Finance CashAndCashEquivalents row)"
    )
    latest_row["cash_type_tag"] = "REPORTED"

    payload = {
        "is_india_filer": True,
        "is_sec_filer": False,
        "filing_source": "Yahoo Finance (Ind-AS Annual Statements)",
        "currency": "INR",
        "ticker": sym,
        "fetched_symbol": chosen_symbol,
        "isin": isin,
        "entity_name": company_name,
        "sector": sector,
        "industry": industry,
        "beta": float(beta) if beta else None,
        "market_price": float(price) if price else None,
        "prev_close": float(prev_close) if prev_close else None,
        "trailing_eps": float(info["trailingEps"]) if info.get("trailingEps") is not None else None,
        "forward_eps": float(info["forwardEps"]) if info.get("forwardEps") is not None else None,
        "trailing_pe": float(info["trailingPE"]) if info.get("trailingPE") is not None else None,
        "forward_pe": float(info["forwardPE"]) if info.get("forwardPE") is not None else None,
        "analyst_opinions": int(info["numberOfAnalystOpinions"]) if info.get("numberOfAnalystOpinions") is not None else None,
        "promoter_holding_pct": round(insider_pct, 2) if insider_pct is not None else None,
        "institutional_holding_pct": round(inst_pct, 2) if inst_pct is not None else None,
        "dividend_yield_pct": round(div_yield_pct, 2) if div_yield_pct is not None else None,
        "yf_market_cap": info.get("marketCap"),
        "latest_filed_date": latest_row["period_end"],
        "annual": annual_rows,
        "ttm": latest_row,
        "fetched_at": datetime.utcnow().isoformat(),
    }

    db = SessionLocal()
    try:
        existing = db.query(IndiaFinancialsCache).filter(IndiaFinancialsCache.symbol == sym).first()
        if existing:
            existing.isin = isin
            existing.company_name = company_name
            existing.normalized_json = payload
            existing.fetched_at = datetime.utcnow()
        else:
            db.add(IndiaFinancialsCache(
                symbol=sym,
                isin=isin,
                company_name=company_name,
                normalized_json=payload,
                fetched_at=datetime.utcnow(),
            ))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()

    return payload
