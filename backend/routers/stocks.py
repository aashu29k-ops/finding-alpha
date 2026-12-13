"""Stock detail router (US + International / NSE / BSE support)"""
from fastapi import APIRouter, HTTPException, Query
from providers import get_providers
from services.news_summary import (
    _fetch_yfinance_ticker_news,
    classify_headline_category,
    analyze_headline_dimensions,
)

router = APIRouter()
_finviz, _yf = get_providers()


def _is_non_us(ticker: str) -> bool:
    return ticker.upper().strip().endswith((".NS", ".BO", ".L", ".TO", ".AX", ".HK"))


@router.get("/{ticker}/quote")
def get_quote(ticker: str):
    t = ticker.upper().strip()
    if _is_non_us(t):
        return _yf.get_fundamentals(t)
    fv = _finviz.get_quote(t)
    yf_q = _yf.get_fundamentals(t)
    merged = {**yf_q, **{k: v for k, v in (fv or {}).items() if v is not None and v != "-"}}
    return merged


@router.get("/{ticker}/fundamentals")
def get_fundamentals(ticker: str):
    t = ticker.upper().strip()
    if _is_non_us(t):
        return _yf.get_fundamentals(t)
    fv = _finviz.get_fundamentals(t)
    yf = _yf.get_fundamentals(t)
    merged = {**yf, **{k: v for k, v in (fv or {}).items() if v is not None and v != "-"}}
    return merged


@router.get("/{ticker}/history")
def get_history(
    ticker: str,
    period: str = Query("1y", description="1d,5d,1mo,3mo,6mo,1y,2y,5y,10y,ytd,max"),
    interval: str = Query("1d", description="1m,2m,5m,15m,30m,60m,90m,1h,1d,5d,1wk,1mo,3mo"),
):
    t = ticker.upper().strip()
    df = _yf.get_price_history(t, period=period, interval=interval)
    if df.empty:
        raise HTTPException(status_code=404, detail="No price data found")
    if "Close" in df.columns:
        df = df.dropna(subset=["Close"])
    if df.empty:
        raise HTTPException(status_code=404, detail="No price data found")
    df = df.reset_index()
    df.columns = [str(c) for c in df.columns]
    if "Date" in df.columns:
        df["Date"] = df["Date"].astype(str)
    elif "Datetime" in df.columns:
        df["Datetime"] = df["Datetime"].astype(str)
        df.rename(columns={"Datetime": "Date"}, inplace=True)
    return df.where(df.notna(), None).to_dict(orient="records")


@router.get("/{ticker}/financials")
def get_financials(ticker: str):
    return _yf.get_financials(ticker.upper().strip())


@router.get("/{ticker}/news")
def get_news(ticker: str):
    t = ticker.upper().strip()
    yf_articles = _fetch_yfinance_ticker_news(t, strict_headline_match=True)
    out = []
    for a in yf_articles:
        title = a.get("title") or ""
        summary = a.get("summary") or ""
        cat, theme = classify_headline_category(title, summary)
        dims = analyze_headline_dimensions(title, summary, relevance_bucket=cat)
        out.append({
            "title": title,
            "url": a.get("url"),
            "source": a.get("source") or "Yahoo Finance",
            "date": (a.get("published") or "")[:16].replace("T", " "),
            "published": a.get("published"),
            "summary": summary,
            "ticker_tags": a.get("ticker_tags") or [t],
            "category": cat,
            "category_theme": theme,
            **dims,
        })
    return out


@router.get("/{ticker}/insider")
def get_insider(ticker: str):
    t = ticker.upper().strip()
    if _is_non_us(t):
        return []
    return _finviz.get_insider(t)
