"""
Base Tier Public Preview Router
Serves strictly 5 sample tickers with approved public price/change fields only.
Never computes or returns DCF, moat scores, intrinsic values, fundamentals, or ranking logic.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Dict, List

import yfinance as yf
from fastapi import APIRouter

from providers import cache_get, cache_set
from services.ticker_master import get_ticker_record

router = APIRouter()

PUBLIC_SAMPLE_TICKERS = ("AAPL", "MSFT", "NVDA", "GOOGL", "AMZN")


def _fetch_base_sample_row(symbol: str) -> Dict[str, Any]:
    sym = symbol.upper().strip()
    meta = get_ticker_record(sym) or {}
    company_name = meta.get("company_name")
    exchange = meta.get("exchange")
    currency = meta.get("currency") or "USD"

    price = None
    prev_close = None
    change = None
    change_pct = None

    try:
        tk = yf.Ticker(sym)
        fi = tk.fast_info
        last_px = getattr(fi, "last_price", None)
        prev_px = getattr(fi, "previous_close", None)
        cur = getattr(fi, "currency", None)
        if cur:
            currency = str(cur)
        if last_px is not None:
            price = round(float(last_px), 2)
        if prev_px is not None:
            prev_close = float(prev_px)
        if price is not None and prev_close and prev_close != 0:
            change = round(price - prev_close, 2)
            change_pct = round(((price - prev_close) / prev_close) * 100.0, 2)

        if not company_name or not exchange:
            info = tk.info or {}
            company_name = company_name or info.get("shortName") or info.get("longName") or sym
            exchange = exchange or info.get("exchange") or "US"
    except Exception:
        company_name = company_name or sym
        exchange = exchange or "US"

    return {
        "ticker": sym,
        "company_name": company_name or sym,
        "price": price,
        "change": change,
        "change_pct": change_pct,
        "exchange": exchange or "US",
        "currency": currency,
        "data_freshness": "DELAYED",
        "last_updated": datetime.utcnow().isoformat() + "Z",
    }


@router.get("/preview")
def get_base_preview():
    """Return 5 public sample tickers with basic quote data only (zero Pro metrics)."""
    cache_key = "base_public_preview_v1"
    cached = cache_get(cache_key, ttl_seconds=60)
    if cached:
        return cached

    rows: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=5) as ex:
        rows = list(ex.map(_fetch_base_sample_row, PUBLIC_SAMPLE_TICKERS))

    payload = {
        "tier": "base",
        "sample_limit": len(PUBLIC_SAMPLE_TICKERS),
        "notice": (
            "Public Base preview (5 sample tickers). Sign in for Pro access to full US & India screeners, "
            "Buffett-style quality layers, moat heuristics, and 3-statement DCF valuations."
        ),
        "last_updated": datetime.utcnow().isoformat() + "Z",
        "tickers": rows[:5],
    }
    cache_set(cache_key, payload)
    return payload
