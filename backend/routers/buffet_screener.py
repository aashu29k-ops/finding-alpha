"""
Buffet Screener Router - Finding Alpha (Multi-Market + 3-Statement DCF)
=========================================================================
Unified US (10,279+ Nasdaq / NYSE / AMEX / S&P 500 / Dow / Russell 2000)
and India (2,648+ NSE / BSE in INR) Buffet Screener backed by:
  - SEC EDGAR XBRL Company Facts + Accounting Audit Gate (US)
  - Ind-AS Standardized Statements via yfinance + Audit Gate (India)
  - Dynamic Linked 3-Statement DCF with Market-Specific WACC
  - Perpetuity Growth + Exit EV/EBITDA Multiple cross-verification
  - Rate-limited background batch worker + manual per-ticker Re-sync
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from database import DcfValuationCache, SessionLocal
from services.dcf_screener_service import (
    compute_and_cache_ticker,
    create_dcf_batch_job,
    get_dcf_batch_job,
    query_universe_screener,
    run_dcf_batch_worker,
)
from services.three_statement_dcf import build_three_statement_dcf_model
from services.ticker_master import ensure_ticker_master_synced, get_universe_stats
from services.valuation import get_macro_buffett_indicator
from services.filing_thesis import get_filing_thesis_and_risks
from services.india_macro import get_india_buffett_indicator
from services.buffet_config import load_config as _load_config, save_config as _save_config

router = APIRouter()


@router.get("/config")
def get_buffet_config(market: str = Query("us")):
    """Return Buffet screener thresholds for US or India."""
    return _load_config(market)


@router.put("/config")
def update_buffet_config(market: str, payload: dict):
    """Update screener thresholds."""
    cfg = _load_config(market)
    cfg.update(payload)
    _save_config(market, cfg)
    return {"status": "updated", "config": cfg}


@router.get("/universe")
def get_buffet_universe():
    """Return full US + India universe counts and evaluated DCF coverage."""
    ensure_ticker_master_synced(force=False)
    stats = get_universe_stats()
    db = SessionLocal()
    try:
        us_eval = db.query(DcfValuationCache).filter(DcfValuationCache.market == "US").count()
        us_pass = db.query(DcfValuationCache).filter(
            DcfValuationCache.market == "US", DcfValuationCache.buffet_pass.is_(True)
        ).count()
        in_eval = db.query(DcfValuationCache).filter(DcfValuationCache.market == "IN").count()
        in_pass = db.query(DcfValuationCache).filter(
            DcfValuationCache.market == "IN", DcfValuationCache.buffet_pass.is_(True)
        ).count()
    finally:
        db.close()

    stats["us"]["evaluated"] = us_eval
    stats["us"]["passes"] = us_pass
    stats["india"]["evaluated"] = in_eval
    stats["india"]["passes"] = in_pass
    stats["last_updated"] = datetime.utcnow().isoformat()
    return stats


@router.post("/universe/sync")
def sync_buffet_universe():
    """Force refresh of SEC EDGAR + Nasdaq/SP500/Dow/Russell2000 + NSE/BSE master lists."""
    result = ensure_ticker_master_synced(force=True)
    stats = get_universe_stats()
    return {"sync": result, "stats": stats}


@router.get("/screener/us")
def buffet_screener_us(
    index: str = Query("ALL", description="ALL, S&P 500, Nasdaq, Dow Jones, Russell 2000, NYSE, AMEX"),
    search: Optional[str] = Query(None),
    sector: Optional[str] = Query(None),
    passes_only: bool = Query(False),
    min_moat: int = Query(0, ge=0, le=10),
    min_mos: Optional[float] = Query(None),
    evaluated_only: bool = Query(False),
    sort_by: str = Query("smart"),
    sort_dir: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=10, le=200),
    min_layer: int = Query(0, ge=0, le=3, description="0=all, 1=passes L1, 2=passes L1+L2, 3=passes L1+L2+L3"),
    segment: Optional[str] = Query(None, description="Mega Cap, Large Cap, Mid Cap, Small Cap, Micro Cap"),
    valuation: Optional[str] = Query(None, description="UNDERVALUED, FAIRLY VALUED, OVERVALUED"),
):
    """Whole US Market (Nasdaq, NYSE, AMEX, S&P 500, Dow, Russell 2000) in USD."""
    res = query_universe_screener(
        market="US",
        index_filter=index,
        search=search,
        sector=sector,
        passes_only=passes_only,
        min_moat=min_moat,
        min_mos=min_mos,
        evaluated_only=evaluated_only,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
        min_layer=min_layer,
        segment=segment,
        valuation=valuation,
    )
    res["data_freshness"] = "Sourced from SEC EDGAR (10-K/10-Q/8-K) & Yahoo Finance"
    res["disclaimer"] = "Educational research tool. Not investment advice. Do your own research."
    return res


@router.get("/screener/india")
def buffet_screener_india(
    index: str = Query("ALL", description="ALL, NSE, BSE"),
    search: Optional[str] = Query(None),
    sector: Optional[str] = Query(None),
    passes_only: bool = Query(False),
    min_moat: int = Query(0, ge=0, le=10),
    min_mos: Optional[float] = Query(None),
    evaluated_only: bool = Query(False),
    sort_by: str = Query("smart"),
    sort_dir: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=10, le=200),
    min_layer: int = Query(0, ge=0, le=3, description="0=all, 1=passes L1, 2=passes L1+L2, 3=passes L1+L2+L3"),
    segment: Optional[str] = Query(None, description="Large Cap, Mid Cap, Small Cap, Micro Cap"),
    valuation: Optional[str] = Query(None, description="UNDERVALUED, FAIRLY VALUED, OVERVALUED"),
):
    """Whole India Market (NSE + BSE deduplicated, .NS primary) in INR."""
    res = query_universe_screener(
        market="IN",
        index_filter=index,
        search=search,
        sector=sector,
        passes_only=passes_only,
        min_moat=min_moat,
        min_mos=min_mos,
        evaluated_only=evaluated_only,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
        min_layer=min_layer,
        segment=segment,
        valuation=valuation,
    )
    res["data_freshness"] = "Sourced from Yahoo Finance (Ind-AS Statements & Market Quotes)"
    res["disclaimer"] = "Educational research tool. Not investment advice. Do your own research."
    return res


@router.get("/valuation/{ticker}")
def get_full_valuation(
    ticker: str,
    discount_rate: Optional[float] = Query(None, ge=0.04, le=0.25),
    terminal_growth: Optional[float] = Query(None, ge=0.0, le=0.08),
    exit_multiple: Optional[float] = Query(None, ge=2.0, le=45.0),
    rf: Optional[float] = Query(None, ge=0.0, le=0.20),
    beta: Optional[float] = Query(None, ge=0.1, le=4.0),
    erp: Optional[float] = Query(None, ge=0.01, le=0.15),
    cost_of_debt: Optional[float] = Query(None, ge=0.0, le=0.25),
    debt_weight: Optional[float] = Query(None, ge=0.0, le=0.90),
    force_refresh: bool = Query(False),
    market: Optional[str] = Query(None),
):
    """Full Linked 3-Statement DCF + WACC Build + Scenarios + Sensitivity + Provenance."""
    has_overrides = any(
        x is not None
        for x in (discount_rate, terminal_growth, exit_multiple, rf, beta, erp, cost_of_debt, debt_weight)
    )
    if not has_overrides:
        model = compute_and_cache_ticker(ticker, force_refresh=force_refresh)
    else:
        model = build_three_statement_dcf_model(
            symbol=ticker,
            discount_rate_override=discount_rate,
            terminal_growth_override=terminal_growth,
            exit_multiple_override=exit_multiple,
            rf_override=rf,
            beta_override=beta,
            erp_override=erp,
            cost_of_debt_override=cost_of_debt,
            debt_weight_override=debt_weight,
            force_refresh=force_refresh,
        )
    if not model or not model.get("available"):
        detail = (model or {}).get("error") or f"3-Statement financial data unavailable for {ticker}"
        raise HTTPException(status_code=404, detail=detail)
    return model


@router.post("/resync/{ticker}")
def resync_ticker_valuation(ticker: str):
    """Manually clear cache, re-fetch SEC/Ind-AS filings, re-audit, and recalculate 3-Statement DCF."""
    model = compute_and_cache_ticker(ticker, force_refresh=True)
    if not model or not model.get("available"):
        detail = (model or {}).get("error") or f"Failed to re-sync {ticker}"
        raise HTTPException(status_code=404, detail=detail)
    return model


@router.post("/batch/sync")
def start_dcf_batch_sync(
    background_tasks: BackgroundTasks,
    market: str = Query("US", description="US or IN"),
    index: str = Query("ALL", description="ALL, S&P 500, Nasdaq, Dow Jones, Russell 2000, NSE, BSE"),
    limit: int = Query(40, ge=5, le=200),
    force_refresh: bool = Query(False),
):
    """Launch rate-limited background worker computing 3-Statement DCF for selected index/market."""
    m = "US" if market.upper() == "US" else "IN"
    job_id = create_dcf_batch_job(m, limit)
    background_tasks.add_task(run_dcf_batch_worker, job_id, m, index, limit, force_refresh)
    return {"job_id": job_id, "market": m, "index": index, "limit": limit, "status": "queued"}


@router.get("/batch/{job_id}")
def batch_sync_status(job_id: str):
    """Poll status/progress of a 3-Statement DCF background batch sync job."""
    job = get_dcf_batch_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Batch job {job_id} not found")
    return job


@router.get("/thesis/{ticker}")
def get_ticker_thesis_and_risks(
    ticker: str,
    force_refresh: bool = Query(False),
):
    """Primary filing thesis drivers, key 10-K risks, and official NSE/BSE/IR document links."""
    return get_filing_thesis_and_risks(ticker, force_refresh=force_refresh)


@router.get("/buffett-indicator")
def get_buffett_indicator(
    market: str = Query("us", description="us or india"),
    gdp_trillion: Optional[float] = Query(None, gt=0.1, le=200.0, description="User-supplied Nominal GDP ($T), labeled ASSUMPTION"),
    mcap_trillion: Optional[float] = Query(None, gt=0.1, le=200.0, description="User-supplied Total Market Cap ($T) for India, labeled ASSUMPTION"),
):
    """Return US (^W5000 / user GDP) or India (user inputs) Buffett Indicator using only Yahoo Finance / user inputs."""
    if market.strip().lower().startswith("in"):
        return get_india_buffett_indicator(
            mcap_trillion_usd_input=mcap_trillion,
            gdp_trillion_usd_input=gdp_trillion,
        )
    bi = get_macro_buffett_indicator(gdp_trillion_input=gdp_trillion)
    return {
        "market": "US",
        "ratio_pct": bi.get("ratio_pct"),
        "signal": bi.get("regime"),
        "historical_mean": bi.get("historical_mean_pct"),
        "us_gdp_trillion": bi.get("us_gdp_trillions"),
        "wilshire_5000_trillion": bi.get("wilshire_5000_trillions"),
        "gdp_date": bi.get("gdp_date"),
        "gdp_source": bi.get("gdp_source"),
        "market_cap_source": bi.get("market_cap_source"),
        "type_tag": bi.get("type_tag"),
        "requires_user_input": bi.get("requires_user_input"),
        "formula": "US Buffett Indicator = (Wilshire 5000 Total Market Cap ÷ US Nominal GDP) × 100",
        "note": (
            f"Wilshire 5000 from Yahoo Finance (^W5000). US Nominal GDP: {bi.get('gdp_source')}."
            if bi.get("us_gdp_trillions")
            else "Wilshire 5000 from Yahoo Finance (^W5000). US Nominal GDP is not available from Yahoo Finance or SEC EDGAR — enter user input to calculate."
        ),
    }
