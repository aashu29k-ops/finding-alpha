"""
Research Quality Score Engine (Finding Alpha - Phase 4)
=======================================================
Computes a transparent 100-point Research Quality Score from 6 visible, inspectable
components so users never see an opaque black-box score:

  1. Data Completeness                 (20 pts)
  2. Latest Filing Date & Staleness    (15 pts)
  3. Period Consistency                (15 pts)
  4. Reconciliation Checks Passed      (20 pts)
  5. Forecast Confidence (Bear-Bull)   (15 pts)
  6. Valuation Sensitivity (Grid Width)(15 pts)

Research transparency gauge only — never an investment recommendation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional


def _num(x: Any) -> Optional[float]:
    if x is None:
        return None
    try:
        v = float(x)
        return None if v != v else v
    except Exception:
        return None


def compute_research_quality_score(model: Dict[str, Any]) -> Dict[str, Any]:
    """Compute the 6-component Research Quality Score (0–100) for any equity model."""
    ttm = model.get("ttm_snapshot") or {}
    hb = model.get("historical_baseline") or {}
    dcf = model.get("dcf_valuation") or {}
    wb = model.get("wacc_breakdown") or {}
    badge = model.get("verification_badge") or {}
    vr = model.get("valuation_range") or {}
    sg = model.get("sensitivity_grid") or {}
    y1c = model.get("year1_revenue_check") or {}
    verdict_withheld = bool(model.get("verdict_withheld"))
    is_fin = bool(model.get("is_financial"))
    cur_sym = model.get("currency_symbol") or "$"

    # ── 1. Data Completeness (20 pts) ────────────────────────────────────────
    core_checks = [
        ("Revenue (TTM/FY)", ttm.get("revenue") is not None),
        ("Operating Income", ttm.get("operating_income") is not None),
        ("D&A (CF Statement)", ttm.get("depreciation_amortization") is not None),
        ("EBITDA", ttm.get("ebitda") is not None),
        ("Net Income", ttm.get("net_income") is not None),
        ("Operating Cash Flow", ttm.get("operating_cash_flow") is not None),
        ("CapEx", ttm.get("capex") is not None),
        ("Free Cash Flow", ttm.get("free_cash_flow") is not None),
        ("Cash & Equivalents", ttm.get("cash_and_equivalents") is not None),
        ("Total Debt", ttm.get("total_debt") is not None),
        ("Stockholders Equity", ttm.get("stockholders_equity") is not None),
        ("Diluted Shares", model.get("diluted_shares") is not None),
        ("Diluted EPS", ttm.get("eps_diluted") is not None),
        ("Spot Market Price", model.get("market_price") is not None),
        ("Beta", wb.get("beta_reported") is not None),
        ("≥ 5 Fiscal Years", (hb.get("fiscal_years_available") or 0) >= 5),
    ]
    present_cnt = sum(1 for _, ok in core_checks if ok)
    missing_fields = [name for name, ok in core_checks if not ok]
    comp_pts = round(20.0 * present_cnt / len(core_checks), 1)
    comp_status = "Strong" if comp_pts >= 17.5 else ("Moderate" if comp_pts >= 12.0 else "Weak")

    # ── 2. Latest Filing Date & Staleness (15 pts) ──────────────────────────
    filed_str = model.get("latest_filing_date") or badge.get("latest_filing_date")
    days_stale: Optional[int] = None
    staleness_label = "Unknown"
    fresh_pts = 0.0
    if filed_str:
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
            try:
                fdt = datetime.strptime(str(filed_str)[:10], "%Y-%m-%d")
                days_stale = max(0, (datetime.utcnow() - fdt).days)
                break
            except Exception:
                continue
    if days_stale is not None:
        if days_stale <= 100:
            fresh_pts = 15.0
            staleness_label = "Fresh (≤100d)"
        elif days_stale <= 180:
            fresh_pts = 12.0
            staleness_label = "Current (101–180d)"
        elif days_stale <= 365:
            fresh_pts = 8.0
            staleness_label = "Aging (181–365d)"
        else:
            fresh_pts = 3.0
            staleness_label = f"Stale ({days_stale}d)"

    # ── 3. Period Consistency (15 pts) ──────────────────────────────────────
    base_period = model.get("base_period")
    has_base = bool(base_period and "N/A" not in str(base_period))
    margins_aligned = (hb.get("ebitda_margin_ttm_pct") is not None) or (hb.get("operating_margin_ttm_pct") is not None)
    eps_aligned = (ttm.get("eps_diluted") is not None and bool(ttm.get("eps_basis")) and dcf.get("pe_gaap_ttm") is not None)
    y1_status = y1c.get("status") or "NOT_APPLICABLE"

    period_pts = 0.0
    if has_base:
        period_pts += 4.0
    if margins_aligned:
        period_pts += 4.0
    if eps_aligned:
        period_pts += 3.0
    if not verdict_withheld:
        period_pts += 4.0
    else:
        period_pts = min(period_pts, 3.0)
    period_pts = round(min(15.0, period_pts), 1)
    period_status = "Consistent" if (period_pts >= 13.0 and not verdict_withheld) else ("Withheld / Guardrail Fail" if verdict_withheld else "Partial")

    # ── 4. Reconciliation Checks Passed (20 pts) ────────────────────────────
    rec_code = badge.get("status") or "NOT_AVAILABLE"
    p7 = model.get("reconciliation_checks") or {}
    p7_failed = int(p7.get("failed_count") or 0)
    p7_passed = int(p7.get("passed_count") or 0)
    p7_total = int(p7.get("total_checks") or 0)

    if rec_code in ("CHECKS_PASSED", "VERIFIED"):
        rec_pts = 20.0
        rec_status = "Passed"
    elif rec_code in ("PARTIAL_CHECKS", "PARTIAL"):
        rec_pts = 13.0
        rec_status = "Partial"
    elif rec_code in ("CHECK_WARNING", "WARNING"):
        rec_pts = 5.0
        rec_status = "Warning"
    else:
        rec_pts = 0.0
        rec_status = "Unavailable"

    if p7_total > 0 and p7_failed > 0:
        rec_pts = max(0.0, round(min(rec_pts, 8.0) - (p7_failed * 2.0), 1))
        rec_status = f"Failed ({p7_failed}/{p7_total})"

    p7_note = f"; Identity/Period: {p7_passed}/{p7_total} PASS" if p7_total > 0 else ""

    # ── 5. Forecast Confidence (Bear-to-Bull Spread, 15 pts) ────────────────
    bear_iv = _num(vr.get("bear_iv"))
    base_iv = _num(vr.get("base_iv"))
    bull_iv = _num(vr.get("bull_iv"))
    spread_pct: Optional[float] = None
    fc_pts = 0.0
    fc_status = "Unavailable"
    if verdict_withheld:
        fc_status = "Withheld"
        fc_detail = "Valuation verdict withheld by automatic guardrail or reconciliation check."
    elif is_fin:
        # Financials bypass 3-Stmt UFCF forecast scenarios; give partial neutral credit if Graham/EPV computed
        fc_pts = 6.0 if dcf.get("intrinsic_value_per_share") else 0.0
        fc_status = "Equity Proxy (Financials)"
        fc_detail = "3-Statement Bear/Base/Bull DCF skipped for banking/financial sector."
    elif bear_iv is not None and base_iv and base_iv > 0 and bull_iv is not None:
        spread_pct = round(((bull_iv - bear_iv) / base_iv) * 100.0, 1)
        if spread_pct <= 35.0:
            fc_pts = 15.0
            fc_status = "High Confidence (Tight)"
        elif spread_pct <= 60.0:
            fc_pts = 12.0
            fc_status = "Moderate-High"
        elif spread_pct <= 90.0:
            fc_pts = 8.0
            fc_status = "Moderate"
        elif spread_pct <= 130.0:
            fc_pts = 5.0
            fc_status = "Wide Spread"
        else:
            fc_pts = 2.0
            fc_status = "Very Wide Spread"
        fc_detail = (
            f"Bear {cur_sym}{bear_iv:,.2f} to Bull {cur_sym}{bull_iv:,.2f} vs Base {cur_sym}{base_iv:,.2f} "
            f"(Spread {spread_pct:.1f}%)"
        )
    else:
        fc_detail = "Bear/Base/Bull scenarios unavailable."

    # ── 6. Valuation Sensitivity (Grid Range Width, 15 pts) ─────────────────
    grid_vals = [
        _num(c.get("iv_per_share"))
        for row in (sg.get("rows") or [])
        for c in (row.get("cells") or [])
        if _num(c.get("iv_per_share")) is not None and _num(c.get("iv_per_share")) > 0
    ]
    width_pct: Optional[float] = None
    sens_pts = 0.0
    sens_status = "Unavailable"
    sens_flags: List[str] = []
    if wb.get("beta_high_flag"):
        sens_flags.append(f"Beta {wb.get('beta')} > 1.50")
    if wb.get("beta_low_flag"):
        sens_flags.append(f"Beta {wb.get('beta')} < 0.50")
    if dcf.get("exit_implied_growth_exceeds_gdp"):
        sens_flags.append(f"Exit-implied g {dcf.get('implied_g_from_exit_pct')}% > GDP cap")

    if verdict_withheld:
        sens_status = "Withheld"
        sens_detail = "Sensitivity range withheld by automatic guardrail or reconciliation check."
    elif is_fin:
        sens_pts = 6.0 if dcf.get("intrinsic_value_per_share") else 0.0
        sens_status = "N/A (Financials)"
        sens_detail = "WACC × g sensitivity grid not applicable to Graham financial proxy."
    elif grid_vals and (dcf.get("intrinsic_value_perpetuity") or base_iv):
        g_min = min(grid_vals)
        g_max = max(grid_vals)
        denom = _num(dcf.get("intrinsic_value_perpetuity")) or base_iv or 1.0
        width_pct = round(((g_max - g_min) / abs(denom)) * 100.0, 1)
        if width_pct <= 75.0:
            sens_pts = 15.0
            sens_status = "Low Sensitivity"
        elif width_pct <= 120.0:
            sens_pts = 11.0
            sens_status = "Moderate Sensitivity"
        elif width_pct <= 170.0:
            sens_pts = 7.0
            sens_status = "High Sensitivity"
        else:
            sens_pts = 4.0
            sens_status = "Very High Sensitivity"

        if wb.get("beta_high_flag") or wb.get("beta_low_flag"):
            sens_pts -= 2.0
        if dcf.get("exit_implied_growth_exceeds_gdp"):
            sens_pts -= 2.0
        sens_pts = round(max(0.0, sens_pts), 1)
        sens_detail = (
            f"8%–14% WACC × 2%–3% g span: {cur_sym}{g_min:,.2f}–{cur_sym}{g_max:,.2f} "
            f"(Width {width_pct:.1f}%)" + (f" · Flags: {', '.join(sens_flags)}" if sens_flags else "")
        )
    else:
        sens_detail = "Sensitivity grid unavailable."

    total_score = round(comp_pts + fresh_pts + period_pts + rec_pts + fc_pts + sens_pts, 1)
    tier = "High" if total_score >= 78.0 else ("Moderate" if total_score >= 55.0 else "Low")

    components = [
        {
            "key": "data_completeness",
            "label": "Data Completeness",
            "points": comp_pts,
            "max_points": 20,
            "status": comp_status,
            "metric_value": f"{present_cnt}/{len(core_checks)} fields ({hb.get('fiscal_years_available') or 0} FYs)",
            "detail": (
                "All 16 core statement & market inputs populated."
                if not missing_fields
                else f"Missing: {', '.join(missing_fields[:5])}{'...' if len(missing_fields) > 5 else ''}"
            ),
            "type_tag": "CALCULATED",
        },
        {
            "key": "filing_staleness",
            "label": "Latest Filing Date & Staleness",
            "points": fresh_pts,
            "max_points": 15,
            "status": staleness_label,
            "metric_value": f"{filed_str or 'N/A'}" + (f" ({days_stale}d old)" if days_stale is not None else ""),
            "detail": f"Latest primary filing/statement date {filed_str or 'unavailable'}; staleness {days_stale if days_stale is not None else '--'} days.",
            "days_stale": days_stale,
            "latest_filing_date": filed_str,
            "type_tag": "CALCULATED",
        },
        {
            "key": "period_consistency",
            "label": "Period Consistency",
            "points": period_pts,
            "max_points": 15,
            "status": period_status,
            "metric_value": base_period or "N/A",
            "detail": (
                f"Base: {base_period or 'N/A'} · Margins aligned: {'Yes' if margins_aligned else 'No'} · "
                f"EPS/PE aligned: {'Yes' if eps_aligned else 'No'} · Yr1 Check: {y1_status}"
            ),
            "type_tag": "CALCULATED",
        },
        {
            "key": "reconciliation_checks",
            "label": "Reconciliation Checks Passed",
            "points": rec_pts,
            "max_points": 20,
            "status": rec_status,
            "metric_value": rec_code,
            "detail": (
                f"BS: {badge.get('balance_sheet_check') or 'N/A'} · "
                f"CF: {badge.get('cash_flow_check') or 'N/A'} · "
                f"Split: {badge.get('unit_split_check') or 'N/A'}{p7_note}"
            ),
            "type_tag": "CALCULATED",
        },
        {
            "key": "forecast_confidence",
            "label": "Forecast Confidence (Bear–Bull Spread)",
            "points": fc_pts,
            "max_points": 15,
            "status": fc_status,
            "metric_value": f"{spread_pct:.1f}% spread" if spread_pct is not None else fc_status,
            "detail": fc_detail,
            "spread_pct": spread_pct,
            "type_tag": "CALCULATED",
        },
        {
            "key": "valuation_sensitivity",
            "label": "Valuation Sensitivity (Range Width)",
            "points": sens_pts,
            "max_points": 15,
            "status": sens_status,
            "metric_value": f"{width_pct:.1f}% width" if width_pct is not None else sens_status,
            "detail": sens_detail,
            "width_pct": width_pct,
            "flags": sens_flags,
            "type_tag": "CALCULATED",
        },
    ]

    return {
        "total_score": total_score,
        "max_score": 100,
        "tier": tier,
        "components": components,
        "methodology_note": (
            "Sum of 6 visible components (Data Completeness 20, Filing Staleness 15, Period Consistency 15, "
            "Reconciliation Checks 20, Forecast Confidence 15, Valuation Sensitivity 15). Research reliability gauge only — not investment advice."
        ),
        "type_tag": "CALCULATED",
    }
