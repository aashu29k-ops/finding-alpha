"""
Finding Alpha - Market Data Providers
Modular architecture: FinvizProvider -> YFinanceProvider -> fallback
"""
import time
import math
import threading
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, Dict, Any, List
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import yfinance as yf
import pandas as pd
import numpy as np

try:
    import finviz
    FINVIZ_AVAILABLE = True
except ImportError:
    FINVIZ_AVAILABLE = False

_cache: Dict[str, tuple] = {}
_cache_lock = threading.Lock()

def cache_get(key: str, ttl_seconds: int = 60) -> Optional[Any]:
    with _cache_lock:
        if key in _cache:
            value, ts = _cache[key]
            if time.time() - ts < ttl_seconds:
                return value
    return None

def cache_set(key: str, value: Any):
    with _cache_lock:
        _cache[key] = (value, time.time())

class MarketDataProvider(ABC):
    @abstractmethod
    def get_quote(self, ticker: str) -> Dict[str, Any]:
        pass

    @abstractmethod
    def get_fundamentals(self, ticker: str) -> Dict[str, Any]:
        pass

    @abstractmethod
    def get_price_history(self, ticker: str, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
        pass

class FinvizProvider(MarketDataProvider):
    DATA_FRESHNESS = "DELAYED"

    def get_quote(self, ticker: str) -> Dict[str, Any]:
        if not FINVIZ_AVAILABLE:
            return {}
        cache_key = f"finviz_quote_{ticker}"
        cached = cache_get(cache_key, ttl_seconds=60)
        if cached:
            return cached
        try:
            raw = finviz.get_stock(ticker.upper())
            result = self._parse_finviz(raw)
            cache_set(cache_key, result)
            return result
        except Exception as e:
            return {"error": str(e), "ticker": ticker.upper()}

    def get_fundamentals(self, ticker: str) -> Dict[str, Any]:
        return self.get_quote(ticker)

    def get_price_history(self, ticker: str, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
        return pd.DataFrame()

    def get_news(self, ticker: str) -> List[Dict]:
        cache_key = f"finviz_news_{ticker}"
        cached = cache_get(cache_key, ttl_seconds=300)
        if cached:
            return cached
        try:
            raw = finviz.get_news(ticker.upper())
            result = [
                {"date": n[0], "title": n[1], "url": n[2], "source": n[3]}
                for n in raw
            ]
            cache_set(cache_key, result)
            return result
        except Exception:
            return []

    def get_insider(self, ticker: str) -> List[Dict]:
        try:
            return finviz.get_insider(ticker.upper())
        except Exception:
            return []

    def _parse_finviz(self, raw: Dict) -> Dict[str, Any]:
        def pct(v):
            if not v or v == "-":
                return None
            return v.replace("%", "").strip()

        def num(v):
            if not v or v == "-":
                return None
            v = str(v).replace(",", "").strip()
            if v.endswith("B"):
                try:
                    return float(v[:-1]) * 1e9
                except Exception:
                    return None
            if v.endswith("M"):
                try:
                    return float(v[:-1]) * 1e6
                except Exception:
                    return None
            if v.endswith("K"):
                try:
                    return float(v[:-1]) * 1e3
                except Exception:
                    return None
            try:
                return float(v)
            except Exception:
                return None

        return {
            "ticker": raw.get("Ticker"),
            "company": raw.get("Company"),
            "website": raw.get("Website"),
            "index": raw.get("Index"),
            "sector": raw.get("Sector", ""),
            "industry": raw.get("Industry", ""),
            "country": raw.get("Country", ""),
            "exchange": raw.get("Exchange", ""),
            "price": num(raw.get("Price")),
            "prev_close": num(raw.get("Prev Close")),
            "change_pct": pct(raw.get("Change %")),
            "market_cap": num(raw.get("Market Cap")),
            "enterprise_value": num(raw.get("Enterprise Value")),
            "volume": num(raw.get("Volume")),
            "avg_volume": num(raw.get("Avg Volume")),
            "rel_volume": num(raw.get("Rel Volume")),
            "shares_outstanding": num(raw.get("Shs Outstand")),
            "shares_float": num(raw.get("Shs Float")),
            "pe": raw.get("P/E"),
            "forward_pe": raw.get("Forward P/E"),
            "peg": raw.get("PEG"),
            "ps": raw.get("P/S"),
            "pb": raw.get("P/B"),
            "pc": raw.get("P/C"),
            "pfcf": raw.get("P/FCF"),
            "ev_ebitda": raw.get("EV/EBITDA"),
            "ev_sales": raw.get("EV/Sales"),
            "current_ratio": raw.get("Current Ratio"),
            "quick_ratio": raw.get("Quick Ratio"),
            "debt_eq": raw.get("Debt/Eq"),
            "lt_debt_eq": raw.get("LT Debt/Eq"),
            "eps_ttm": raw.get("EPS (ttm)"),
            "eps_next_y": raw.get("EPS next Y"),
            "eps_next_q": raw.get("EPS next Q"),
            "eps_this_y": raw.get("EPS this Y"),
            "eps_growth_next_y": raw.get("EPS growth next Y"),
            "eps_next_5y": raw.get("EPS next 5Y"),
            "perf_week": pct(raw.get("Perf Week")),
            "perf_month": pct(raw.get("Perf Month")),
            "perf_quarter": pct(raw.get("Perf Quarter")),
            "perf_half_y": pct(raw.get("Perf Half Y")),
            "perf_ytd": pct(raw.get("Perf YTD")),
            "perf_year": pct(raw.get("Perf Year")),
            "perf_3y": pct(raw.get("Perf 3Y")),
            "perf_5y": pct(raw.get("Perf 5Y")),
            "rsi_14": raw.get("RSI (14)"),
            "sma20": pct(raw.get("SMA20")),
            "sma50": pct(raw.get("SMA50")),
            "sma200": pct(raw.get("SMA200")),
            "beta": raw.get("Beta"),
            "atr": raw.get("ATR (14)"),
            "volatility_week": pct(raw.get("Volatility (Week)")),
            "volatility_month": pct(raw.get("Volatility (Month)")),
            "w52_high": raw.get("52W High"),
            "w52_low": raw.get("52W Low"),
            "short_float": pct(raw.get("Short Float")),
            "short_ratio": raw.get("Short Ratio"),
            "gross_margin": pct(raw.get("Gross Margin")),
            "oper_margin": pct(raw.get("Oper. Margin")),
            "profit_margin": pct(raw.get("Profit Margin")),
            "roa": pct(raw.get("ROA")),
            "roe": pct(raw.get("ROE")),
            "roic": pct(raw.get("ROIC")),
            "dividend_ttm": raw.get("Dividend TTM"),
            "dividend_est": raw.get("Dividend Est."),
            "payout": pct(raw.get("Payout")),
            "insider_own": pct(raw.get("Insider Own")),
            "inst_own": pct(raw.get("Inst Own")),
            "recom": raw.get("Recom"),
            "target_price": num(raw.get("Target Price")),
            "earnings": raw.get("Earnings"),
            "employees": num(raw.get("Employees")),
            "ipo": raw.get("IPO"),
            "income": num(raw.get("Income")),
            "sales": num(raw.get("Sales")),
            "book_sh": num(raw.get("Book/sh")),
            "cash_sh": num(raw.get("Cash/sh")),
            "data_source": "finviz",
            "data_freshness": "DELAYED",
            "last_updated": datetime.utcnow().isoformat(),
        }

class YFinanceProvider(MarketDataProvider):
    DATA_FRESHNESS = "DELAYED"

    def get_quote(self, ticker: str) -> Dict[str, Any]:
        cache_key = f"yf_quote_{ticker}"
        cached = cache_get(cache_key, ttl_seconds=60)
        if cached:
            return cached
        try:
            t = yf.Ticker(ticker.upper())
            info = t.fast_info
            result = {
                "ticker": ticker.upper(),
                "price": getattr(info, "last_price", None),
                "prev_close": getattr(info, "previous_close", None),
                "market_cap": getattr(info, "market_cap", None),
                "volume": getattr(info, "last_volume", None),
                "data_source": "yfinance",
                "data_freshness": "DELAYED",
                "last_updated": datetime.utcnow().isoformat(),
            }
            cache_set(cache_key, result)
            return result
        except Exception as e:
            return {"error": str(e), "ticker": ticker.upper()}

    def get_fundamentals(self, ticker: str) -> Dict[str, Any]:
        cache_key = f"yf_info_{ticker}"
        cached = cache_get(cache_key, ttl_seconds=3600)
        if cached:
            return cached
        try:
            t = yf.Ticker(ticker.upper())
            info = t.info
            price = info.get("currentPrice") or info.get("regularMarketPrice")
            prev_close = info.get("previousClose")
            change_pct = None
            if price and prev_close and prev_close != 0:
                change_pct = round(((float(price) - float(prev_close)) / float(prev_close)) * 100.0, 2)

            def _pct(val):
                if val is None:
                    return None
                v = float(val)
                return round(v * 100.0, 2) if abs(v) <= 1.5 else round(v, 2)

            de_raw = info.get("debtToEquity")
            de_norm = round(float(de_raw) / 100.0, 2) if de_raw is not None else None

            result = {
                "ticker": ticker.upper(),
                "company": info.get("longName") or info.get("shortName"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
                "country": info.get("country"),
                "exchange": info.get("exchange"),
                "website": info.get("website"),
                "description": info.get("longBusinessSummary"),
                "employees": info.get("fullTimeEmployees"),
                "price": price,
                "prev_close": prev_close,
                "change_pct": change_pct,
                "open": info.get("open"),
                "day_high": info.get("dayHigh"),
                "day_low": info.get("dayLow"),
                "market_cap": info.get("marketCap"),
                "enterprise_value": info.get("enterpriseValue"),
                "volume": info.get("volume"),
                "avg_volume": info.get("averageVolume"),
                "shares_outstanding": info.get("sharesOutstanding"),
                "float_shares": info.get("floatShares"),
                "pe": info.get("trailingPE"),
                "forward_pe": info.get("forwardPE"),
                "peg": info.get("pegRatio"),
                "ps": info.get("priceToSalesTrailing12Months"),
                "pb": info.get("priceToBook"),
                "ev_ebitda": info.get("enterpriseToEbitda"),
                "ev_sales": info.get("enterpriseToRevenue"),
                "pfcf": None,
                "gross_margin": _pct(info.get("grossMargins")),
                "oper_margin": _pct(info.get("operatingMargins")),
                "profit_margin": _pct(info.get("profitMargins")),
                "roa": _pct(info.get("returnOnAssets")),
                "roe": _pct(info.get("returnOnEquity")),
                "roic": None,
                "current_ratio": info.get("currentRatio"),
                "quick_ratio": info.get("quickRatio"),
                "debt_eq": de_norm,
                "cash_sh": info.get("totalCashPerShare"),
                "book_sh": info.get("bookValue"),
                "eps_ttm": info.get("trailingEps"),
                "eps_forward": info.get("forwardEps"),
                "dividend_yield": _pct(info.get("dividendYield")),
                "dividend_rate": info.get("dividendRate"),
                "payout": info.get("payoutRatio"),
                "w52_high": info.get("fiftyTwoWeekHigh"),
                "w52_low": info.get("fiftyTwoWeekLow"),
                "beta": info.get("beta"),
                "target_price": info.get("targetMeanPrice"),
                "recom": info.get("recommendationMean"),
                "recom_key": info.get("recommendationKey"),
                "short_ratio": info.get("shortRatio"),
                "short_float": _pct(info.get("shortPercentOfFloat")),
                "revenue": info.get("totalRevenue"),
                "revenue_growth": info.get("revenueGrowth"),
                "earnings_growth": info.get("earningsGrowth"),
                "ebitda": info.get("ebitda"),
                "total_debt": info.get("totalDebt"),
                "total_cash": info.get("totalCash"),
                "free_cashflow": info.get("freeCashflow"),
                "data_source": "yfinance",
                "data_freshness": "EOD",
                "last_updated": datetime.utcnow().isoformat(),
            }
            cache_set(cache_key, result)
            return result
        except Exception as e:
            return {"error": str(e), "ticker": ticker.upper()}

    def get_price_history(self, ticker: str, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
        cache_key = f"yf_hist_{ticker}_{period}_{interval}"
        cached = cache_get(cache_key, ttl_seconds=300)
        if cached is not None:
            return cached
        try:
            t = yf.Ticker(ticker.upper())
            df = t.history(period=period, interval=interval, auto_adjust=True)
            if df.columns.nlevels > 1:
                df.columns = [col[0] for col in df.columns]
            cache_set(cache_key, df)
            return df
        except Exception:
            return pd.DataFrame()

    def get_financials(self, ticker: str) -> Dict[str, Any]:
        cache_key = f"yf_fin_{ticker}"
        cached = cache_get(cache_key, ttl_seconds=3600 * 6)
        if cached:
            return cached
        try:
            t = yf.Ticker(ticker.upper())
            def df_to_dict(df):
                if df is None or df.empty:
                    return {}
                df = df.copy()
                df.index = df.index.astype(str)
                df.columns = [str(c)[:10] for c in df.columns]
                return df.where(pd.notnull(df), None).to_dict()

            result = {
                "income_statement": df_to_dict(t.financials),
                "income_statement_quarterly": df_to_dict(t.quarterly_financials),
                "balance_sheet": df_to_dict(t.balance_sheet),
                "balance_sheet_quarterly": df_to_dict(t.quarterly_balance_sheet),
                "cash_flow": df_to_dict(t.cashflow),
                "cash_flow_quarterly": df_to_dict(t.quarterly_cashflow),
                "data_source": "yfinance",
                "data_freshness": "EOD",
                "last_updated": datetime.utcnow().isoformat(),
            }
            cache_set(cache_key, result)
            return result
        except Exception as e:
            return {"error": str(e)}

    def get_options(self, ticker: str, expiration: Optional[str] = None) -> Dict[str, Any]:
        cache_key = f"yf_options_{ticker}_{expiration}"
        cached = cache_get(cache_key, ttl_seconds=120)
        if cached:
            return cached
        try:
            t = yf.Ticker(ticker.upper())
            expirations = t.options
            if not expirations:
                return {"expirations": [], "calls": [], "puts": [], "data_freshness": "DELAYED"}

            target_exp = expiration if expiration and expiration in expirations else expirations[0]
            chain = t.option_chain(target_exp)

            def chain_to_list(df):
                if df is None or df.empty:
                    return []
                df = df.copy()
                df = df.where(pd.notnull(df), None)
                return df.to_dict(orient="records")

            result = {
                "expirations": list(expirations),
                "selected_expiration": target_exp,
                "calls": chain_to_list(chain.calls),
                "puts": chain_to_list(chain.puts),
                "data_source": "yfinance",
                "data_freshness": "DELAYED",
                "last_updated": datetime.utcnow().isoformat(),
            }
            cache_set(cache_key, result)
            return result
        except Exception as e:
            return {"error": str(e), "expirations": [], "calls": [], "puts": []}

MARKET_INDICES = {
    "S&P 500": "^GSPC",
    "Nasdaq": "^IXIC",
    "Dow Jones": "^DJI",
    "Russell 2000": "^RUT",
    "VIX": "^VIX",
    "FTSE 100": "^FTSE",
    "DAX": "^GDAXI",
    "Nikkei 225": "^N225",
    "Hang Seng": "^HSI",
    "10Y Treasury": "^TNX",
    "2Y Treasury": "^IRX",
    "Gold": "GC=F",
    "Crude Oil": "CL=F",
    "Bitcoin": "BTC-USD",
    "EUR/USD": "EURUSD=X",
}

_http_session = requests.Session()
_http_session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "*/*",
})

def _extract_1d_bars_from_chart(result_obj: Dict[str, Any]) -> tuple:
    """Extract (latest_close, prev_close, as_of_date, prev_date) from Yahoo Finance chart payload."""
    timestamps = result_obj.get("timestamp") or []
    quote_block = (result_obj.get("indicators", {}).get("quote") or [{}])[0]
    closes = quote_block.get("close") or []
    meta = result_obj.get("meta") or {}
    tz_offset = int(meta.get("gmtoffset") or 0)

    by_day: Dict[str, float] = {}
    ordered_days: List[str] = []
    for ts, cl in zip(timestamps, closes):
        if ts is None or cl is None:
            continue
        try:
            fcl = float(cl)
            if math.isnan(fcl) or math.isinf(fcl):
                continue
            day_str = datetime.utcfromtimestamp(int(ts) + tz_offset).strftime("%Y-%m-%d")
            if day_str not in by_day:
                ordered_days.append(day_str)
            by_day[day_str] = fcl
        except Exception:
            continue

    if len(ordered_days) >= 2:
        d_cur = ordered_days[-1]
        d_prev = ordered_days[-2]
        return by_day[d_cur], by_day[d_prev], d_cur, d_prev
    if len(ordered_days) == 1:
        d_cur = ordered_days[-1]
        prev = meta.get("chartPreviousClose") or meta.get("previousClose")
        return by_day[d_cur], float(prev) if prev else None, d_cur, None
    price = meta.get("regularMarketPrice")
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    return (float(price) if price else None, float(prev) if prev else None, None, None)


def get_market_overview() -> List[Dict]:
    cache_key = "market_overview_v2"
    cached = cache_get(cache_key, ttl_seconds=60)
    if cached:
        return cached

    results = []
    def fetch_one(name, symbol):
        price = prev = as_of_date = prev_date = None
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=5d"
            r = _http_session.get(url, timeout=6)
            if r.status_code == 200:
                res_list = r.json().get("chart", {}).get("result", [])
                if res_list:
                    price, prev, as_of_date, prev_date = _extract_1d_bars_from_chart(res_list[0])
        except Exception:
            pass

        if price is None or prev is None:
            try:
                t = yf.Ticker(symbol, session=_http_session)
                hist = t.history(period="5d", interval="1d")
                if hist is not None and not hist.empty and "Close" in hist.columns:
                    closes = hist["Close"].dropna()
                    if len(closes) >= 2:
                        price = float(closes.iloc[-1])
                        prev = float(closes.iloc[-2])
                        as_of_date = str(closes.index[-1])[:10]
                        prev_date = str(closes.index[-2])[:10]
            except Exception:
                pass

        if price is not None and prev is not None and prev != 0:
            change = round(price - prev, 4)
            change_pct = round(((price - prev) / prev) * 100.0, 2)
            return {
                "name": name,
                "symbol": symbol,
                "price": round(price, 4),
                "prev_close": round(prev, 4),
                "change": change,
                "change_pct": change_pct,
                "direction": "up" if change_pct >= 0 else "down",
                "period": "1D",
                "as_of_date": as_of_date,
                "prev_close_date": prev_date,
                "source": "Yahoo Finance",
                "type_tag": "CALCULATED",
                "data_freshness": "DELAYED",
            }
        return {
            "name": name,
            "symbol": symbol,
            "price": None,
            "change": None,
            "change_pct": None,
            "direction": "neutral",
            "period": "1D",
            "source": "Yahoo Finance",
            "type_tag": "CALCULATED",
            "data_freshness": "UNAVAILABLE",
        }

    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(fetch_one, name, sym): name for name, sym in MARKET_INDICES.items()}
        for f in as_completed(futures):
            results.append(f.result())

    order = list(MARKET_INDICES.keys())
    results.sort(key=lambda x: order.index(x["name"]) if x["name"] in order else 999)
    cache_set(cache_key, results)
    return results

SECTOR_ETFS = {
    "Technology": "XLK",
    "Health Care": "XLV",
    "Financials": "XLF",
    "Consumer Disc.": "XLY",
    "Communication": "XLC",
    "Industrials": "XLI",
    "Consumer Staples": "XLP",
    "Energy": "XLE",
    "Utilities": "XLU",
    "Real Estate": "XLRE",
    "Materials": "XLB",
}

def get_sector_performance() -> List[Dict]:
    cache_key = "sector_performance_v2"
    cached = cache_get(cache_key, ttl_seconds=300)
    if cached:
        return cached

    results = []
    def fetch_sector(name, etf):
        price = prev = as_of_date = prev_date = None
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{etf}?interval=1d&range=5d"
            r = _http_session.get(url, timeout=6)
            if r.status_code == 200:
                res_list = r.json().get("chart", {}).get("result", [])
                if res_list:
                    price, prev, as_of_date, prev_date = _extract_1d_bars_from_chart(res_list[0])
        except Exception:
            pass

        if price is None or prev is None:
            try:
                t = yf.Ticker(etf, session=_http_session)
                hist = t.history(period="5d", interval="1d")
                if hist is not None and not hist.empty and "Close" in hist.columns:
                    closes = hist["Close"].dropna()
                    if len(closes) >= 2:
                        price = float(closes.iloc[-1])
                        prev = float(closes.iloc[-2])
                        as_of_date = str(closes.index[-1])[:10]
                        prev_date = str(closes.index[-2])[:10]
            except Exception:
                pass

        if price is not None and prev is not None and prev != 0:
            change_pct = round(((price - prev) / prev) * 100.0, 2)
            return {
                "sector": name,
                "etf": etf,
                "price": round(price, 2),
                "change_pct": change_pct,
                "period": "1D",
                "as_of_date": as_of_date,
                "source": "Yahoo Finance",
                "type_tag": "CALCULATED",
            }
        return {"sector": name, "etf": etf, "price": None, "change_pct": None, "period": "1D", "source": "Yahoo Finance"}

    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(fetch_sector, name, etf): name for name, etf in SECTOR_ETFS.items()}
        for f in as_completed(futures):
            results.append(f.result())

    results.sort(key=lambda x: (x.get("change_pct") or 0), reverse=True)
    cache_set(cache_key, results)
    return results

STOCK_UNIVERSE = [
    "AAPL","MSFT","NVDA","GOOGL","AMZN","META","TSLA","BRK-B","AVGO","JPM",
    "LLY","V","UNH","XOM","MA","JNJ","COST","HD","PG","WMT","NFLX","BAC",
    "ORCL","AMD","CRM","MRK","CVX","KO","ABBV","ACN","PEP","TMUS","TMO","CSCO",
    "WFC","TXN","ADBE","ABT","PM","RTX","AMGN","MCD","DHR","GS","CAT","MS",
    "ISRG","LIN","VZ","IBM","NOW","AXP","SPGI","BLK","NEE","GE","UNP","ETN",
    "PFE","CB","BA","BMY","UBER","SYK","T","MDT","DE","REGN","GILD","MMC",
    "PLD","ZTS","ADP","TJX","C","PANW","INTC","MU","KLAC","SNPS","CDNS",
    "LRCX","AMAT","MRVL","QCOM","ASML","TSM","ARM","SMCI","PLTR","HOOD",
    "COIN","SQ","PYPL","SHOP","ABNB","LYFT","DASH","RIVN","LCID","NIO",
    "F","GM","DIS","CMCSA","WBD","PARA","FOX","NYT","SNAP","PINS","RBLX",
    "TTWO","EA","DKNG","MGM","LVS","WYNN","RCL","CCL","DAL","UAL","AAL",
    "BKNG","EXPE","MAR","HLT","SBUX","YUM","CMG","DPZ","SPY","QQQ","IWM"
]
STOCK_UNIVERSE = list(dict.fromkeys(STOCK_UNIVERSE))

_finviz_provider = FinvizProvider()
_yfinance_provider = YFinanceProvider()


def _clean_num(val: Any, ndigits: int = 2) -> Optional[float]:
    if val is None or val == "-" or val == "":
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, ndigits)
    except Exception:
        return None


def _compute_rsi_14(closes: pd.Series) -> Optional[float]:
    try:
        s = closes.dropna().astype(float)
        if len(s) < 15:
            return None
        delta = s.diff()
        gain = delta.clip(lower=0.0)
        loss = (-delta).clip(lower=0.0)
        avg_gain = gain.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
        last_loss = float(avg_loss.iloc[-1])
        last_gain = float(avg_gain.iloc[-1])
        if last_loss == 0.0:
            return 100.0 if last_gain > 0 else 50.0
        rs = last_gain / last_loss
        rsi = 100.0 - (100.0 / (1.0 + rs))
        return _clean_num(rsi, 1)
    except Exception:
        return None


def get_enriched_quote(ticker: str) -> Dict[str, Any]:
    """
    Fetch reliable Yahoo Finance quote, valuation ratios, profitability, 52W range,
    and computed RSI(14) for US & Indian equities with NaN-safe numeric fields.
    """
    t = (ticker or "").upper().strip()
    if not t:
        return {}
    cache_key = f"enriched_quote_v1_{t}"
    cached = cache_get(cache_key, ttl_seconds=180)
    if cached:
        return cached

    fund = _yfinance_provider.get_fundamentals(t) or {}
    if "error" in fund or fund.get("price") is None:
        fast_q = _yfinance_provider.get_quote(t) or {}
        if "error" not in fast_q and fast_q.get("price") is not None:
            fund = {**fast_q, **{k: v for k, v in fund.items() if v is not None and k != "error"}}

    meta = {}
    try:
        from services.ticker_master import get_ticker_record
        meta = get_ticker_record(t) or {}
    except Exception:
        meta = {}

    hist_df = _yfinance_provider.get_price_history(t, period="3mo", interval="1d")
    rsi_14 = _compute_rsi_14(hist_df["Close"]) if hist_df is not None and not hist_df.empty and "Close" in hist_df.columns else None

    price = _clean_num(fund.get("price"), 2)
    prev_close = _clean_num(fund.get("prev_close"), 2)
    if price is None and hist_df is not None and not hist_df.empty and "Close" in hist_df.columns:
        closes = hist_df["Close"].dropna()
        if len(closes) >= 1:
            price = _clean_num(closes.iloc[-1], 2)
        if len(closes) >= 2:
            prev_close = _clean_num(closes.iloc[-2], 2)

    change = _clean_num(price - prev_close, 2) if (price is not None and prev_close is not None) else None
    change_pct = _clean_num(fund.get("change_pct"), 2)
    if change_pct is None and price is not None and prev_close and prev_close != 0:
        change_pct = _clean_num(((price - prev_close) / prev_close) * 100.0, 2)

    w52_high = _clean_num(fund.get("w52_high"), 2)
    w52_low = _clean_num(fund.get("w52_low"), 2)
    if (w52_high is None or w52_low is None) and hist_df is not None and not hist_df.empty and "High" in hist_df.columns and "Low" in hist_df.columns:
        if w52_high is None:
            w52_high = _clean_num(hist_df["High"].max(), 2)
        if w52_low is None:
            w52_low = _clean_num(hist_df["Low"].min(), 2)

    currency = fund.get("currency") or meta.get("currency") or ("INR" if t.endswith((".NS", ".BO")) else "USD")

    result = {
        "ticker": t,
        "company": fund.get("company") or meta.get("company_name") or t,
        "sector": fund.get("sector") or meta.get("sector") or None,
        "industry": fund.get("industry") or None,
        "exchange": fund.get("exchange") or meta.get("exchange") or ("NSE" if t.endswith(".NS") else "BSE" if t.endswith(".BO") else "US"),
        "currency": currency,
        "price": price,
        "prev_close": prev_close,
        "change": change,
        "change_pct": change_pct,
        "market_cap": _clean_num(fund.get("market_cap"), 0),
        "pe": _clean_num(fund.get("pe"), 2),
        "forward_pe": _clean_num(fund.get("forward_pe"), 2),
        "peg": _clean_num(fund.get("peg"), 2),
        "roe": _clean_num(fund.get("roe"), 2),
        "roa": _clean_num(fund.get("roa"), 2),
        "profit_margin": _clean_num(fund.get("profit_margin"), 2),
        "debt_eq": _clean_num(fund.get("debt_eq"), 2),
        "rsi_14": rsi_14,
        "w52_high": w52_high,
        "w52_low": w52_low,
        "dividend_yield": _clean_num(fund.get("dividend_yield"), 2),
        "data_source": fund.get("data_source") or "yfinance",
        "data_freshness": "DELAYED",
        "last_updated": datetime.utcnow().isoformat(),
    }
    if result.get("price") is not None:
        cache_set(cache_key, result)
    return result


def get_providers():
    return _finviz_provider, _yfinance_provider
