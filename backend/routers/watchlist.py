"""Watchlist router"""
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from database import get_db, Watchlist, WatchlistItem
from providers import get_enriched_quote
from services.ticker_master import get_ticker_record, search_tickers
import concurrent.futures

router = APIRouter()


def _resolve_ticker_symbol(raw_input: str) -> str:
    """Resolve exact ticker OR company name (e.g. 'TESLA' -> 'TSLA', 'Apple' -> 'AAPL')."""
    sym = (raw_input or "").strip().upper()
    if not sym:
        return ""
    if get_ticker_record(sym):
        return sym
    q = get_enriched_quote(sym)
    if q and q.get("price") is not None:
        return sym
    hits = search_tickers(query=raw_input.strip(), market="ALL", limit=5)
    for h in hits:
        candidate = (h.get("symbol") or "").upper().strip()
        if candidate:
            return candidate
    return sym

class WatchlistCreate(BaseModel):
    name: str

class WatchlistRename(BaseModel):
    name: str

class TickerAdd(BaseModel):
    ticker: str

@router.get("/")
def list_watchlists(db: Session = Depends(get_db)):
    return db.query(Watchlist).all()

@router.post("/")
def create_watchlist(body: WatchlistCreate, db: Session = Depends(get_db)):
    wl = Watchlist(name=body.name)
    db.add(wl)
    db.commit()
    db.refresh(wl)
    return wl

@router.delete("/{wl_id}")
def delete_watchlist(wl_id: int, db: Session = Depends(get_db)):
    wl = db.query(Watchlist).filter(Watchlist.id == wl_id).first()
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    db.query(WatchlistItem).filter(WatchlistItem.watchlist_id == wl_id).delete()
    db.delete(wl)
    db.commit()
    return {"status": "deleted"}

@router.put("/{wl_id}")
def rename_watchlist(wl_id: int, body: WatchlistRename, db: Session = Depends(get_db)):
    wl = db.query(Watchlist).filter(Watchlist.id == wl_id).first()
    if not wl:
        raise HTTPException(status_code=404, detail="Not found")
    wl.name = body.name
    db.commit()
    return wl

@router.get("/{wl_id}/items")
def get_watchlist_items(wl_id: int, db: Session = Depends(get_db)):
    items = db.query(WatchlistItem).filter(WatchlistItem.watchlist_id == wl_id).order_by(WatchlistItem.sort_order).all()
    if not items:
        return []

    # Auto-resolve any legacy non-ticker entries (e.g. "TESLA" -> "TSLA")
    tickers = []
    seen = set()
    dirty = False
    for it in items:
        sym = it.ticker.strip().upper()
        if not get_ticker_record(sym):
            resolved = _resolve_ticker_symbol(sym)
            if resolved and resolved != sym:
                sym = resolved
                it.ticker = sym
                dirty = True
        if sym and sym not in seen:
            seen.add(sym)
            tickers.append(sym)
    if dirty:
        try:
            db.commit()
        except Exception:
            db.rollback()

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(get_enriched_quote, t): t for t in tickers}
        for f in concurrent.futures.as_completed(futures):
            orig = futures[f]
            try:
                r = f.result()
                if r and r.get("ticker"):
                    results[orig] = r
            except Exception:
                pass
    return [results.get(t, {"ticker": t}) for t in tickers]

@router.post("/{wl_id}/items")
def add_to_watchlist(wl_id: int, body: TickerAdd, db: Session = Depends(get_db)):
    wl = db.query(Watchlist).filter(Watchlist.id == wl_id).first()
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    sym = _resolve_ticker_symbol(body.ticker)
    if not sym:
        raise HTTPException(status_code=400, detail="Ticker symbol cannot be empty")
    q = get_enriched_quote(sym)
    if not q or q.get("price") is None:
        raise HTTPException(status_code=404, detail=f"No live market quote found for '{body.ticker.strip()}'. Pick a symbol from the search list.")
    existing = db.query(WatchlistItem).filter(
        WatchlistItem.watchlist_id == wl_id,
        WatchlistItem.ticker == sym
    ).first()
    if existing:
        return {"status": "already_exists", "ticker": sym}
    count = db.query(WatchlistItem).filter(WatchlistItem.watchlist_id == wl_id).count()
    item = WatchlistItem(watchlist_id=wl_id, ticker=sym, sort_order=count)
    db.add(item)
    db.commit()
    return {"status": "added", "ticker": sym}

@router.delete("/{wl_id}/items/{ticker}")
def remove_from_watchlist(wl_id: int, ticker: str, db: Session = Depends(get_db)):
    item = db.query(WatchlistItem).filter(
        WatchlistItem.watchlist_id == wl_id,
        WatchlistItem.ticker == ticker.strip().upper()
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    db.delete(item)
    db.commit()
    return {"status": "removed"}
