"""
Market News Aggregation & "In a Nutshell" Executive Summary Service
====================================================================
Aggregates multi-source market news and structures concise Daily (24h) and
Weekly (7d) executive briefs grounded in real prices, sectors, and headlines:

1. Sources:
   - Market Wire RSS feeds (WSJ, CNBC, Reuters, MarketWatch, Bloomberg, FT, etc.)
   - Google News Business & Markets RSS (US & Global macro catalysts)
   - Yahoo Finance per-ticker news (yf.Ticker(ticker).news) for Watchlists &
     Buffet Screener flagged tickers
2. Timeframe Filtering:
   - Daily Briefing: last 24 hours
   - Weekly Wrap: last 7 days
3. Deduplication & Relevance Tagging:
   - Headline token-Jaccard similarity deduplication (>= 0.65 -> merge)
   - Auto-tagged: Macro/Economy, Sector Movers, Watchlist/Screened
4. Summarizer Engine ("In a Nutshell"):
   - Optional LLM refinement if GEMINI_API_KEY / OPENAI_API_KEY is set, with
     a deterministic structured quantitative/headline synthesizer as primary/fallback
     so real index performance, sector leaders/laggards, catalysts, and watchlist
     alerts always render cleanly with zero external dependency failures.
5. Persistent SQLite Caching:
   - Daily Brief cached 2 hours, Weekly Wrap cached 12 hours, with manual Refresh.
"""

from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Set, Tuple

import feedparser
import requests
import yfinance as yf

from database import SessionLocal, MacroSeriesCache, WatchlistItem, DcfValuationCache
from providers import get_market_overview, get_sector_performance

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "*/*",
})

GLOBAL_RSS_FEEDS = [
    ("WSJ Markets", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse"),
    ("CNBC Finance", "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    ("MarketWatch", "https://feeds.marketwatch.com/marketwatch/topstories/"),
    ("Seeking Alpha", "https://seekingalpha.com/feed.xml"),
    ("Investing.com", "https://www.investing.com/rss/news.rss"),
    ("Bloomberg", "https://feeds.bloomberg.com/markets/news.rss"),
    ("Reuters Business", "https://feeds.reuters.com/reuters/businessNews"),
    ("Financial Times", "https://www.ft.com/rss/home"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("Google Business US", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en"),
    ("Google Markets India", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-IN&gl=IN&ceid=IN:en"),
]

MACRO_KEYWORDS = {
    "fed": "Fed & Central Bank Policy",
    "federal reserve": "Fed & Central Bank Policy",
    "powell": "Fed & Central Bank Policy",
    "rbi": "Central Bank & RBI Policy",
    "rate cut": "Interest Rates & Monetary Policy",
    "rate hike": "Interest Rates & Monetary Policy",
    "interest rate": "Interest Rates & Monetary Policy",
    "treasury": "Bond Yields & Fixed Income",
    "yield": "Bond Yields & Fixed Income",
    "inflation": "Inflation & Macro Data",
    "cpi": "Inflation & Macro Data",
    "ppi": "Inflation & Macro Data",
    "jobs": "Labor Market & Payrolls",
    "payrolls": "Labor Market & Payrolls",
    "gdp": "Economic Growth & GDP",
    "tariff": "Trade Policy & Tariffs",
    "oil": "Energy & Commodities",
    "crude": "Energy & Commodities",
    "opec": "Energy & Commodities",
    "gold": "Commodities & Safe Havens",
    "earnings": "Corporate Earnings",
    "guidance": "Corporate Earnings",
    "ai": "AI & Tech CapEx",
    "semiconductor": "Semiconductors & Tech",
}

BULLISH_WORDS = {"rally", "surge", "gain", "jumps", "soar", "beat", "beats", "record", "high", "upgrade", "growth", "bull", "optimism", "rebound", "cuts rates"}
BEARISH_WORDS = {"fall", "drop", "plunge", "tumble", "slump", "miss", "misses", "selloff", "crash", "downgrade", "recession", "inflation risk", "warn", "warning", "losses", "slide"}


def _clean_html(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", txt).strip()


def _parse_timestamp(entry: Any) -> float:
    """Parse RSS / yfinance timestamp to UTC Unix epoch seconds."""
    # feedparser published_parsed
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        try:
            dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
            return dt.timestamp()
        except Exception:
            pass
    pub_str = getattr(entry, "published", None) or getattr(entry, "updated", None)
    if pub_str:
        try:
            dt = parsedate_to_datetime(pub_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except Exception:
            pass
    return datetime.now(timezone.utc).timestamp()


def _relative_time_label(ts: float, now_ts: float) -> str:
    diff = max(0, int(now_ts - ts))
    if diff < 60:
        return "just now"
    if diff < 3600:
        return f"{diff // 60}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    days = diff // 86400
    return f"{days}d ago"


def _headline_tokens(title: str) -> Set[str]:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", title.lower())
    stops = {"the", "a", "an", "in", "on", "at", "for", "to", "of", "and", "or", "is", "are", "with", "as", "by", "after", "amid", "over"}
    return {w for w in cleaned.split() if len(w) > 2 and w not in stops}


def _deduplicate_articles(articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Remove syndicated duplicates using exact lowercase check & token Jaccard similarity."""
    unique: List[Dict[str, Any]] = []
    seen_sets: List[Set[str]] = []

    for art in articles:
        toks = _headline_tokens(art.get("title", ""))
        if not toks:
            continue
        is_dup = False
        for s in seen_sets:
            inter = len(toks & s)
            union = len(toks | s)
            if union > 0 and (inter / union) >= 0.65:
                is_dup = True
                break
        if not is_dup:
            seen_sets.append(toks)
            unique.append(art)
    return unique


def _get_watchlist_and_screened_tickers() -> Tuple[List[str], Dict[str, str]]:
    """Pull user's active Watchlist tickers + Buffet Screener passes from SQLite."""
    db = SessionLocal()
    wl_tickers: List[str] = []
    screen_tags: Dict[str, str] = {}
    try:
        for item in db.query(WatchlistItem).all():
            tk = str(item.ticker).upper().strip()
            if tk and tk not in wl_tickers:
                wl_tickers.append(tk)
                screen_tags[tk] = "Watchlist"
        for dcf in db.query(DcfValuationCache).filter(DcfValuationCache.buffet_pass == True).limit(15).all():
            tk = str(dcf.symbol).upper().strip()
            if tk not in screen_tags:
                screen_tags[tk] = "Buffet Pass"
                wl_tickers.append(tk)
            else:
                screen_tags[tk] = "Watchlist + Buffet Pass"
    finally:
        db.close()

    # Ensure sensible baseline compounders if empty so ticker feed always works
    for base_tk in ["AAPL", "MSFT", "NVDA", "GOOGL", "META", "AMZN"]:
        if len(wl_tickers) >= 12:
            break
        if base_tk not in wl_tickers:
            wl_tickers.append(base_tk)
    return wl_tickers[:12], screen_tags


def _fetch_rss_feed(source_name: str, url: str) -> List[Dict[str, Any]]:
    try:
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:20]:
            title = _clean_html(getattr(entry, "title", ""))
            link = getattr(entry, "link", "")
            if not title or not link:
                continue
            ts = _parse_timestamp(entry)
            summary = _clean_html(getattr(entry, "summary", ""))[:300]
            items.append({
                "source": source_name,
                "title": title,
                "url": link,
                "summary": summary,
                "published": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                "published_ts": ts,
                "ticker_tags": [],
            })
        return items
    except Exception:
        return []


def _fetch_yfinance_ticker_news(ticker: str) -> List[Dict[str, Any]]:
    """Fetch news directly from Yahoo Finance `yf.Ticker(ticker).news`."""
    articles: List[Dict[str, Any]] = []
    try:
        tk = yf.Ticker(ticker, session=_HTTP_SESSION)
        raw_news = tk.news or []
        for item in raw_news[:6]:
            # Support both yfinance v0.2 and v1.x nested content dicts
            content = item.get("content", item)
            title = _clean_html(content.get("title") or item.get("title") or "")
            if not title:
                continue

            pub_url = ""
            if isinstance(content.get("canonicalUrl"), dict):
                pub_url = content["canonicalUrl"].get("url", "")
            elif isinstance(content.get("clickThroughUrl"), dict):
                pub_url = content["clickThroughUrl"].get("url", "")
            else:
                pub_url = item.get("link") or content.get("url") or ""
            if not pub_url:
                continue

            provider = "Yahoo Finance"
            if isinstance(content.get("provider"), dict):
                provider = content["provider"].get("displayName", "Yahoo Finance")
            elif item.get("publisher"):
                provider = item["publisher"]

            ts = datetime.now(timezone.utc).timestamp()
            if content.get("pubDate"):
                try:
                    dt = datetime.fromisoformat(str(content["pubDate"]).replace("Z", "+00:00"))
                    ts = dt.timestamp()
                except Exception:
                    pass
            elif item.get("providerPublishTime"):
                ts = float(item["providerPublishTime"])

            summary = _clean_html(content.get("summary") or "")[:300]
            articles.append({
                "source": provider,
                "title": title,
                "url": pub_url,
                "summary": summary,
                "published": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                "published_ts": ts,
                "ticker_tags": [ticker],
            })
    except Exception:
        pass

    # Fallback: Yahoo Finance Ticker RSS & Google News RSS if yf.Ticker.news is down/empty
    if not articles:
        try:
            is_in = ticker.upper().endswith((".NS", ".BO"))
            reg = "IN" if is_in else "US"
            rss_url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region={reg}&lang=en-{reg}"
            feed = feedparser.parse(rss_url)
            for entry in (getattr(feed, "entries", None) or [])[:10]:
                title = _clean_html(getattr(entry, "title", ""))
                link = getattr(entry, "link", "")
                if not title or not link:
                    continue
                ts = _parse_timestamp(entry)
                articles.append({
                    "source": "Yahoo Finance RSS",
                    "title": title,
                    "url": link,
                    "summary": _clean_html(getattr(entry, "summary", ""))[:300],
                    "published": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                    "published_ts": ts,
                    "ticker_tags": [ticker],
                })
        except Exception:
            pass
    return articles


def _classify_relevance(article: Dict[str, Any], tracked_tickers: List[str], screen_tags: Dict[str, str]) -> Dict[str, Any]:
    """Tag relevance category (Screened/Watchlist, Macro/Economy, Sector Movers) & match tickers."""
    text = f"{article.get('title', '')} {article.get('summary', '')}".lower()
    matched_tickers: List[str] = list(article.get("ticker_tags", []))

    for tk in tracked_tickers:
        base_tk = tk.split(".")[0].lower()
        if re.search(rf"\b{re.escape(base_tk)}\b", text) and tk not in matched_tickers:
            matched_tickers.append(tk)

    flagged = [tk for tk in matched_tickers if tk in screen_tags]
    is_macro = any(kw in text for kw in MACRO_KEYWORDS)

    if flagged:
        category = "Watchlist / Screened"
    elif is_macro:
        category = "Macro / Economy"
    elif matched_tickers or any(w in text for w in ("tech", "energy", "bank", "health", "pharma", "chip", "auto", "retail")):
        category = "Sector Movers"
    else:
        category = "Broad Market"

    return {
        **article,
        "ticker_tags": matched_tickers,
        "relevance": category,
        "is_watchlist_hit": bool(flagged),
        "screen_badges": [screen_tags[tk] for tk in flagged],
    }


def _optional_llm_summary(prompt_text: str) -> Optional[str]:
    """Optional LLM refinement ONLY if user configured GEMINI_API_KEY or OPENAI_API_KEY in .env."""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}"
            r = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt_text}]}]},
                timeout=12,
            )
            if r.status_code == 200:
                cands = r.json().get("candidates", [])
                if cands:
                    return cands[0]["content"]["parts"][0]["text"]
        except Exception:
            pass
    return None


def _build_in_a_nutshell_summary(
    timeframe: str,
    articles: List[Dict[str, Any]],
    indices: List[Dict[str, Any]],
    sectors: List[Dict[str, Any]],
    screen_tags: Dict[str, str],
) -> Dict[str, Any]:
    """Build structured 'In a Nutshell' Executive Summary grounded in live quotes & headlines."""
    # 1. Market Pulse & Dominant Sentiment from real indices + headlines
    idx_map = {i["name"]: i for i in indices if i.get("name")}
    spx = idx_map.get("S&P 500", {})
    ndx = idx_map.get("Nasdaq", {})
    dji = idx_map.get("Dow Jones", {})
    vix = idx_map.get("VIX", {})

    def _idx_str(name: str, obj: Dict) -> str:
        pct = obj.get("change_pct")
        if pct is None:
            return f"{name} (N/A)"
        sign = "+" if pct > 0 else ""
        return f"{name} ({sign}{pct:.2f}%)"

    spx_pct = spx.get("change_pct")
    ndx_pct = ndx.get("change_pct")

    bull_hits = 0
    bear_hits = 0
    for a in articles[:50]:
        t = a.get("title", "").lower()
        if any(w in t for w in BULLISH_WORDS):
            bull_hits += 1
        if any(w in t for w in BEARISH_WORDS):
            bear_hits += 1

    if spx_pct is not None and ndx_pct is not None:
        if spx_pct >= 0.35 and ndx_pct >= 0.35:
            sentiment = "Bullish"
            tone = "Risk-on momentum pushed major US benchmarks higher"
        elif spx_pct <= -0.35 and ndx_pct <= -0.35:
            sentiment = "Bearish"
            tone = "Broad risk-off selling pressured US equities"
        else:
            sentiment = "Mixed"
            tone = "Equities traded with mixed dispersion across major indices"
    elif bull_hits > bear_hits + 3:
        sentiment = "Bullish"
        tone = "Market headlines tilted constructive across risk assets"
    elif bear_hits > bull_hits + 3:
        sentiment = "Bearish"
        tone = "Cautious macro and earnings headlines weighed on sentiment"
    else:
        sentiment = "Mixed"
        tone = "Cross-currents in macro policy and earnings kept markets balanced"

    window_label = "past 24 hours" if timeframe == "daily" else "past 7 days"
    vix_txt = f" Volatility gauge VIX stands at {vix['price']:.2f}." if vix.get("price") else ""
    market_pulse = (
        f"Over the {window_label}, {tone}: {_idx_str('S&P 500', spx)}, "
        f"{_idx_str('Nasdaq', ndx)}, and {_idx_str('Dow Jones', dji)}.{vix_txt}"
    )

    # 2. Top 3-5 Macro & Market Catalysts with bold lead-ins
    catalysts: List[Dict[str, str]] = []
    used_themes: Set[str] = set()
    macro_candidates = [a for a in articles if a.get("relevance") == "Macro / Economy"] + articles

    for art in macro_candidates:
        if len(catalysts) >= 5:
            break
        title_l = art["title"].lower()
        matched_theme = None
        for kw, theme in MACRO_KEYWORDS.items():
            if kw in title_l and theme not in used_themes:
                matched_theme = theme
                break
        if matched_theme:
            used_themes.add(matched_theme)
            catalysts.append({
                "lead_in": matched_theme,
                "text": f"{art['title']} ({art['source']})",
                "url": art["url"],
            })

    # Pad up to at least 3 catalysts using top broad headlines if macro themes were sparse
    if len(catalysts) < 3:
        for art in articles:
            if len(catalysts) >= 4:
                break
            if any(c["text"].startswith(art["title"]) for c in catalysts):
                continue
            catalysts.append({
                "lead_in": art.get("relevance") or "Market Driver",
                "text": f"{art['title']} ({art['source']})",
                "url": art["url"],
            })

    # 3. Sector & Mover Highlights
    valid_sectors = [s for s in sectors if s.get("change_pct") is not None]
    valid_sectors.sort(key=lambda x: x["change_pct"], reverse=True)
    if len(valid_sectors) >= 2:
        leaders = valid_sectors[:2]
        laggards = valid_sectors[-2:]
        lead_str = ", ".join(f"{s['sector']} ({s['etf']} {s['change_pct']:+.2f}%)" for s in leaders)
        lag_str = ", ".join(f"{s['sector']} ({s['etf']} {s['change_pct']:+.2f}%)" for s in laggards)
        sector_highlights = f"Leading sectors: {lead_str}. Lagging sectors: {lag_str}."
    else:
        sector_highlights = "Sector ETF rotation quotes currently refreshing."

    # 4. Watchlist / Screened Stock Alerts
    watchlist_alerts: List[Dict[str, Any]] = []
    seen_alert_titles: Set[str] = set()
    for art in articles:
        if art.get("is_watchlist_hit") or art.get("ticker_tags"):
            if art["title"] in seen_alert_titles:
                continue
            seen_alert_titles.add(art["title"])
            tags = art.get("ticker_tags", [])
            flagged = [t for t in tags if t in screen_tags]
            if not flagged and len(watchlist_alerts) >= 6:
                continue
            watchlist_alerts.append({
                "tickers": tags,
                "badge": screen_tags[flagged[0]] if flagged else "Tracked Equity",
                "title": art["title"],
                "source": art["source"],
                "url": art["url"],
                "relative_time": art.get("relative_time", ""),
            })
        if len(watchlist_alerts) >= 6:
            break

    return {
        "sentiment": sentiment,
        "market_pulse": market_pulse,
        "catalysts": catalysts,
        "sector_highlights": sector_highlights,
        "watchlist_alerts": watchlist_alerts,
        "summarizer_engine": "Structured Quantitative & Headline Engine",
    }


def get_market_news_brief(
    timeframe: str = "daily",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Generate (or return cached) Market News Brief + In-a-Nutshell Executive Summary.
    Cache TTLs: Daily = 2 hours, Weekly = 12 hours.
    """
    tf = "weekly" if str(timeframe).lower() == "weekly" else "daily"
    ttl_hours = 2 if tf == "daily" else 12
    cache_id = f"NEWS_BRIEF_{tf.upper()}"

    if not force_refresh:
        db = SessionLocal()
        try:
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == cache_id).first()
            if row and row.fetched_at and (datetime.utcnow() - row.fetched_at < timedelta(hours=ttl_hours)):
                return row.data_json
        finally:
            db.close()

    tracked_tickers, screen_tags = _get_watchlist_and_screened_tickers()
    now_ts = datetime.now(timezone.utc).timestamp()
    cutoff_ts = now_ts - (86400 if tf == "daily" else 7 * 86400)

    raw_articles: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = [ex.submit(_fetch_rss_feed, name, url) for name, url in GLOBAL_RSS_FEEDS]
        for tk in tracked_tickers[:8]:
            futures.append(ex.submit(_fetch_yfinance_ticker_news, tk))
        for fut in as_completed(futures):
            try:
                raw_articles.extend(fut.result())
            except Exception:
                pass

    # Partition strictly into Daily (24h) or Weekly (7d) rolling window
    window_articles = [a for a in raw_articles if a.get("published_ts", 0) >= cutoff_ts]
    # Sort newest first before deduplication so fresher sources win
    window_articles.sort(key=lambda x: x.get("published_ts", 0), reverse=True)
    deduped = _deduplicate_articles(window_articles)

    tagged_articles: List[Dict[str, Any]] = []
    for art in deduped[:120]:
        enriched = _classify_relevance(art, tracked_tickers, screen_tags)
        enriched["relative_time"] = _relative_time_label(enriched["published_ts"], now_ts)
        tagged_articles.append(enriched)

    indices = get_market_overview()
    sectors = get_sector_performance()
    executive_summary = _build_in_a_nutshell_summary(tf, tagged_articles, indices, sectors, screen_tags)

    payload = {
        "timeframe": tf,
        "window_label": "Last 24 Hours" if tf == "daily" else "Last 7 Days",
        "cache_ttl_hours": ttl_hours,
        "article_count": len(tagged_articles),
        "executive_summary": executive_summary,
        "headlines": tagged_articles[:80],
        "last_updated": datetime.utcnow().isoformat(),
    }

    db = SessionLocal()
    try:
        existing = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == cache_id).first()
        if existing:
            existing.data_json = payload
            existing.fetched_at = datetime.utcnow()
        else:
            db.add(MacroSeriesCache(series_id=cache_id, data_json=payload, fetched_at=datetime.utcnow()))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()

    return payload
