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

from datetime import datetime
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

    def _is_coarsely_rounded(val: Optional[float]) -> bool:
        return bool(val and val >= 1e9 and (round(val) % 100_000_000 == 0))

    # Unit & Split Alignment Check
    shares = ttm.get("diluted_shares")
    split_status = "PASS"
    split_note = "Shares and market price share consistent unit & split basis"
    recommended_shares = shares

    if market_price and market_price > 0 and shares and shares > 0:
        implied_mcap = market_price * shares
        if yf_market_cap and yf_market_cap > 0:
            ratio = implied_mcap / yf_market_cap
            # Do NOT overwrite exact SEC diluted shares (ratio within [0.85, 1.15]) with rounded Yahoo shares
            if (ratio < 0.70 or ratio > 1.35) and yf_shares and yf_shares > 0 and not _is_coarsely_rounded(yf_shares):
                split_status = "ADJUSTED"
                split_note = (
                    f"Reported shares implied MCap ratio {ratio:.2f}x vs market; "
                    f"aligned to Yahoo Finance split-adjusted shares ({yf_shares:,.0f})"
                )
                recommended_shares = float(yf_shares)
            elif ratio < 0.70 or ratio > 1.35:
                split_status = "WARN"
                split_note = f"Reported shares implied MCap ratio {ratio:.2f}x vs market; verify share class"
    elif not shares or shares <= 0:
        if yf_shares and yf_shares > 0:
            recommended_shares = float(yf_shares)
            split_status = "ADJUSTED"
            split_note = "Used Yahoo Finance diluted share count (SEC shares unavailable)"
        else:
            split_status = "WARN"
            split_note = "Diluted shares not available"

    bs_ok = bs_total > 0 and bs_passes == bs_total
    cf_ok = cf_total > 0 and cf_passes == cf_total
    unit_ok = split_status in ("PASS", "ADJUSTED")

    if bs_ok and cf_ok and unit_ok:
        overall = "CHECKS_PASSED"
    elif (bs_total > 0 or cf_total > 0):
        overall = "PARTIAL_CHECKS" if (bs_passes > 0 or cf_passes > 0) else "CHECK_WARNING"
    else:
        overall = "NOT_AVAILABLE"

    return {
        "status": overall,
        "filing_source": filing_source,
        "latest_filing_date": latest_filing_date,
        "balance_sheet_check": f"{bs_passes}/{bs_total} FY PASS" if bs_total else "Not Available",
        "cash_flow_check": f"{cf_passes}/{cf_total} FY PASS" if cf_total else "Not Available",
        "unit_split_check": split_status,
        "unit_split_note": split_note,
        "recommended_shares": recommended_shares,
        "yearly_checks": yearly_checks[-6:],
    }


def run_phase7_reconciliation_checks(
    *,
    market: str,
    currency_symbol: str,
    market_price: Optional[float],
    diluted_shares: Optional[float],
    market_cap: Optional[float],
    enterprise_value: Optional[float],
    total_debt: Optional[float],
    cash_and_marketable_securities: Optional[float],
    eps_ttm: Optional[float],
    pe_gaap_ttm: Optional[float],
    ttm_snapshot: Dict[str, Any],
    historical_baseline: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Phase 7 Automatic Verification Gate:
      1. Market Cap = Price × Shares
      2. Enterprise Value = Market Cap + Debt − Cash
      3. P/E × EPS = Price
      4. Margins Reproduce From the Filing
      5. Periods Match Across Income, Cash Flow, Balance Sheet & Shares

    Any FAIL sets `withhold_verdict = True` so misleading verdicts are withheld.
    """
    checks: List[Dict[str, Any]] = []
    cur = currency_symbol or "$"

    def _fmt_big(v: Optional[float]) -> str:
        if v is None:
            return "N/A"
        av = abs(float(v))
        sgn = "-" if v < 0 else ""
        if av >= 1e12:
            return f"{sgn}{cur}{av / 1e12:.2f}T"
        if av >= 1e9:
            return f"{sgn}{cur}{av / 1e9:.2f}B"
        if av >= 1e6:
            return f"{sgn}{cur}{av / 1e6:.1f}M"
        return f"{sgn}{cur}{av:,.0f}"

    # 1. Market Cap = Price × Shares
    if market_price and market_price > 0 and diluted_shares and diluted_shares > 0 and market_cap and market_cap > 0:
        expected_mc = float(market_price) * float(diluted_shares)
        var_mc = abs(float(market_cap) - expected_mc) / expected_mc * 100.0
        mc_pass = var_mc <= 0.5
        checks.append({
            "key": "market_cap_identity",
            "label": "Market Cap = Price × Shares",
            "status": "PASS" if mc_pass else "FAIL",
            "expected": _fmt_big(expected_mc),
            "actual": _fmt_big(market_cap),
            "variance": f"{var_mc:.3f}%",
            "detail": (
                f"{cur}{market_price:.2f} × {diluted_shares / 1e6:,.2f}M = {_fmt_big(expected_mc)} vs {_fmt_big(market_cap)}"
            ),
            "type_tag": "CALCULATED",
        })
    else:
        checks.append({
            "key": "market_cap_identity",
            "label": "Market Cap = Price × Shares",
            "status": "FAIL",
            "expected": "Price × Shares",
            "actual": _fmt_big(market_cap),
            "variance": None,
            "detail": "Missing spot price, diluted shares, or market cap.",
            "type_tag": "CALCULATED",
        })

    # 2. EV = Market Cap + Debt − Cash
    if market_cap and market_cap > 0 and total_debt is not None and cash_and_marketable_securities is not None and enterprise_value is not None:
        expected_ev = float(market_cap) + float(total_debt) - float(cash_and_marketable_securities)
        denom_ev = max(abs(expected_ev), abs(float(market_cap)), 1.0)
        var_ev = abs(float(enterprise_value) - expected_ev) / denom_ev * 100.0
        ev_pass = var_ev <= 0.5
        checks.append({
            "key": "ev_identity",
            "label": "EV = Market Cap + Debt − Cash",
            "status": "PASS" if ev_pass else "FAIL",
            "expected": _fmt_big(expected_ev),
            "actual": _fmt_big(enterprise_value),
            "variance": f"{var_ev:.3f}%",
            "detail": (
                f"{_fmt_big(market_cap)} + {_fmt_big(total_debt)} − {_fmt_big(cash_and_marketable_securities)} = {_fmt_big(expected_ev)}"
            ),
            "type_tag": "CALCULATED",
        })
    else:
        checks.append({
            "key": "ev_identity",
            "label": "EV = Market Cap + Debt − Cash",
            "status": "FAIL",
            "expected": "MCap + Debt − Cash",
            "actual": _fmt_big(enterprise_value),
            "variance": None,
            "detail": "Missing market cap, total debt, cash & equivalents, or enterprise value.",
            "type_tag": "CALCULATED",
        })

    # 3. P/E × EPS = Price
    if eps_ttm is not None and eps_ttm > 0 and market_price and market_price > 0:
        if pe_gaap_ttm is not None and pe_gaap_ttm > 0:
            implied_px = float(pe_gaap_ttm) * float(eps_ttm)
            var_px = abs(implied_px - float(market_price)) / float(market_price) * 100.0
            pe_pass = var_px <= 1.0
            checks.append({
                "key": "pe_eps_identity",
                "label": "P/E × EPS = Price",
                "status": "PASS" if pe_pass else "FAIL",
                "expected": f"{cur}{market_price:.2f}",
                "actual": f"{cur}{implied_px:.2f}",
                "variance": f"{var_px:.3f}%",
                "detail": f"P/E {pe_gaap_ttm:.2f}x × EPS {cur}{eps_ttm:.2f} = {cur}{implied_px:.2f} vs spot {cur}{market_price:.2f}",
                "type_tag": "CALCULATED",
            })
        else:
            checks.append({
                "key": "pe_eps_identity",
                "label": "P/E × EPS = Price",
                "status": "FAIL",
                "expected": f"{cur}{market_price:.2f}",
                "actual": "N/A",
                "variance": None,
                "detail": f"Positive TTM EPS ({cur}{eps_ttm:.2f}) present but P/E missing.",
                "type_tag": "CALCULATED",
            })
    elif eps_ttm is not None and eps_ttm <= 0:
        pe_valid_neg = pe_gaap_ttm is None
        checks.append({
            "key": "pe_eps_identity",
            "label": "P/E × EPS = Price",
            "status": "PASS" if pe_valid_neg else "FAIL",
            "expected": "N/A (non-positive EPS)",
            "actual": f"{pe_gaap_ttm}x" if pe_gaap_ttm is not None else "N/A",
            "variance": None,
            "detail": (
                f"Non-positive EPS ({cur}{eps_ttm:.2f}): P/E correctly omitted."
                if pe_valid_neg
                else f"P/E ({pe_gaap_ttm}) populated despite non-positive EPS ({eps_ttm})."
            ),
            "type_tag": "CALCULATED",
        })
    else:
        checks.append({
            "key": "pe_eps_identity",
            "label": "P/E × EPS = Price",
            "status": "NOT_APPLICABLE" if pe_gaap_ttm is None else "FAIL",
            "expected": "EPS & Price required",
            "actual": f"{pe_gaap_ttm}x" if pe_gaap_ttm is not None else "N/A",
            "variance": None,
            "detail": "GAAP TTM EPS unavailable; P/E not computed." if pe_gaap_ttm is None else "P/E populated without EPS.",
            "type_tag": "CALCULATED",
        })

    # 4. Margins Reproduce From the Filing
    rev = ttm_snapshot.get("revenue")
    gp = ttm_snapshot.get("gross_profit")
    op_inc = ttm_snapshot.get("operating_income")
    da = ttm_snapshot.get("depreciation_amortization")
    ebitda = ttm_snapshot.get("ebitda")
    gp_pct = historical_baseline.get("gross_margin_ttm_pct")
    op_pct = historical_baseline.get("operating_margin_ttm_pct")
    eb_pct = historical_baseline.get("ebitda_margin_ttm_pct")

    margin_diffs: List[str] = []
    margin_verified_parts: List[str] = []
    margin_fail = False
    if not rev or rev <= 0:
        margin_fail = True
        margin_diffs.append("TTM revenue <= 0 or missing")
    else:
        if gp is not None and gp_pct is not None:
            calc_gp = (gp / rev) * 100.0
            diff_gp = abs(calc_gp - float(gp_pct))
            if diff_gp > 0.15:
                margin_fail = True
                margin_diffs.append(f"GP% {calc_gp:.2f}% vs {gp_pct}%")
            else:
                margin_verified_parts.append(f"GP {calc_gp:.2f}%")
        elif gp_pct is not None:
            margin_fail = True
            margin_diffs.append("GP% populated without filing Gross Profit")

        if op_inc is not None and op_pct is not None:
            calc_op = (op_inc / rev) * 100.0
            diff_op = abs(calc_op - float(op_pct))
            if diff_op > 0.15:
                margin_fail = True
                margin_diffs.append(f"Op% {calc_op:.2f}% vs {op_pct}%")
            else:
                margin_verified_parts.append(f"Op {calc_op:.2f}%")
        elif op_pct is not None:
            margin_fail = True
            margin_diffs.append("Op% populated without filing Operating Income")

        if op_inc is not None and da is not None and ebitda is not None:
            exp_eb = op_inc + da
            if exp_eb != 0 and abs(ebitda - exp_eb) / max(abs(exp_eb), 1.0) * 100.0 > 0.5:
                margin_fail = True
                margin_diffs.append("EBITDA != OpInc + D&A")
            elif eb_pct is not None:
                calc_eb = (ebitda / rev) * 100.0
                if abs(calc_eb - float(eb_pct)) > 0.15:
                    margin_fail = True
                    margin_diffs.append(f"EBITDA% {calc_eb:.2f}% vs {eb_pct}%")
                else:
                    margin_verified_parts.append(f"EBITDA {calc_eb:.2f}%")
        elif eb_pct is not None and ebitda is None:
            margin_fail = True
            margin_diffs.append("EBITDA% populated without EBITDA")

        if not margin_verified_parts:
            margin_fail = True
            margin_diffs.append("No gross or operating margin reproduced from filing")

    checks.append({
        "key": "margins_reproduce",
        "label": "Margins Reproduce From Filing",
        "status": "FAIL" if margin_fail else "PASS",
        "expected": "Within ±0.15 pp of filing",
        "actual": "; ".join(margin_diffs) if margin_fail else ", ".join(margin_verified_parts),
        "variance": "FAIL" if margin_fail else "≤0.15 pp",
        "detail": (
            f"Margin mismatch: {'; '.join(margin_diffs)}"
            if margin_fail
            else f"Reproduced directly from TTM filing revenue ({', '.join(margin_verified_parts)})."
        ),
        "type_tag": "CALCULATED",
    })

    # 5. Periods Match Across Statements
    anchor_end = ttm_snapshot.get("period_end")
    audit_meta = ttm_snapshot.get("audit_meta") or {}
    period_mismatches: List[str] = []
    checked_fields: List[str] = []

    def _parse_iso_d(s: Optional[str]) -> Optional[datetime]:
        if not s:
            return None
        try:
            return datetime.strptime(str(s)[:10], "%Y-%m-%d")
        except Exception:
            return None

    anchor_dt = _parse_iso_d(anchor_end)
    if not anchor_dt:
        period_mismatches.append("Missing TTM period_end")
    elif market == "US":
        core_keys = (
            "revenue", "operating_income", "net_income", "depreciation_amortization",
            "operating_cash_flow", "capex", "eps_diluted", "cash_and_equivalents",
            "long_term_debt", "short_term_debt", "stockholders_equity", "diluted_shares",
        )
        for k in core_keys:
            meta_k = audit_meta.get(k)
            if not isinstance(meta_k, dict) or not meta_k.get("end"):
                continue
            k_end = meta_k.get("end")
            k_dt = _parse_iso_d(k_end)
            checked_fields.append(f"{k}={k_end}")
            if not k_dt or abs((anchor_dt - k_dt).days) > 35:
                period_mismatches.append(f"{k} ({k_end} vs anchor {anchor_end})")
    else:
        checked_fields.append(f"Ind-AS anchor={anchor_end}")

    per_pass = len(period_mismatches) == 0 and bool(anchor_dt)
    checks.append({
        "key": "periods_match",
        "label": "Periods Match Across Statements",
        "status": "PASS" if per_pass else "FAIL",
        "expected": f"Aligned to {anchor_end or 'period_end'} (≤35d)",
        "actual": f"{len(checked_fields)} items aligned" if per_pass else "; ".join(period_mismatches),
        "variance": "0 mismatches" if per_pass else f"{len(period_mismatches)} mismatch(es)",
        "detail": (
            f"All {len(checked_fields)} statement items align to {anchor_end}."
            if per_pass
            else f"Period mismatch across statements: {'; '.join(period_mismatches)}"
        ),
        "type_tag": "CALCULATED",
    })

    passed_cnt = sum(1 for c in checks if c["status"] == "PASS")
    failed_checks = [c for c in checks if c["status"] == "FAIL"]
    na_cnt = sum(1 for c in checks if c["status"] == "NOT_APPLICABLE")
    failed_reasons = [f"{c['label']}: {c['detail']}" for c in failed_checks]

    return {
        "all_passed": len(failed_checks) == 0,
        "withhold_verdict": len(failed_checks) > 0,
        "passed_count": passed_cnt,
        "failed_count": len(failed_checks),
        "na_count": na_cnt,
        "total_checks": len(checks),
        "summary": (
            f"{passed_cnt}/{len(checks)} automatic checks passed"
            if not failed_checks
            else f"FAILED ({len(failed_checks)} check{'s' if len(failed_checks) > 1 else ''} failed — verdict withheld)"
        ),
        "failed_reasons": failed_reasons,
        "checks": checks,
    }
