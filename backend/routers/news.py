"""News router - RSS feeds + finviz news + In-a-Nutshell Market Brief"""
from fastapi import APIRouter, Query
from typing import Optional
import feedparser
from concurrent.futures import ThreadPoolExecutor, as_completed
from providers import cache_get, cache_set
from datetime import datetime
from services.news_summary import get_market_news_brief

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
    ("Al Jazeera Business", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("Politico", "https://www.politico.com/rss/politics08.xml"),
]


def fetch_feed(name, url):
    try:
        feed = feedparser.parse(url)
        articles = []
        for entry in feed.entries[:15]:
            articles.append({
                "source": name,
                "title": getattr(entry, "title", ""),
                "url": getattr(entry, "link", ""),
                "summary": getattr(entry, "summary", "")[:300] if hasattr(entry, "summary") else "",
                "published": getattr(entry, "published", ""),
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
        from providers import get_providers
        fv, _ = get_providers()
        return fv.get_news(ticker.upper())[:limit]

    cache_key = "global_news"
    cached = cache_get(cache_key, ttl_seconds=300)
    if cached:
        return cached[:limit]

    all_articles = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(fetch_feed, name, url): name for name, url in RSS_FEEDS}
        for f in as_completed(futures):
            all_articles.extend(f.result())

    # Sort by published date descending (best effort)
    all_articles.sort(key=lambda x: x.get("published", ""), reverse=True)
    cache_set(cache_key, all_articles)
    return all_articles[:limit]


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
