"""Watchlist router"""
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from database import get_db, Watchlist, WatchlistItem
from providers import get_providers
import concurrent.futures

router = APIRouter()
_finviz, _yf = get_providers()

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
    tickers = [i.ticker for i in items]
    if not tickers:
        return []
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(_finviz.get_quote, t): t for t in tickers}
        for f in concurrent.futures.as_completed(futures):
            r = f.result()
            if r and "ticker" in r:
                results[r["ticker"]] = r
    return [results.get(t, {"ticker": t}) for t in tickers]

@router.post("/{wl_id}/items")
def add_to_watchlist(wl_id: int, body: TickerAdd, db: Session = Depends(get_db)):
    wl = db.query(Watchlist).filter(Watchlist.id == wl_id).first()
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    existing = db.query(WatchlistItem).filter(
        WatchlistItem.watchlist_id == wl_id,
        WatchlistItem.ticker == body.ticker.upper()
    ).first()
    if existing:
        return {"status": "already_exists"}
    count = db.query(WatchlistItem).filter(WatchlistItem.watchlist_id == wl_id).count()
    item = WatchlistItem(watchlist_id=wl_id, ticker=body.ticker.upper(), sort_order=count)
    db.add(item)
    db.commit()
    return {"status": "added", "ticker": body.ticker.upper()}

@router.delete("/{wl_id}/items/{ticker}")
def remove_from_watchlist(wl_id: int, ticker: str, db: Session = Depends(get_db)):
    item = db.query(WatchlistItem).filter(
        WatchlistItem.watchlist_id == wl_id,
        WatchlistItem.ticker == ticker.upper()
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    db.delete(item)
    db.commit()
    return {"status": "removed"}
