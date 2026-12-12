"""
India Macro Indicators Service (Finding Alpha)
===============================================
Computes the live India Buffett Indicator:
  India Buffett Indicator = (Total Market Capitalization of Indian Listed Companies (BSE/NSE) / India's Nominal GDP) * 100

Real data sources:
  - Total Market Cap : Official NSE India Market Cap feed (marketCapinTRDollars / marketCapinLACCRRupees)
  - India Nominal GDP: FRED / World Bank series MKTGDPINA646NWDB (current USD)
  - FX Reference     : Yahoo Finance INR=X (USD/INR) for INR Lakh Crore GDP context
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

import requests

from database import MacroSeriesCache, SessionLocal

logger = logging.getLogger("india_macro")

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
})

NSE_MARKET_STATUS_URL = "https://www.nseindia.com/api/marketStatus"
FRED_INDIA_GDP_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MKTGDPINA646NWDB"
YF_USDINR_URL = "https://query1.finance.yahoo.com/v8/finance/chart/INR=X?interval=1d&range=5d"
CACHE_ID = "INDIA_BUFFETT_INDICATOR"
CACHE_TTL_HOURS = 6
FORMULA_TEXT = "India Buffett Indicator = (Total Market Cap of Indian Listed Companies (BSE/NSE) ÷ India's Nominal GDP) × 100"


def _fetch_nse_total_mcap() -> Optional[Dict[str, Any]]:
    try:
        r = _HTTP_SESSION.get(NSE_MARKET_STATUS_URL, timeout=10)
        if r.status_code != 200:
            return None
        mc = (r.json() or {}).get("marketcap") or {}
        mcap_tr_usd = mc.get("marketCapinTRDollars")
        mcap_cr = mc.get("marketCapinCRRupees")
        mcap_lakh_cr = mc.get("marketCapinLACCRRupees")
        if not mcap_tr_usd and mcap_cr:
            mcap_tr_usd = None
        if mcap_tr_usd:
            return {
                "mcap_trillion_usd": round(float(mcap_tr_usd), 3),
                "mcap_cr": round(float(mcap_cr), 2) if mcap_cr else None,
                "mcap_lakh_cr": round(float(mcap_lakh_cr), 2) if mcap_lakh_cr else None,
                "date": mc.get("timeStamp") or datetime.utcnow().strftime("%d-%b-%Y"),
            }
    except Exception as exc:
        logger.warning(f"NSE marketStatus fetch failed: {exc}")
    return None


WORLD_BANK_INDIA_GDP_URL = "https://api.worldbank.org/v2/country/IND/indicator/NY.GDP.MKTP.CD?format=json&per_page=10"


def _fetch_india_nominal_gdp() -> Optional[Dict[str, Any]]:
    # Primary: World Bank Official India GDP (current USD)
    try:
        rw = _HTTP_SESSION.get(WORLD_BANK_INDIA_GDP_URL, timeout=15)
        if rw.status_code == 200:
            data = rw.json()
            if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
                for entry in data[1]:
                    if entry.get("value"):
                        return {
                            "gdp_trillion_usd": round(float(entry["value"]) / 1e12, 3),
                            "gdp_date": str(entry.get("date") or "Latest"),
                        }
    except Exception as exc:
        logger.warning(f"World Bank India GDP fetch failed: {exc}")

    # Fallback: FRED MKTGDPINA646NWDB
    try:
        r = _HTTP_SESSION.get(FRED_INDIA_GDP_URL, timeout=20)
        if r.status_code != 200:
            return None
        lines = [ln.strip() for ln in r.text.splitlines() if ln.strip() and not ln.startswith("observation_date")]
        for ln in reversed(lines):
            parts = ln.split(",")
            if len(parts) == 2 and parts[1] not in ("", "."):
                gdp_usd = float(parts[1])
                return {
                    "gdp_trillion_usd": round(gdp_usd / 1e12, 3),
                    "gdp_date": parts[0],
                }
    except Exception as exc:
        logger.warning(f"FRED India GDP fetch failed: {exc}")
    return None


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


def get_india_buffett_indicator(force_refresh: bool = False) -> Dict[str, Any]:
    """Return live India Buffett Indicator (NSE/BSE Total Market Cap / India Nominal GDP × 100)."""
    now = datetime.utcnow()
    stale_fallback: Optional[Dict[str, Any]] = None

    db = SessionLocal()
    try:
        row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == CACHE_ID).first()
        if row and row.data_json:
            stale_fallback = row.data_json
            if not force_refresh and row.fetched_at and (now - row.fetched_at < timedelta(hours=CACHE_TTL_HOURS)):
                return row.data_json
    finally:
        db.close()

    mcap_info = _fetch_nse_total_mcap()
    gdp_info = _fetch_india_nominal_gdp()
    usdinr = _fetch_usdinr() or (stale_fallback.get("usd_inr") if stale_fallback else None)

    if not mcap_info or not gdp_info:
        if stale_fallback:
            return stale_fallback
        return {
            "market": "IN",
            "ratio_pct": None,
            "signal": "Unavailable",
            "historical_mean": 85.0,
            "market_cap_trillion_usd": None,
            "market_cap_lakh_cr": None,
            "market_cap_cr": None,
            "market_cap_date": None,
            "gdp_trillion_usd": gdp_info["gdp_trillion_usd"] if gdp_info else None,
            "gdp_lakh_cr": None,
            "gdp_date": gdp_info["gdp_date"] if gdp_info else None,
            "usd_inr": usdinr,
            "formula": FORMULA_TEXT,
            "source_mcap": "NSE India Official Market Cap",
            "source_gdp": "FRED / World Bank (MKTGDPINA646NWDB)",
            "note": "India Market Cap or Nominal GDP feed temporarily unreachable.",
        }

    mcap_t = mcap_info["mcap_trillion_usd"]
    gdp_t = gdp_info["gdp_trillion_usd"]
    ratio_pct = round((mcap_t / gdp_t) * 100.0, 1) if gdp_t else None
    gdp_lakh_cr = round(gdp_t * usdinr, 2) if (gdp_t and usdinr) else None

    if ratio_pct is None:
        signal = "Unavailable"
    elif ratio_pct > 130.0:
        signal = "Significantly Overvalued"
    elif ratio_pct >= 105.0:
        signal = "Modestly Overvalued"
    elif ratio_pct >= 80.0:
        signal = "Fair Valued"
    else:
        signal = "Undervalued"

    payload: Dict[str, Any] = {
        "market": "IN",
        "ratio_pct": ratio_pct,
        "signal": signal,
        "historical_mean": 85.0,
        "market_cap_trillion_usd": mcap_t,
        "market_cap_lakh_cr": mcap_info.get("mcap_lakh_cr"),
        "market_cap_cr": mcap_info.get("mcap_cr"),
        "market_cap_date": mcap_info.get("date"),
        "gdp_trillion_usd": gdp_t,
        "gdp_lakh_cr": gdp_lakh_cr,
        "gdp_date": gdp_info.get("gdp_date"),
        "usd_inr": usdinr,
        "formula": FORMULA_TEXT,
        "source_mcap": "NSE India Official Market Cap",
        "source_gdp": "FRED / World Bank (MKTGDPINA646NWDB)",
        "note": (
            f"NSE Listed Market Cap (${mcap_t:.2f}T / ₹{mcap_info.get('mcap_lakh_cr')} L Cr as of {mcap_info.get('date')}) "
            f"÷ India Nominal GDP (${gdp_t:.3f}T, {gdp_info.get('gdp_date')})."
        ),
        "updated_at": now.isoformat(),
    }

    db = SessionLocal()
    try:
        existing = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == CACHE_ID).first()
        if existing:
            existing.data_json = payload
            existing.fetched_at = now
        else:
            db.add(MacroSeriesCache(series_id=CACHE_ID, data_json=payload, fetched_at=now))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()

    return payload
