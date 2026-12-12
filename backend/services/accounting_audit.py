"""
Automated Accounting Sanity Checks (Audit Gate)
===============================================
Validates extracted historical statements (US SEC EDGAR & India Ind-AS) before
running valuation models:
  1. Balance Sheet Check:
       Total Assets == Total Liabilities + Stockholders Equity + Minority Interest
       (flagged if variance > 0.5%)
  2. Cash Flow Reconciliation:
       Operating Cash Flow - CapEx == Free Cash Flow
       (flagged if variance > 0.5% when reported_fcf exists)
  3. Unit & Split Alignment:
       Verifies diluted_shares * price matches expected market scale and currency,
       preventing mixed-unit (ones vs millions/crores) or unadjusted share class bugs.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def run_accounting_sanity_checks(
    annual_rows: List[Dict[str, Any]],
    ttm: Dict[str, Any],
    filing_source: str,
    latest_filing_date: Optional[str],
    market_price: Optional[float] = None,
    yf_market_cap: Optional[float] = None,
    yf_shares: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Execute programmatic accounting assertions on every historical year.
    Returns structured Data Verification Badge + itemized audit checks.
    """
    yearly_checks: List[Dict[str, Any]] = []
    bs_passes = 0
    bs_total = 0
    cf_passes = 0
    cf_total = 0

    for row in annual_rows:
        yr = row.get("fiscal_year")
        ta = row.get("total_assets")
        tl = row.get("total_liabilities")
        eq = row.get("stockholders_equity")
        mi = row.get("minority_interest") or 0.0

        bs_status = "SKIPPED"
        bs_var_pct: Optional[float] = None
        if ta and ta > 0 and tl is not None and eq is not None:
            bs_total += 1
            rhs = tl + eq + mi
            # Some SEC filings already include noncontrolling interest in StockholdersEquity
            rhs_no_mi = tl + eq
            diff_pct = min(abs(ta - rhs), abs(ta - rhs_no_mi)) / abs(ta) * 100.0
            bs_var_pct = round(diff_pct, 3)
            if diff_pct <= 0.5:
                bs_status = "PASS"
                bs_passes += 1
            else:
                bs_status = "WARN"

        ocf = row.get("operating_cash_flow")
        capex = row.get("capex")
        fcf = row.get("free_cash_flow")
        reported_fcf = row.get("reported_fcf")
        cf_status = "SKIPPED"
        cf_var_pct: Optional[float] = None

        if ocf is not None and capex is not None:
            cf_total += 1
            computed_fcf = ocf - abs(capex)
            target_fcf = reported_fcf if reported_fcf is not None else fcf
            if target_fcf is not None:
                denom = max(abs(ocf), abs(target_fcf), 1.0)
                diff_cf_pct = abs(computed_fcf - target_fcf) / denom * 100.0
                cf_var_pct = round(diff_cf_pct, 3)
                if diff_cf_pct <= 0.5:
                    cf_status = "PASS"
                    cf_passes += 1
                else:
                    cf_status = "WARN"

        yearly_checks.append({
            "fiscal_year": yr,
            "balance_sheet_status": bs_status,
            "balance_sheet_variance_pct": bs_var_pct,
            "cash_flow_status": cf_status,
            "cash_flow_variance_pct": cf_var_pct,
        })

    # Unit & Split Alignment Check
    shares = ttm.get("diluted_shares")
    split_status = "PASS"
    split_note = "Shares and market price share consistent unit & split basis"
    recommended_shares = shares

    if market_price and market_price > 0 and shares and shares > 0:
        implied_mcap = market_price * shares
        if yf_market_cap and yf_market_cap > 0:
            ratio = implied_mcap / yf_market_cap
            if ratio < 0.70 or ratio > 1.35:
                # Significant mismatch (e.g. BRK-B 1500x Class A or unadjusted recent split or ADR ratio)
                split_status = "ADJUSTED" if yf_shares else "WARN"
                split_note = (
                    f"Reported shares implied MCap ratio {ratio:.2f}x vs market; "
                    + (f"aligned to split-adjusted shares ({yf_shares:,.0f})" if yf_shares else "verify share class")
                )
                if yf_shares and yf_shares > 0:
                    recommended_shares = float(yf_shares)
    elif not shares or shares <= 0:
        if yf_shares and yf_shares > 0:
            recommended_shares = float(yf_shares)
            split_status = "ADJUSTED"
            split_note = "Used market diluted share count fallback"
        else:
            split_status = "WARN"
            split_note = "Diluted shares missing"

    bs_ok = bs_total > 0 and bs_passes == bs_total
    cf_ok = cf_total > 0 and cf_passes == cf_total
    unit_ok = split_status in ("PASS", "ADJUSTED")

    if bs_ok and cf_ok and unit_ok:
        overall = "VERIFIED"
    elif (bs_total > 0 or cf_total > 0):
        overall = "PARTIAL" if (bs_passes > 0 or cf_passes > 0) else "WARNING"
    else:
        overall = "UNAVAILABLE"

    return {
        "status": overall,
        "filing_source": filing_source,
        "latest_filing_date": latest_filing_date,
        "balance_sheet_check": f"{bs_passes}/{bs_total} FY PASS" if bs_total else "N/A",
        "cash_flow_check": f"{cf_passes}/{cf_total} FY PASS" if cf_total else "N/A",
        "unit_split_check": split_status,
        "unit_split_note": split_note,
        "recommended_shares": recommended_shares,
        "yearly_checks": yearly_checks[-6:],
    }
