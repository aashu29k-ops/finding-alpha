"""Screener router - filter stocks from universe"""
from fastapi import APIRouter, Query
from typing import Optional, List
from providers import get_enriched_quote
from services.ticker_master import search_tickers
import concurrent.futures
import re

router = APIRouter()

TICKER_LIKE_RE = re.compile(r"^[A-Za-z0-9.\-]{1,14}$")

PRESETS = {
    "sp500_top": ["AAPL","MSFT","NVDA","GOOGL","AMZN","META","TSLA","BRK-B","AVGO","JPM",
                  "LLY","V","UNH","XOM","MA","JNJ","COST","HD","PG","WMT","NFLX","BAC",
                  "ORCL","AMD","CRM","MRK","CVX","KO","ABBV","ACN","PEP","TMUS","TMO"],
    "tech": ["AAPL","MSFT","NVDA","AMD","INTC","QCOM","AVGO","ORCL","CRM","ADBE","NOW",
             "SNPS","CDNS","KLAC","LRCX","AMAT","MRVL","MU","ARM","PLTR","PANW"],
    "finance": ["JPM","BAC","GS","MS","WFC","C","BLK","SPGI","AXP","V","MA","PYPL","SQ"],
    "health": ["UNH","LLY","JNJ","ABBV","MRK","PFE","AMGN","GILD","TMO","MDT","SYK","REGN","ZTS"],
    "energy": ["XOM","CVX","COP","SLB","EOG","PXD","MPC","PSX","VLO","OXY","HAL","BKR"],
    "growth": ["NVDA","META","TSLA","AMZN","NFLX","PLTR","PANW","UBER","SHOP","COIN","SNOW"],
    "dividend": ["JNJ","KO","PEP","PG","MCD","T","VZ","IBM","XOM","CVX","MO","PM","O","ABBV"],
}

def _num(v):
    if v is None:
        return None
    try:
        return float(str(v).replace("%","").replace(",","").strip())
    except Exception:
        return None

@router.get("/presets")
def get_presets():
    return list(PRESETS.keys())

@router.get("/results")
def screener_results(
    preset: Optional[str] = Query(None),
    tickers: Optional[str] = Query(None, description="Comma-separated tickers"),
    search: Optional[str] = Query(None, description="Search by ticker symbol or company name"),
    sort_by: Optional[str] = Query("market_cap"),
    sort_dir: Optional[str] = Query("desc"),
    limit: int = Query(50, le=200),
    min_pe: Optional[float] = None,
    max_pe: Optional[float] = None,
    min_market_cap: Optional[float] = None,
    max_market_cap: Optional[float] = None,
    min_roe: Optional[float] = None,
    max_roe: Optional[float] = None,
    min_rsi: Optional[float] = None,
    max_rsi: Optional[float] = None,
    sector: Optional[str] = None,
):
    q = (search or "").strip()
    if q:
        if "," in q:
            universe = [t.strip().upper() for t in q.split(",") if t.strip()]
        else:
            hits = search_tickers(query=q, market="ALL", limit=20)
            universe = [h["symbol"] for h in hits if h.get("symbol")]
            q_up = q.upper()
            if TICKER_LIKE_RE.match(q_up) and q_up not in universe:
                universe.insert(0, q_up)
    elif tickers:
        universe = [t.strip().upper() for t in tickers.split(",") if t.strip()]
    elif preset and preset in PRESETS:
        universe = PRESETS[preset]
    else:
        universe = PRESETS["sp500_top"]

    universe = list(dict.fromkeys(universe))[:limit]

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(get_enriched_quote, t): t for t in universe}
        for f in concurrent.futures.as_completed(futures):
            try:
                r = f.result()
                if r and "error" not in r and r.get("price") is not None:
                    results.append(r)
            except Exception:
                pass

    if min_pe is not None:
        results = [s for s in results if _num(s.get("pe")) is not None and _num(s.get("pe")) >= min_pe]
    if max_pe is not None:
        results = [s for s in results if _num(s.get("pe")) is not None and _num(s.get("pe")) <= max_pe]
    if min_market_cap is not None:
        results = [s for s in results if _num(s.get("market_cap")) is not None and _num(s.get("market_cap")) >= min_market_cap]
    if max_market_cap is not None:
        results = [s for s in results if _num(s.get("market_cap")) is not None and _num(s.get("market_cap")) <= max_market_cap]
    if min_roe is not None:
        results = [s for s in results if _num(s.get("roe")) is not None and _num(s.get("roe")) >= min_roe]
    if max_roe is not None:
        results = [s for s in results if _num(s.get("roe")) is not None and _num(s.get("roe")) <= max_roe]
    if min_rsi is not None:
        results = [s for s in results if _num(s.get("rsi_14")) is not None and _num(s.get("rsi_14")) >= min_rsi]
    if max_rsi is not None:
        results = [s for s in results if _num(s.get("rsi_14")) is not None and _num(s.get("rsi_14")) <= max_rsi]
    if sector:
        results = [s for s in results if str(s.get("sector","")).lower() == sector.lower()]

    reverse = sort_dir.lower() != "asc"
    try:
        results.sort(key=lambda x: (_num(x.get(sort_by)) or 0), reverse=reverse)
    except Exception:
        pass

    return results[:limit]
