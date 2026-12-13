"""
India Macro Indicators Service (Finding Alpha - Official Exchange & Government Sources)
======================================================================================
Computes the live India Buffett Indicator from official sources (plus optional user
overrides labeled ASSUMPTION):
  India Buffett Indicator = (Total Market Capitalization of Indian Listed Companies / India's Nominal GDP) × 100

Official Sources:
  - Numerator: NSE India Official Market Status API (/api/marketStatus)
  - Denominator: World Bank Official API (NY.GDP.MKTP.CD) / FRED (MKTGDPINA646NWDB)
  - FX: Yahoo Finance (INR=X)
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

import requests

from database import SessionLocal, MacroSeriesCache

logger = logging.getLogger("india_macro")

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
})

YF_USDINR_URL = "https://query1.finance.yahoo.com/v8/finance/chart/INR=X?interval=1d&range=5d"
WB_INDIA_GDP_URL = "https://api.worldbank.org/v2/country/IND/indicator/NY.GDP.MKTP.CD?format=json&per_page=5"
FRED_INDIA_GDP_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MKTGDPINA646NWDB&cosd=2020-01-01"
FORMULA_TEXT = "India Buffett Indicator = (Total Market Cap of Indian Listed Companies (BSE/NSE) ÷ India's Nominal GDP) × 100"


def _fetch_usdinr() -> Optional[float]:
    try:
        r = _HTTP_SESSION.get(YF_USDINR_URL, timeout=8)
        if r.status_code == 200:
            res = r.json().get("chart", {}).get("result", [])
            if res:
                px = res[0].get("meta", {}).get("regularMarketPrice")
                if px:
                    return round(float(px), 2)
    except Exception:
        pass
    return None


def _fetch_nse_total_market_cap() -> Dict[str, Any]:
    """Fetch official total listed market capitalization from NSE India."""
    try:
        ns = requests.Session()
        ns.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://www.nseindia.com/",
        })
        ns.get("https://www.nseindia.com/", timeout=8)
        r = ns.get("https://www.nseindia.com/api/marketStatus", timeout=8)
        if r.status_code == 200:
            mc = (r.json() or {}).get("marketcap") or {}
            mcap_t = mc.get("marketCapinTRDollars")
            mcap_lac_cr = mc.get("marketCapinLACCRRupees")
            mcap_cr = mc.get("marketCapinCRRupees")
            dt = mc.get("timeStamp")
            if mcap_t and float(mcap_t) > 0:
                return {
                    "mcap_trillion_usd": round(float(mcap_t), 3),
                    "mcap_lakh_cr": round(float(mcap_lac_cr), 2) if mcap_lac_cr else None,
                    "mcap_cr": round(float(mcap_cr), 2) if mcap_cr else None,
                    "date": str(dt) if dt else datetime.utcnow().strftime("%d-%b-%Y"),
                    "source": "NSE India Official Market Cap (/api/marketStatus)",
                }
    except Exception as exc:
        logger.debug(f"NSE marketStatus fetch failed: {exc}")
    return {}


def _fetch_official_india_gdp() -> Dict[str, Any]:
    """Fetch India Nominal GDP ($T) from World Bank Official API with FRED fallback."""
    try:
        r = _HTTP_SESSION.get(WB_INDIA_GDP_URL, timeout=8)
        if r.status_code == 200:
            payload = r.json()
            entries = payload[1] if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list) else []
            for item in entries:
                if item.get("value") is not None:
                    val_usd = float(item["value"])
                    return {
                        "gdp_trillion_usd": round(val_usd / 1e12, 3),
                        "date": str(item.get("date") or ""),
                        "source": "World Bank Official (NY.GDP.MKTP.CD)",
                    }
    except Exception as exc:
        logger.debug(f"World Bank India GDP fetch failed: {exc}")

    try:
        r = _HTTP_SESSION.get(FRED_INDIA_GDP_URL, timeout=8)
        if r.status_code == 200 and r.text:
            lines = [ln.strip() for ln in r.text.strip().splitlines() if ln.strip() and not ln.strip().endswith(".")]
            if len(lines) >= 2 and "," in lines[-1]:
                dt_str, val_str = lines[-1].split(",", 1)
                val_usd = float(val_str)
                if val_usd > 1e11:
                    return {
                        "gdp_trillion_usd": round(val_usd / 1e12, 3),
                        "date": dt_str.strip()[:4],
                        "source": "FRED / World Bank (MKTGDPINA646NWDB)",
                    }
    except Exception as exc:
        logger.debug(f"FRED India GDP fetch failed: {exc}")
    return {}


def _classify_india_ratio(ratio_pct: float) -> str:
    if ratio_pct > 130.0:
        return "Significantly Overvalued"
    if ratio_pct >= 105.0:
        return "Modestly Overvalued"
    if ratio_pct >= 80.0:
        return "Fair Valued"
    return "Undervalued"


def get_india_buffett_indicator(
    force_refresh: bool = False,
    mcap_trillion_usd_input: Optional[float] = None,
    gdp_trillion_usd_input: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Compute the India Buffett Indicator from official NSE + World Bank / FRED data
    (cached 12h in MacroSeriesCache), or apply optional user inputs labeled ASSUMPTION.
    """
    now = datetime.utcnow()
    has_user_mcap = mcap_trillion_usd_input is not None and mcap_trillion_usd_input > 0
    has_user_gdp = gdp_trillion_usd_input is not None and gdp_trillion_usd_input > 0

    # Check MacroSeriesCache when neither input is overridden (or use stale fallback if needed)
    cached_official: Optional[Dict[str, Any]] = None
    db = SessionLocal()
    try:
        row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == "INDIA_BUFFETT_INDICATOR").first()
        if row and isinstance(row.data_json, dict) and row.data_json.get("ratio_pct") is not None:
            cached_official = dict(row.data_json)
            if (
                not force_refresh
                and not has_user_mcap
                and not has_user_gdp
                and row.fetched_at
                and (now - row.fetched_at) < timedelta(hours=12)
            ):
                if "type_tag" not in cached_official:
                    cached_official["type_tag"] = "CALCULATED"
                if "requires_user_input" not in cached_official:
                    cached_official["requires_user_input"] = False
                return cached_official
    except Exception:
        pass
    finally:
        db.close()

    usdinr = _fetch_usdinr() or (cached_official.get("usd_inr") if cached_official else None)

    mcap_info: Dict[str, Any] = {}
    if has_user_mcap:
        mcap_t = float(mcap_trillion_usd_input)
        mcap_lakh_cr = round(mcap_t * usdinr, 2) if usdinr else None
        mcap_info = {
            "mcap_trillion_usd": round(mcap_t, 3),
            "mcap_lakh_cr": mcap_lakh_cr,
            "mcap_cr": round(mcap_lakh_cr * 100000, 2) if mcap_lakh_cr else None,
            "date": "User Input",
            "source": "User Input (ASSUMPTION)",
        }
    else:
        mcap_info = _fetch_nse_total_market_cap()
        if not mcap_info and cached_official and cached_official.get("market_cap_trillion_usd"):
            mcap_info = {
                "mcap_trillion_usd": cached_official["market_cap_trillion_usd"],
                "mcap_lakh_cr": cached_official.get("market_cap_lakh_cr"),
                "mcap_cr": cached_official.get("market_cap_cr"),
                "date": cached_official.get("market_cap_date"),
                "source": f"{cached_official.get('source_mcap', 'NSE India')} (cached)",
            }

    gdp_info: Dict[str, Any] = {}
    if has_user_gdp:
        gdp_info = {
            "gdp_trillion_usd": round(float(gdp_trillion_usd_input), 3),
            "date": "User Input",
            "source": "User Input (ASSUMPTION)",
        }
    else:
        gdp_info = _fetch_official_india_gdp()
        if not gdp_info and cached_official and cached_official.get("gdp_trillion_usd"):
            gdp_info = {
                "gdp_trillion_usd": cached_official["gdp_trillion_usd"],
                "date": cached_official.get("gdp_date"),
                "source": f"{cached_official.get('source_gdp', 'World Bank / FRED')} (cached)",
            }

    mcap_t = mcap_info.get("mcap_trillion_usd")
    gdp_t = gdp_info.get("gdp_trillion_usd")
    if not mcap_t or not gdp_t or gdp_t <= 0:
        return {
            "market": "IN",
            "ratio_pct": None,
            "signal": "Not Available",
            "historical_mean": None,
            "market_cap_trillion_usd": mcap_t,
            "market_cap_lakh_cr": mcap_info.get("mcap_lakh_cr"),
            "market_cap_cr": mcap_info.get("mcap_cr"),
            "market_cap_date": mcap_info.get("date"),
            "gdp_trillion_usd": gdp_t,
            "gdp_lakh_cr": round(gdp_t * usdinr, 2) if (gdp_t and usdinr) else None,
            "gdp_date": gdp_info.get("date"),
            "usd_inr": usdinr,
            "formula": FORMULA_TEXT,
            "source_mcap": mcap_info.get("source") or "NSE India unavailable",
            "source_gdp": gdp_info.get("source") or "World Bank / FRED unavailable",
            "type_tag": "ASSUMPTION",
            "requires_user_input": True,
            "note": "Official NSE India / World Bank macro series temporarily unavailable — user inputs accepted as ASSUMPTION.",
            "updated_at": now.isoformat(),
        }

    ratio_pct = round((float(mcap_t) / float(gdp_t)) * 100.0, 1)
    mcap_lakh_cr = mcap_info.get("mcap_lakh_cr") or (round(float(mcap_t) * usdinr, 2) if usdinr else None)
    gdp_lakh_cr = round(float(gdp_t) * usdinr, 2) if usdinr else None
    type_tag = "ASSUMPTION" if (has_user_mcap or has_user_gdp) else "CALCULATED"

    payload = {
        "market": "IN",
        "ratio_pct": ratio_pct,
        "signal": _classify_india_ratio(ratio_pct),
        "historical_mean": None,
        "market_cap_trillion_usd": round(float(mcap_t), 3),
        "market_cap_lakh_cr": mcap_lakh_cr,
        "market_cap_cr": mcap_info.get("mcap_cr") or (round(mcap_lakh_cr * 100000, 2) if mcap_lakh_cr else None),
        "market_cap_date": mcap_info.get("date"),
        "gdp_trillion_usd": round(float(gdp_t), 3),
        "gdp_lakh_cr": gdp_lakh_cr,
        "gdp_date": gdp_info.get("date"),
        "usd_inr": usdinr,
        "formula": FORMULA_TEXT,
        "source_mcap": mcap_info.get("source"),
        "source_gdp": gdp_info.get("source"),
        "type_tag": type_tag,
        "requires_user_input": False,
        "note": (
            f"NSE Listed Market Cap (${float(mcap_t):.2f}T / ₹{mcap_lakh_cr or '--'} L Cr as of {mcap_info.get('date')}) "
            f"÷ India Nominal GDP (${float(gdp_t):.3f}T, {gdp_info.get('date')})."
        ),
        "updated_at": now.isoformat(),
    }

    if not has_user_mcap and not has_user_gdp and "cached" not in str(mcap_info.get("source", "")) and "cached" not in str(gdp_info.get("source", "")):
        db = SessionLocal()
        try:
            row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == "INDIA_BUFFETT_INDICATOR").first()
            if row:
                row.data_json = payload
                row.fetched_at = now
            else:
                db.add(MacroSeriesCache(series_id="INDIA_BUFFETT_INDICATOR", data_json=payload, fetched_at=now))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

    return payload
