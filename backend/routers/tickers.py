"""
Unified Multi-Market Ticker Search & Universe Metadata Router
"""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from services.ticker_master import (
    ensure_ticker_master_synced,
    get_ticker_record,
    get_universe_stats,
    search_tickers,
)

router = APIRouter()


@router.get("/search")
def search_universe_tickers(
    q: str = Query(..., min_length=1),
    market: str = Query("ALL", description="ALL, US, or IN"),
    index: Optional[str] = Query(None, description="ALL, S&P 500, Nasdaq, Dow Jones, Russell 2000, NSE, BSE"),
    limit: int = Query(25, ge=1, le=100),
):
    """Search across all active US & Indian listed equities."""
    return search_tickers(query=q, market=market.upper(), index_filter=index, limit=limit)


@router.get("/stats")
def universe_statistics():
    """Return total ticker counts per exchange and index."""
    return get_universe_stats()


@router.post("/sync")
def trigger_universe_sync(background_tasks: BackgroundTasks):
    """Force refresh of SEC, Nasdaq, S&P 500, Dow, Russell 2000, and NSE/BSE master lists."""
    background_tasks.add_task(ensure_ticker_master_synced, True)
    return {"status": "sync_started"}


@router.get("/{symbol}")
def ticker_metadata(symbol: str):
    """Look up canonical multi-market metadata for a ticker."""
    rec = get_ticker_record(symbol)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Ticker {symbol} not found in master index")
    return rec
