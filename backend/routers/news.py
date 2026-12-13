"""News router - Financial RSS feeds + Yahoo Finance + Phase 6 Market Brief"""
from fastapi import APIRouter, Query
from typing import Optional
import feedparser
from concurrent.futures import ThreadPoolExecutor, as_completed
from providers import cache_get, cache_set
from services.news_summary import (
    _clean_html,
    _parse_timestamp,
    _fetch_yfinance_ticker_news,
    _get_watchlist_and_screened_tickers,
    _get_ticker_company_map,
    _classify_relevance,
    classify_headline_category,
    analyze_headline_dimensions,
    get_market_news_brief,
)

router = APIRouter()

RSS_FEEDS = [
    ("WSJ Markets", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse"),
    ("CNBC Finance", "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    ("Reuters Business", "https://feeds.reuters.com/reuters/businessNews"),
    ("MarketWatch", "https://feeds.marketwatch.com/marketwatch/topstories/"),
    ("Seeking Alpha", "https://seekingalpha.com/feed.xml"),
    ("Investing.com", "https://www.investing.com/rss/news.rss"),
    ("Bloomberg", "https://feeds.bloomberg.com/markets/news.rss"),
    ("Financial Times", "https://www.ft.com/rss/home"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("NYT Business", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"),
]


def fetch_feed(name, url):
    try:
        feed = feedparser.parse(url)
        articles = []
        for entry in feed.entries[:15]:
            title = _clean_html(getattr(entry, "title", ""))
            link = getattr(entry, "link", "")
            if not title or not link:
                continue
            ts = _parse_timestamp(entry)
            articles.append({
                "source": name,
                "title": title,
                "url": link,
                "summary": _clean_html(getattr(entry, "summary", ""))[:300] if hasattr(entry, "summary") else "",
                "published": getattr(entry, "published", ""),
                "published_ts": ts,
            })
        return articles
    except Exception:
        return []


@router.get("/")
def get_news(
    ticker: Optional[str] = Query(None),
    limit: int = Query(100, le=300)
):
    if ticker:
        tk_u = ticker.upper().strip()
        items = _fetch_yfinance_ticker_news(tk_u, strict_headline_match=True)
        enriched = []
        for a in items[:limit]:
            cat, theme = classify_headline_category(a.get("title", ""), a.get("summary", ""))
            dims = analyze_headline_dimensions(a.get("title", ""), a.get("summary", ""), relevance_bucket=cat)
            enriched.append({**a, "category": cat, "category_theme": theme, **dims})
        return enriched

    cache_key = "global_news_v2"
    cached = cache_get(cache_key, ttl_seconds=300)
    if cached:
        return cached[:limit]

    all_articles = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(fetch_feed, name, url): name for name, url in RSS_FEEDS}
        for f in as_completed(futures):
            all_articles.extend(f.result())

    tracked_tickers, screen_tags = _get_watchlist_and_screened_tickers()
    company_map = _get_ticker_company_map(tracked_tickers)
    all_articles.sort(key=lambda x: x.get("published_ts", 0), reverse=True)
    enriched_articles = [
        _classify_relevance(a, tracked_tickers, screen_tags, company_map=company_map)
        for a in all_articles
    ]
    cache_set(cache_key, enriched_articles)
    return enriched_articles[:limit]


@router.get("/brief")
def get_executive_news_brief(
    timeframe: str = Query("daily", pattern="^(daily|weekly)$"),
    force_refresh: bool = Query(False),
):
    """
    Return the 'In a Nutshell' Daily (24h) or Weekly (7d) Market Brief +
    deduplicated, relevance-tagged headlines across RSS & Yahoo Finance.
    """
    return get_market_news_brief(timeframe=timeframe, force_refresh=force_refresh)
