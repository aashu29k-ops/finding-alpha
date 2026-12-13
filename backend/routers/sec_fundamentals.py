"""
SEC EDGAR Fundamentals & Buffett Valuation Router
=================================================
Exposes official SEC Company Facts API ratios, Owner Earnings, 10-Year DCF
intrinsic valuation, Buffett Quality Screen flags, and Macro Buffett Indicator.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from services.dcf_screener_service import compute_and_cache_ticker
from services.three_statement_dcf import build_three_statement_dcf_model
from services.valuation import get_sec_stock_analysis, get_macro_buffett_indicator

router = APIRouter()

DEFAULT_SEC_SCREEN_UNIVERSE = [
    "AAPL", "MSFT", "GOOGL", "NVDA", "META", "AMZN", "BRK-B",
    "COST", "KO", "PG", "JNJ", "HD", "V", "MA", "UNH",
    "CROX", "DECK", "QCOM", "CSCO", "TXN", "ADI", "KLAC",
    "LRCX", "AMAT", "SNPS", "CDNS", "MEDP", "FIX", "FN", "BOOT",
]


@router.get("/macro/buffett-indicator")
def macro_buffett_indicator(
    gdp_trillion: Optional[float] = Query(None, gt=0, description="Optional user-supplied US Nominal GDP in $T (ASSUMPTION)"),
):
    """Return Macro Buffett Indicator from Yahoo Finance (^W5000) and optional user-supplied US GDP (ASSUMPTION)."""
    return get_macro_buffett_indicator(gdp_trillion_input=gdp_trillion)


@router.get("/screener")
def sec_buffett_screener(
    tickers: Optional[str] = Query(None, description="Comma-separated tickers"),
    discount_rate: float = Query(0.10, ge=0.05, le=0.25),
    terminal_growth: float = Query(0.03, ge=0.0, le=0.08),
    terminal_multiple: Optional[float] = Query(None, ge=3.0, le=40.0),
    fcf_basis: str = Query("fcf", description="fcf, normalized_3y, or owner_earnings"),
    buffett_quality_only: bool = Query(False),
    limit: int = Query(30, ge=1, le=50),
):
    """
    Screen US equities using official SEC EDGAR Company Facts + Yahoo Finance prices.
    """
    if tickers:
        universe = [t.strip().upper() for t in tickers.split(",") if t.strip()][:limit]
    else:
        universe = DEFAULT_SEC_SCREEN_UNIVERSE[:limit]

    rows = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {
            ex.submit(
                get_sec_stock_analysis,
                tk,
                discount_rate,
                terminal_growth,
                terminal_multiple,
                fcf_basis,
            ): tk
            for tk in universe
        }
        for fut in as_completed(futures):
            try:
                res = fut.result()
                if res:
                    rows.append(res)
            except Exception:
                continue

    if buffett_quality_only:
        rows = [
            r for r in rows
            if r.get("is_sec_filer") and r.get("quality_screen", {}).get("buffett_quality_pass")
        ]

    # Sort SEC filers first, then quality score desc, then margin of safety desc
    rows.sort(
        key=lambda r: (
            0 if r.get("is_sec_filer") else 1,
            -(r.get("quality_screen", {}).get("quality_score") or 0),
            -(r.get("buffett_valuation", {}).get("margin_of_safety_pct") or -9999),
        )
    )

    return {
        "total": len(rows),
        "sec_filers": sum(1 for r in rows if r.get("is_sec_filer")),
        "buffett_quality_passes": sum(
            1 for r in rows
            if r.get("is_sec_filer") and r.get("quality_screen", {}).get("buffett_quality_pass")
        ),
        "stocks": rows,
    }


@router.get("/{ticker}/analysis")
def sec_stock_analysis(
    ticker: str,
    discount_rate: float = Query(0.10, ge=0.05, le=0.25),
    terminal_growth: float = Query(0.03, ge=0.0, le=0.08),
    terminal_multiple: Optional[float] = Query(None, ge=3.0, le=40.0),
    fcf_basis: str = Query("fcf", description="fcf, normalized_3y, or owner_earnings"),
):
    """
    Full SEC EDGAR multi-year fundamentals, ratios, Owner Earnings, 10Y DCF
    intrinsic value, Margin of Safety, and Buffett Quality Screen flags.
    """
    return get_sec_stock_analysis(
        ticker=ticker,
        discount_rate=discount_rate,
        terminal_growth=terminal_growth,
        terminal_multiple=terminal_multiple,
        fcf_basis=fcf_basis,
    )


@router.get("/{ticker}/three-statement")
def sec_three_statement_dcf(
    ticker: str,
    discount_rate: Optional[float] = Query(None, ge=0.04, le=0.25),
    terminal_growth: Optional[float] = Query(None, ge=0.0, le=0.08),
    exit_multiple: Optional[float] = Query(None, ge=2.0, le=45.0),
    force_refresh: bool = Query(False),
):
    """Full Linked 3-Statement DCF + WACC + Accounting Audit Gate (US SEC & India Ind-AS)."""
    if discount_rate is None and terminal_growth is None and exit_multiple is None:
        model = compute_and_cache_ticker(ticker, force_refresh=force_refresh)
    else:
        model = build_three_statement_dcf_model(
            symbol=ticker,
            discount_rate_override=discount_rate,
            terminal_growth_override=terminal_growth,
            exit_multiple_override=exit_multiple,
            force_refresh=force_refresh,
        )
    if not model or not model.get("available"):
        raise HTTPException(status_code=404, detail=(model or {}).get("error") or f"Data unavailable for {ticker}")
    return model


@router.post("/{ticker}/resync")
def sec_resync_ticker(ticker: str):
    """Force re-sync of SEC/Ind-AS filings, re-run accounting audit, and recompute 3-Statement DCF."""
    model = compute_and_cache_ticker(ticker, force_refresh=True)
    if not model or not model.get("available"):
        raise HTTPException(status_code=404, detail=(model or {}).get("error") or f"Failed to resync {ticker}")
    return model
