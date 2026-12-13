"""
Market News Aggregation & "In a Nutshell" Executive Summary Service
====================================================================
Aggregates multi-source financial RSS + Yahoo Finance news and structures Daily (24h)
and Weekly (7d) executive briefs with strict Phase 6 provenance and separation:

1. Strict Ticker-to-Headline Matching:
   - Attaches a ticker tag ONLY when the ticker symbol or official/common company name
     explicitly appears in the headline itself (never from unrelated body/feed context).
2. Strict Content-Matched Categorization:
   - Word-bounded, case-aware financial/macro regexes prevent substring false positives
     (e.g., "Serbia" != "RBI", "said" != "AI") and separate non-financial geopolitical
     incidents (e.g., arms factory explosions) into "Geopolitical / General".
3. Explicit Separation of Dimensions:
   - News Sentiment (descriptive headline tone only; NOT an investment signal)
   - Fundamental Impact (direct corporate disclosure vs macro/indirect vs commentary)
   - Market Reaction (observed index/stock price move)
4. Persistent SQLite Caching:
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

from database import SessionLocal, MacroSeriesCache, WatchlistItem, DcfValuationCache, TickerMaster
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

# Tickers that collide with common English words or macro acronyms in bare headline text.
# For these, require explicit $TICKER / (TICKER) / EXCHANGE:TICKER OR full company name match.
_AMBIGUOUS_TICKER_WORDS: Set[str] = {
    "AI", "ALL", "AM", "AN", "ARE", "AS", "AT", "BE", "BIG", "BIT", "BUY", "BY",
    "CAN", "CAR", "CAT", "CEO", "CFO", "COO", "CPI", "CTO", "DAY", "DO", "DOW",
    "ECB", "EPS", "ESG", "ETF", "EU", "FED", "FOR", "GDP", "GET", "GO", "HAS",
    "HE", "HER", "HIS", "HOW", "IN", "INC", "IPO", "IS", "IT", "ITS", "JOB",
    "KEY", "LAW", "LOW", "MAN", "MAX", "MAY", "ME", "MEN", "MY", "NET", "NEW",
    "NO", "NOT", "NOW", "OF", "OFF", "OIL", "OLD", "ON", "ONE", "OR", "OUR",
    "OUT", "PAY", "PCE", "PE", "PM", "PPI", "PRO", "RUN", "SAY", "SEC", "SEE",
    "SHE", "SO", "TAX", "THE", "TO", "TOP", "TWO", "UK", "UP", "US", "USA",
    "USD", "WAR", "WAY", "WE", "WHO", "WHY", "WIN", "YOU",
}

_COMMON_COMPANY_ALIASES: Dict[str, Tuple[List[str], List[str]]] = {
    "NVDA": (["nvidia"], ["NVDA"]),
    "AAPL": (["apple"], ["AAPL"]),
    "MSFT": (["microsoft"], ["MSFT"]),
    "GOOGL": (["alphabet", "google"], ["GOOGL", "GOOG"]),
    "GOOG": (["alphabet", "google"], ["GOOG", "GOOGL"]),
    "META": (["meta platforms", "facebook", "instagram", "whatsapp"], ["META"]),
    "AMZN": (["amazon"], ["AMZN"]),
    "TSLA": (["tesla"], ["TSLA"]),
    "BRK-B": (["berkshire hathaway", "berkshire"], ["BRK.B", "BRK-B"]),
    "BRK.B": (["berkshire hathaway", "berkshire"], ["BRK.B", "BRK-B"]),
    "JPM": (["jpmorgan", "jp morgan", "jpmorgan chase"], ["JPM"]),
    "AVGO": (["broadcom"], ["AVGO"]),
    "AMD": (["advanced micro devices"], ["AMD"]),
    "INTC": (["intel"], ["INTC"]),
    "NFLX": (["netflix"], ["NFLX"]),
    "ORCL": (["oracle"], ["ORCL"]),
    "CRM": (["salesforce"], ["CRM"]),
    "TCS.NS": (["tata consultancy", "tata consultancy services"], ["TCS"]),
    "TCS.BO": (["tata consultancy", "tata consultancy services"], ["TCS"]),
    "RELIANCE.NS": (["reliance industries", "reliance retail", "jio"], ["RELIANCE"]),
    "RELIANCE.BO": (["reliance industries", "reliance retail", "jio"], ["RELIANCE"]),
    "INFY.NS": (["infosys"], ["INFY"]),
    "INFY.BO": (["infosys"], ["INFY"]),
    "HDFCBANK.NS": (["hdfc bank"], ["HDFCBANK"]),
    "ICICIBANK.NS": (["icici bank"], ["ICICIBANK"]),
    "SBIN.NS": (["state bank of india"], ["SBI", "SBIN"]),
    "BHARTIARTL.NS": (["bharti airtel", "airtel"], ["BHARTIARTL"]),
    "ITC.NS": (["itc ltd", "itc limited"], ["ITC"]),
    "LT.NS": (["larsen & toubro", "larsen and toubro"], ["L&T"]),
    "HINDUNILVR.NS": (["hindustan unilever"], ["HUL", "HINDUNILVR"]),
}

_LEGAL_SUFFIX_RE = re.compile(
    r"\b(?:incorporated|inc|corporation|corp|limited|ltd|plc|public limited company|"
    r"company|co|holdings|holding|group|class\s+[a-c]|common stock|ordinary shares|"
    r"n\.v\.|s\.a\.|ag|se|lp|llc)\b\.?",
    re.IGNORECASE,
)

_GENERIC_FIRST_WORDS: Set[str] = {
    "american", "united", "national", "global", "general", "first", "indian",
    "state", "bank", "royal", "pacific", "central", "standard", "western",
    "eastern", "northern", "southern", "china", "international", "financial",
    "capital", "digital", "energy", "health", "metro", "premier", "advanced",
}

# Non-financial geopolitical / kinetic incident guard
_GEOPOLITICAL_INCIDENT_RE = re.compile(
    r"\b(?:explosion|blast|arms factory|weapons factory|munitions|airstrike|airstrikes|"
    r"missile strike|bombing|casualties|troops|soldiers|shootout|homicide|murder|"
    r"earthquake|wildfire|hurricane|flooding|hostage|ceasefire|artillery|drone attack)\b",
    re.IGNORECASE,
)

# Financial/market transmission terms that allow a geopolitical headline to qualify as Macro
_MARKET_TRANSMISSION_RE = re.compile(
    r"\b(?:crude oil|oil prices?|brent|wti|defense stocks?|stocks?|shares|equities|"
    r"equity markets?|wall street|s&p\s*500|nasdaq|nifty|sensex|inflation|treasury|"
    r"bond yields?|central bank|federal reserve|gold prices?|supply chain|shipping|"
    r"sanctions|tariffs?|opec)\b",
    re.IGNORECASE,
)

# Strict content-matched financial/macro category rules:
# (theme_label, relevance_bucket, compiled_regex)
_CATEGORY_RULES: List[Tuple[str, str, re.Pattern[str]]] = [
    (
        "Fed & Central Bank Policy",
        "Macro / Economy",
        re.compile(
            r"(?:\b(?:federal reserve|the fed|fed chair|fed officials?|fed minutes|fed governor|"
            r"fomc|jerome powell|european central bank|bank of england|bank of japan|"
            r"central banks?|monetary policy|reserve bank of india|rate-setting|mpc)\b"
            r"|(?-i:\b(?:ECB|BOJ|BOE|RBI)\b)(?=.*\b(?:policy|rate|rates|repo|governor|rupee|inflation|liquidity|bank|hike|cut|hold)\b))",
            re.IGNORECASE,
        ),
    ),
    (
        "Interest Rates & Bond Yields",
        "Macro / Economy",
        re.compile(
            r"\b(?:rate cut|rate cuts|rate hike|rate hikes|interest rates?|policy rate|"
            r"treasury yields?|10-year yield|2-year yield|bond yields?|sovereign yields?|g-sec|borrowing costs?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Inflation & Macro Data",
        "Macro / Economy",
        re.compile(
            r"(?:\b(?:inflation|deflation|disinflation|core cpi|consumer price index|"
            r"producer price index|core pce|pce price|wholesale inflation)\b"
            r"|(?-i:\b(?:CPI|PPI|PCE)\b))",
            re.IGNORECASE,
        ),
    ),
    (
        "Labor Market & Payrolls",
        "Macro / Economy",
        re.compile(
            r"\b(?:nonfarm payrolls?|payrolls?|unemployment rate|jobless claims|"
            r"jobs report|labor market|wage growth|hiring slowdown)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Economic Growth & GDP",
        "Macro / Economy",
        re.compile(
            r"(?:\b(?:gdp growth|economic growth|recession|soft landing|hard landing|"
            r"retail sales|manufacturing pmi|services pmi|industrial production|fiscal deficit)\b"
            r"|(?-i:\bGDP\b))",
            re.IGNORECASE,
        ),
    ),
    (
        "Trade Policy & Tariffs",
        "Macro / Economy",
        re.compile(
            r"\b(?:tariffs?|trade war|trade deal|trade deficit|import duties|"
            r"export controls?|export curbs?|customs duties)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Energy & Commodities",
        "Macro / Economy",
        re.compile(
            r"\b(?:crude oil|brent crude|wti crude|oil prices?|oil futures|opec\+?|"
            r"natural gas|gold prices?|spot gold|copper prices?|silver prices?|commodities)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Corporate Earnings & Guidance",
        "Sector Movers",
        re.compile(
            r"\b(?:quarterly earnings|earnings beat|earnings miss|eps beat|eps miss|"
            r"revenue guidance|raises guidance|cuts guidance|profit warning|quarterly results|"
            r"q[1-4]\s+(?:earnings|results|revenue|profit|sales)|fiscal\s+q[1-4]|earnings report)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "AI & Semiconductors",
        "Sector Movers",
        re.compile(
            r"(?:\b(?:artificial intelligence|generative ai|semiconductors?|chipmakers?|gpu|foundry|data centers?)\b"
            r"|(?-i:\bAI\b)(?=.*\b(?:chips?|servers?|capex|data centers?|spending|models?|infrastructure|stocks?|revenue|demand|boom)\b))",
            re.IGNORECASE,
        ),
    ),
    (
        "Sector Movers",
        "Sector Movers",
        re.compile(
            r"\b(?:bank stocks?|big tech|tech stocks?|pharma|biotech|healthcare stocks?|"
            r"automakers?|ev sales|retailers?|energy stocks?|chip stocks?|cloud computing|software stocks?)\b",
            re.IGNORECASE,
        ),
    ),
]

# Separated Dimension 1: Headline Tone (NOT an investment signal)
_TONE_POS_RE = re.compile(
    r"\b(?:rally|rallies|surge|surges|surged|gain|gains|jump|jumps|jumped|soar|soars|soared|"
    r"beat|beats|outperform|outperforms|upgrade|upgrades|upgraded|record high|optimism|rebound|rebounds|raises guidance|tops estimates)\b",
    re.IGNORECASE,
)
_TONE_NEG_RE = re.compile(
    r"\b(?:fall|falls|fell|drop|drops|dropped|plunge|plunges|plunged|tumble|tumbles|tumbled|"
    r"slump|slumps|slumped|miss|misses|missed|selloff|sell-off|crash|crashes|downgrade|downgrades|downgraded|"
    r"recession|warn|warns|warning|losses|slide|slides|cuts guidance|probe|investigation|lawsuit)\b",
    re.IGNORECASE,
)

# Separated Dimension 2: Fundamental Impact
_DIRECT_FUNDAMENTAL_RE = re.compile(
    r"\b(?:earnings|revenue|eps|guidance|forecast|outlook|margin|operating income|cash flow|"
    r"dividend|buyback|repurchase|acquisition|merger|takeover|spin-off|spinoff|"
    r"capex|capital expenditure|contract|order book|fda approval|patent|recall|"
    r"antitrust|sec probe|regulatory fine|penalty|credit rating|bankruptcy|debt offering|bond sale)\b",
    re.IGNORECASE,
)

# Separated Dimension 3: Explicit Market Reaction in headline
_MKT_UP_RE = re.compile(
    r"\b(?:shares|stock|stocks|s&p\s*500|nasdaq|dow|nifty|sensex|futures|equities)\s+(?:rise|rises|rose|rally|rallies|jump|jumps|surge|surges|climb|climbs|gain|gains|advance|rebound)|"
    r"\b(?:up|higher)\s+\d+(?:\.\d+)?%",
    re.IGNORECASE,
)
_MKT_DOWN_RE = re.compile(
    r"\b(?:shares|stock|stocks|s&p\s*500|nasdaq|dow|nifty|sensex|futures|equities)\s+(?:fall|falls|fell|drop|drops|dropped|slide|slides|slip|slips|tumble|tumbles|plunge|plunges|sink|sinks|sell off|retreat)|"
    r"\b(?:down|lower)\s+\d+(?:\.\d+)?%",
    re.IGNORECASE,
)
_MKT_MIXED_RE = re.compile(
    r"\b(?:shares|stock|stocks|markets|futures)\s+(?:little changed|mixed|flat|steady|muted|pause)\b",
    re.IGNORECASE,
)


def _clean_html(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", txt).strip()


def _parse_timestamp(entry: Any) -> float:
    """Parse RSS / yfinance timestamp to UTC Unix epoch seconds."""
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
    """Remove syndicated duplicates using exact token Jaccard similarity."""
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


def _get_ticker_company_map(tickers: List[str]) -> Dict[str, str]:
    """Lookup company names from TickerMaster for strict headline matching."""
    out: Dict[str, str] = {}
    clean_tks = [str(t).upper().strip() for t in tickers if t]
    if not clean_tks:
        return out
    db = SessionLocal()
    try:
        rows = db.query(TickerMaster).filter(TickerMaster.symbol.in_(clean_tks)).all()
        for r in rows:
            if r.company_name:
                out[r.symbol.upper()] = r.company_name
    except Exception:
        pass
    finally:
        db.close()
    return out


def _build_company_aliases(ticker: str, company_name: Optional[str] = None) -> Tuple[List[str], List[str]]:
    """Return (case_insensitive_company_aliases, case_sensitive_acronyms)."""
    tk_u = str(ticker or "").upper().strip()
    base_tk = tk_u.split(".")[0]
    ci_aliases: List[str] = []
    cs_acronyms: List[str] = []

    if tk_u in _COMMON_COMPANY_ALIASES:
        ci_aliases.extend(_COMMON_COMPANY_ALIASES[tk_u][0])
        cs_acronyms.extend(_COMMON_COMPANY_ALIASES[tk_u][1])
    elif base_tk in _COMMON_COMPANY_ALIASES:
        ci_aliases.extend(_COMMON_COMPANY_ALIASES[base_tk][0])
        cs_acronyms.extend(_COMMON_COMPANY_ALIASES[base_tk][1])

    if company_name:
        cleaned = _LEGAL_SUFFIX_RE.sub(" ", company_name)
        cleaned = re.sub(r"[,&/()-]+", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
        if len(cleaned) >= 4 and cleaned not in ci_aliases:
            ci_aliases.append(cleaned)
        parts = [p for p in cleaned.split() if len(p) >= 2]
        if len(parts) >= 2:
            two_word = f"{parts[0]} {parts[1]}"
            if len(two_word) >= 6 and two_word not in ci_aliases:
                ci_aliases.append(two_word)
        if parts:
            first = parts[0]
            if len(first) >= 6 and first not in _GENERIC_FIRST_WORDS and first not in ci_aliases:
                ci_aliases.append(first)

    return ci_aliases, cs_acronyms


def headline_mentions_ticker(title: str, ticker: str, company_name: Optional[str] = None) -> bool:
    """
    Phase 6 Rule: Attach a headline to a ticker ONLY when the ticker symbol or
    company name explicitly appears in the headline itself.
    """
    t = (title or "").strip()
    if not t or not ticker:
        return False

    tk_u = str(ticker).upper().strip()
    base_tk = tk_u.split(".")[0]
    esc_full = re.escape(tk_u)
    esc_base = re.escape(base_tk)

    # 1. Explicit ticker syntax: $NVDA, (NVDA), NASDAQ:NVDA, NSE:TCS, AAPL.US
    explicit_pat = (
        rf"(?:\${esc_base}\b|\(\s*{esc_base}(?:\.[A-Z]{{1,3}})?\s*\)|"
        rf"\b(?:NASDAQ|NYSE|AMEX|NSE|BSE)\s*:\s*{esc_base}\b|"
        rf"\b{esc_full}\b)"
    )
    if re.search(explicit_pat, t):
        return True

    # 2. Bare uppercase ticker token (only if len >= 3 and not an ambiguous English word / macro acronym)
    if len(base_tk) >= 3 and base_tk not in _AMBIGUOUS_TICKER_WORDS:
        if re.search(rf"\b{esc_base}\b", t):
            return True

    # 3. Company name / unambiguous acronym aliases
    ci_aliases, cs_acronyms = _build_company_aliases(tk_u, company_name)
    for acr in cs_acronyms:
        if acr not in _AMBIGUOUS_TICKER_WORDS and re.search(rf"\b{re.escape(acr)}\b", t):
            return True

    t_low = t.lower()
    for alias in ci_aliases:
        if len(alias) >= 4 and re.search(rf"\b{re.escape(alias)}\b", t_low):
            return True

    return False


def classify_headline_category(title: str, summary: str = "") -> Tuple[str, str]:
    """
    Phase 6 Rule: Assign a headline to a category ONLY when headline content genuinely matches.
    Prevents false positives (e.g., an arms factory explosion is NOT a central bank item).
    Returns (relevance_bucket, category_theme).
    """
    t = (title or "").strip()
    combined = f"{t} {(summary or '')[:200]}".strip()

    # Non-financial geopolitical / kinetic incident check:
    # Unless explicit market/commodity/central-bank transmission appears in the headline,
    # keep it strictly in "Geopolitical / General".
    if _GEOPOLITICAL_INCIDENT_RE.search(combined) and not _MARKET_TRANSMISSION_RE.search(t):
        return "Geopolitical / General", "Geopolitical / General"

    for theme, bucket, rx in _CATEGORY_RULES:
        if rx.search(t):
            return bucket, theme

    return "Broad Market", "Broad Market"


def analyze_headline_dimensions(title: str, summary: str = "", relevance_bucket: Optional[str] = None) -> Dict[str, Any]:
    """
    Phase 6 Rule: Compute News Sentiment (headline tone), Fundamental Impact, and
    Market Reaction separately. Never present sentiment as an investment signal.
    """
    t = (title or "").strip()
    pos_hits = len(_TONE_POS_RE.findall(t))
    neg_hits = len(_TONE_NEG_RE.findall(t))

    if pos_hits > neg_hits:
        tone_label = "Positive Tone"
    elif neg_hits > pos_hits:
        tone_label = "Negative Tone"
    else:
        tone_label = "Neutral / Mixed Tone"

    news_sentiment = {
        "label": tone_label,
        "pos_hits": pos_hits,
        "neg_hits": neg_hits,
        "type_tag": "CALCULATED",
        "is_investment_signal": False,
    }

    bucket = relevance_bucket or classify_headline_category(t, summary)[0]
    if _DIRECT_FUNDAMENTAL_RE.search(t):
        fund_level = "Direct Fundamental"
        fund_reason = "Headline references earnings, revenue, guidance, balance-sheet, M&A, or regulatory disclosure."
    elif bucket == "Macro / Economy":
        fund_level = "Macro / Indirect"
        fund_reason = "Headline references rates, central-bank policy, inflation, labor, trade, or commodity benchmarks."
    else:
        fund_level = "None / Commentary"
        fund_reason = "Market commentary, price recap, or general news without direct fundamental disclosure."

    fundamental_impact = {
        "level": fund_level,
        "reason": fund_reason,
        "type_tag": "CALCULATED",
    }

    if _MKT_UP_RE.search(t):
        reaction = {"status": "Price Move Cited", "direction": "Up", "type_tag": "REPORTED"}
    elif _MKT_DOWN_RE.search(t):
        reaction = {"status": "Price Move Cited", "direction": "Down", "type_tag": "REPORTED"}
    elif _MKT_MIXED_RE.search(t):
        reaction = {"status": "Price Move Cited", "direction": "Mixed / Flat", "type_tag": "REPORTED"}
    else:
        reaction = {"status": "No Price Reaction Cited", "direction": "N/A", "type_tag": "CALCULATED"}

    return {
        "news_sentiment": news_sentiment,
        "fundamental_impact": fundamental_impact,
        "market_reaction": reaction,
    }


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


def _fetch_yfinance_ticker_news(
    ticker: str,
    company_name: Optional[str] = None,
    strict_headline_match: bool = True,
) -> List[Dict[str, Any]]:
    """
    Fetch news directly from Yahoo Finance `yf.Ticker(ticker).news`.
    Phase 6 rule: NEVER stamp a ticker onto a headline unless the headline itself
    mentions the ticker symbol or company name.
    """
    tk_u = str(ticker or "").upper().strip()
    if not company_name:
        company_name = _get_ticker_company_map([tk_u]).get(tk_u)

    raw_articles: List[Dict[str, Any]] = []
    try:
        tk = yf.Ticker(tk_u, session=_HTTP_SESSION)
        raw_news = tk.news or []
        for item in raw_news[:10]:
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
            raw_articles.append({
                "source": provider,
                "title": title,
                "url": pub_url,
                "summary": summary,
                "published": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                "published_ts": ts,
            })
    except Exception:
        pass

    if not raw_articles:
        try:
            is_in = tk_u.endswith((".NS", ".BO"))
            reg = "IN" if is_in else "US"
            rss_url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={tk_u}&region={reg}&lang=en-{reg}"
            feed = feedparser.parse(rss_url)
            for entry in (getattr(feed, "entries", None) or [])[:12]:
                title = _clean_html(getattr(entry, "title", ""))
                link = getattr(entry, "link", "")
                if not title or not link:
                    continue
                ts = _parse_timestamp(entry)
                raw_articles.append({
                    "source": "Yahoo Finance RSS",
                    "title": title,
                    "url": link,
                    "summary": _clean_html(getattr(entry, "summary", ""))[:300],
                    "published": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                    "published_ts": ts,
                })
        except Exception:
            pass

    articles: List[Dict[str, Any]] = []
    for art in raw_articles:
        matched = headline_mentions_ticker(art["title"], tk_u, company_name)
        if strict_headline_match and not matched:
            continue
        articles.append({
            **art,
            "ticker_tags": [tk_u] if matched else [],
        })
    return articles


def _classify_relevance(
    article: Dict[str, Any],
    tracked_tickers: List[str],
    screen_tags: Dict[str, str],
    company_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Attach tickers ONLY if mentioned in the headline, classify strictly by content,
    and attach separated News Sentiment / Fundamental Impact / Market Reaction labels.
    """
    title = article.get("title", "")
    summary = article.get("summary", "")
    cmap = company_map or {}

    matched_tickers: List[str] = []
    # Re-verify any pre-existing ticker_tags against the headline itself
    candidate_tks = list(dict.fromkeys(list(article.get("ticker_tags", [])) + tracked_tickers))
    for tk in candidate_tks:
        tk_u = str(tk).upper().strip()
        if headline_mentions_ticker(title, tk_u, cmap.get(tk_u)):
            if tk_u not in matched_tickers:
                matched_tickers.append(tk_u)

    content_bucket, category_theme = classify_headline_category(title, summary)
    flagged = [tk for tk in matched_tickers if tk in screen_tags]

    if flagged:
        relevance = "Watchlist / Screened"
    else:
        relevance = content_bucket

    dims = analyze_headline_dimensions(title, summary, relevance_bucket=content_bucket)

    return {
        **article,
        "ticker_tags": matched_tickers,
        "relevance": relevance,
        "category": content_bucket,
        "category_theme": category_theme,
        "is_watchlist_hit": bool(flagged),
        "screen_badges": [screen_tags[tk] for tk in flagged],
        **dims,
    }


def _optional_llm_summary(prompt_text: str) -> Optional[str]:
    """Optional LLM refinement ONLY if user configured GEMINI_API_KEY in .env."""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
            r = requests.post(
                url,
                headers={"x-goog-api-key": gemini_key, "Content-Type": "application/json"},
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
    """
    Build structured 'In a Nutshell' Executive Summary keeping News Sentiment,
    Fundamental Impact, and Market Reaction strictly separated.
    """
    # 1. Observed Market Reaction (Index prices ONLY — REPORTED)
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

    if spx_pct is not None and ndx_pct is not None:
        if spx_pct >= 0.35 and ndx_pct >= 0.35:
            reaction_label = "Equities Higher"
            reaction_note = "US equity benchmarks closed/traded higher"
        elif spx_pct <= -0.35 and ndx_pct <= -0.35:
            reaction_label = "Equities Lower"
            reaction_note = "US equity benchmarks declined broadly"
        else:
            reaction_label = "Mixed Index Dispersion"
            reaction_note = "Equities showed mixed index dispersion"
    else:
        reaction_label = "Unavailable"
        reaction_note = "Live index quotes unavailable"

    window_label = "past 24 hours" if timeframe == "daily" else "past 7 days"
    vix_txt = f" Volatility gauge VIX stands at {vix['price']:.2f}." if vix.get("price") else ""
    indices_summary = (
        f"{_idx_str('S&P 500', spx)}, {_idx_str('Nasdaq', ndx)}, {_idx_str('Dow Jones', dji)}.{vix_txt}"
    )
    market_pulse = (
        f"Over the {window_label}, {reaction_note.lower()}: {indices_summary} "
        f"See separated News Tone, Fundamental Impact, and Market Reaction panels below."
    )

    market_reaction = {
        "label": reaction_label,
        "indices_summary": indices_summary,
        "as_of_date": spx.get("as_of_date"),
        "prev_close_date": spx.get("prev_close_date"),
        "source": spx.get("source") or "Yahoo Finance (1D Consecutive Closes)",
        "type_tag": "REPORTED",
        "note": "Observed index price move — displayed separately from headline tone.",
    }

    # 2. News Sentiment (Descriptive headline tone ONLY — independent of market prices)
    sample = articles[:80]
    pos_cnt = sum(1 for a in sample if (a.get("news_sentiment") or {}).get("label") == "Positive Tone")
    neg_cnt = sum(1 for a in sample if (a.get("news_sentiment") or {}).get("label") == "Negative Tone")
    neu_cnt = max(0, len(sample) - pos_cnt - neg_cnt)

    if pos_cnt > neg_cnt + 2:
        tone_label = "Positive Tone"
    elif neg_cnt > pos_cnt + 2:
        tone_label = "Negative Tone"
    else:
        tone_label = "Neutral / Mixed Tone"

    news_sentiment = {
        "label": tone_label,
        "positive_headlines": pos_cnt,
        "negative_headlines": neg_cnt,
        "neutral_headlines": neu_cnt,
        "total_headlines": len(sample),
        "basis": "Word-boundary headline tone count (independent of index prices)",
        "type_tag": "CALCULATED",
        "is_investment_signal": False,
        "note": "Descriptive headline tone only — NOT an investment signal or valuation indicator.",
    }

    # 3. Fundamental Impact (Filing / earnings / macro transmission count)
    direct_cnt = sum(1 for a in sample if (a.get("fundamental_impact") or {}).get("level") == "Direct Fundamental")
    macro_cnt = sum(1 for a in sample if (a.get("fundamental_impact") or {}).get("level") == "Macro / Indirect")
    comm_cnt = max(0, len(sample) - direct_cnt - macro_cnt)

    if direct_cnt >= max(3, macro_cnt // 2):
        fund_label = "Direct Disclosures Active"
    elif macro_cnt >= 3:
        fund_label = "Macro-Driven Factors"
    else:
        fund_label = "Mostly Commentary / Recaps"

    fundamental_impact = {
        "label": fund_label,
        "direct_fundamental_count": direct_cnt,
        "macro_indirect_count": macro_cnt,
        "commentary_only_count": comm_cnt,
        "type_tag": "CALCULATED",
        "note": "Headlines do not replace filings; confirm revenue, cash flow, and guidance impact in primary SEC/exchange filings.",
    }

    # 4. Top 3-5 Macro & Market Catalysts (ONLY strictly content-matched financial/macro items)
    catalysts: List[Dict[str, str]] = []
    used_themes: Set[str] = set()
    financial_candidates = [
        a for a in articles
        if a.get("category") in ("Macro / Economy", "Sector Movers")
        and a.get("category_theme") not in (None, "Broad Market", "Geopolitical / General")
    ]

    for art in financial_candidates:
        if len(catalysts) >= 5:
            break
        theme = art.get("category_theme")
        if theme and theme not in used_themes:
            used_themes.add(theme)
            catalysts.append({
                "lead_in": theme,
                "text": f"{art['title']} ({art['source']})",
                "url": art["url"],
            })

    if len(catalysts) < 3:
        for art in articles:
            if len(catalysts) >= 4:
                break
            if art.get("category") == "Geopolitical / General":
                continue
            if any(c["text"].startswith(art["title"]) for c in catalysts):
                continue
            catalysts.append({
                "lead_in": art.get("category_theme") or art.get("relevance") or "Broad Market",
                "text": f"{art['title']} ({art['source']})",
                "url": art["url"],
            })

    # 5. Sector & Mover Highlights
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

    # 6. Watchlist / Screened Stock Alerts (strictly headline-matched tickers only)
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
                "badge": screen_tags[flagged[0]] if flagged else "Headline Mention",
                "title": art["title"],
                "source": art["source"],
                "url": art["url"],
                "relative_time": art.get("relative_time", ""),
                "news_sentiment": art.get("news_sentiment"),
                "fundamental_impact": art.get("fundamental_impact"),
                "market_reaction": art.get("market_reaction"),
            })
        if len(watchlist_alerts) >= 6:
            break

    return {
        "sentiment": tone_label,
        "news_sentiment": news_sentiment,
        "fundamental_impact": fundamental_impact,
        "market_reaction": market_reaction,
        "market_pulse": market_pulse,
        "catalysts": catalysts,
        "sector_highlights": sector_highlights,
        "watchlist_alerts": watchlist_alerts,
        "summarizer_engine": "Structured Headline & Financial Feed Engine",
        "disclaimer": "Educational research tool, not investment advice. News sentiment reflects descriptive headline tone only and is not an investment signal.",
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
    cache_id = f"NEWS_BRIEF_V2_{tf.upper()}"

    if not force_refresh:
        db = SessionLocal()
        try:
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == cache_id).first()
            if row and row.fetched_at and (datetime.utcnow() - row.fetched_at < timedelta(hours=ttl_hours)):
                return row.data_json
        finally:
            db.close()

    tracked_tickers, screen_tags = _get_watchlist_and_screened_tickers()
    company_map = _get_ticker_company_map(tracked_tickers)
    now_ts = datetime.now(timezone.utc).timestamp()
    cutoff_ts = now_ts - (86400 if tf == "daily" else 7 * 86400)

    raw_articles: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = [ex.submit(_fetch_rss_feed, name, url) for name, url in GLOBAL_RSS_FEEDS]
        for tk in tracked_tickers[:8]:
            futures.append(ex.submit(_fetch_yfinance_ticker_news, tk, company_map.get(tk), False))
        for fut in as_completed(futures):
            try:
                raw_articles.extend(fut.result())
            except Exception:
                pass

    window_articles = [a for a in raw_articles if a.get("published_ts", 0) >= cutoff_ts]
    window_articles.sort(key=lambda x: x.get("published_ts", 0), reverse=True)
    deduped = _deduplicate_articles(window_articles)

    tagged_articles: List[Dict[str, Any]] = []
    for art in deduped[:120]:
        enriched = _classify_relevance(art, tracked_tickers, screen_tags, company_map=company_map)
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
