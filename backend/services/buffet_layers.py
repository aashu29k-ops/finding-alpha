"""
Buffet Screener - Layer 1 / Layer 2 / Layer 3 Signal Engine
===========================================================
Layer 1  HARD FILTERS     : must pass ALL blocking checks (thresholds from buffet_config/*.json)
Layer 2  SCORECARD        : moat score + moat type, 30-day news & analyst sentiment, audit quality,
                            technical context (RSI, DMAs, MACD, Bollinger, 52W range, volume trend)
Layer 3  ENTRY / EXIT     : rule-based entry zone, stop-loss, targets, fundamental exit trigger

Status of each check: PASS | FAIL | NA (data unavailable - never invented)
Layer status           : PASS (all blocking checks pass) | FAIL (any blocking check fails)
                         | INCOMPLETE (no failures, but some blocking data is N/A)
Pipeline stage         : 0 = fails L1, 1 = passes L1, 2 = passes L1+L2, 3 = passes L1+L2+L3
Labels                 : FACT (reported / market data or arithmetic on it),
                         INTERPRETATION (judgement rules), ASSUMPTION (model inputs / estimates)
Educational research tool. Not investment advice.
"""

from __future__ import annotations

import logging
import math
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import yfinance as yf

from database import MacroSeriesCache, SessionLocal
from services.buffet_config import load_config

logger = logging.getLogger("buffet_layers")

TECH_TTL_HOURS = 6
SENT_TTL_HOURS = 6
_mem_lock = threading.Lock()
_MEM_CACHE: Dict[str, Dict[str, Any]] = {}

BULL_WORDS = {
    "beat", "beats", "surge", "surges", "jump", "jumps", "soar", "soars", "rally", "record",
    "upgrade", "upgraded", "raises", "raised", "strong", "growth", "outperform", "buy", "bullish",
    "expands", "wins", "approval", "rebound", "profit rises", "higher",
}
BEAR_WORDS = {
    "miss", "misses", "plunge", "plunges", "drop", "drops", "fall", "falls", "slump", "tumble",
    "downgrade", "downgraded", "cut", "cuts", "weak", "lawsuit", "probe", "investigation", "fraud",
    "recall", "warning", "warns", "bearish", "underperform", "sell", "loss", "losses", "lower",
    "resigns", "default", "pledge",
}


# ─── Small helpers ──────────────────────────────────────────────────────────

def _f(v: Any) -> Optional[float]:
    try:
        if v is None:
            return None
        x = float(v)
        return None if (math.isnan(x) or math.isinf(x)) else x
    except Exception:
        return None


def _fmt_money(v: Optional[float], market: str) -> str:
    if v is None:
        return "N/A"
    if market == "IN":
        cr = v / 1e7
        return f"\u20b9{cr:,.0f} Cr"
    a = abs(v)
    if a >= 1e12:
        return f"${v / 1e12:.2f}T"
    if a >= 1e9:
        return f"${v / 1e9:.2f}B"
    if a >= 1e6:
        return f"${v / 1e6:.1f}M"
    return f"${v:,.0f}"


def _fmt_px(v: Optional[float], sym: str) -> str:
    return f"{sym}{v:,.2f}" if v is not None else "N/A"


def _check(
    key: str,
    label: str,
    actual: Optional[float],
    display: str,
    threshold: str,
    status: str,
    tag: str = "REPORTED",
    blocking: bool = True,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "actual": round(actual, 4) if isinstance(actual, float) else actual,
        "display": display,
        "threshold": threshold,
        "status": status,           # PASS | FAIL | NA
        "pass": status == "PASS",
        "blocking": blocking,
        "tag": tag,
        "note": note,
    }


def _layer_status(checks: List[Dict[str, Any]]) -> str:
    blocking = [c for c in checks if c.get("blocking")]
    if any(c["status"] == "FAIL" for c in blocking):
        return "FAIL"
    if blocking and all(c["status"] == "PASS" for c in blocking):
        return "PASS"
    return "INCOMPLETE"


def _cache_get(key: str, ttl_hours: float) -> Optional[Dict[str, Any]]:
    now = datetime.utcnow()
    with _mem_lock:
        hit = _MEM_CACHE.get(key)
        if hit and now - hit["at"] < timedelta(hours=ttl_hours):
            return hit["data"]
    db = SessionLocal()
    try:
        row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == key).first()
        if row and row.fetched_at and now - row.fetched_at < timedelta(hours=ttl_hours):
            with _mem_lock:
                _MEM_CACHE[key] = {"at": row.fetched_at, "data": row.data_json}
            return row.data_json
    except Exception:
        pass
    finally:
        db.close()
    return None


def _cache_put(key: str, data: Dict[str, Any]) -> None:
    now = datetime.utcnow()
    with _mem_lock:
        _MEM_CACHE[key] = {"at": now, "data": data}
    db = SessionLocal()
    try:
        row = db.query(MacroSeriesCache).filter(MacroSeriesCache.series_id == key).first()
        if row:
            row.data_json = data
            row.fetched_at = now
        else:
            db.add(MacroSeriesCache(series_id=key, data_json=data, fetched_at=now))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


# ─── Market-cap size segment ───────────────────────────────────────────────

def market_cap_segment(market_cap: Optional[float], market: str, cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    m = "IN" if str(market).upper() in ("IN", "INDIA") else "US"
    cfg = cfg or load_config(m)
    mc = _f(market_cap)
    if mc is None or mc <= 0:
        return {"segment": None, "label": "N/A", "basis": "Market cap unavailable"}
    if m == "US":
        if mc >= cfg["segment_mega_usd"]:
            seg = "Mega Cap"
        elif mc >= cfg["segment_large_usd"]:
            seg = "Large Cap"
        elif mc >= cfg["segment_mid_usd"]:
            seg = "Mid Cap"
        elif mc >= cfg["segment_small_usd"]:
            seg = "Small Cap"
        else:
            seg = "Micro Cap"
        basis = (
            f"Mega ≥ ${cfg['segment_mega_usd'] / 1e9:,.0f}B · Large ≥ ${cfg['segment_large_usd'] / 1e9:,.0f}B · "
            f"Mid ≥ ${cfg['segment_mid_usd'] / 1e9:,.0f}B · Small ≥ ${cfg['segment_small_usd'] / 1e6:,.0f}M"
        )
    else:
        cr = mc / 1e7
        if cr >= cfg["segment_large_cr"]:
            seg = "Large Cap"
        elif cr >= cfg["segment_mid_cr"]:
            seg = "Mid Cap"
        elif cr >= cfg["segment_small_cr"]:
            seg = "Small Cap"
        else:
            seg = "Micro Cap"
        basis = (
            f"Large ≥ \u20b9{cfg['segment_large_cr']:,} Cr · Mid ≥ \u20b9{cfg['segment_mid_cr']:,} Cr · "
            f"Small ≥ \u20b9{cfg['segment_small_cr']:,} Cr (approx. AMFI cut-offs)"
        )
    return {"segment": seg, "label": seg, "basis": basis, "tag": "ASSUMPTION (segment cut-offs)"}


def classify_valuation(
    price: Optional[float],
    iv: Optional[float],
    mos_pct: Optional[float],
    cfg: Dict[str, Any],
    currency_symbol: str,
) -> Dict[str, Any]:
    """Classify equity valuation vs 3-Statement Intrinsic Value (ASSUMPTION)."""
    p = _f(price)
    v = _f(iv)
    if p is None or p <= 0 or v is None or v <= 0:
        return {
            "verdict": "N/A",
            "code": "NA",
            "label": "Valuation N/A",
            "price_vs_iv_pct": None,
            "margin_of_safety_pct": None,
            "summary": "Intrinsic value or market price unavailable",
            "tag": "ASSUMPTION",
        }

    mos = ((v - p) / v) * 100.0
    price_vs_iv = ((p - v) / v) * 100.0
    buy_mos = float(cfg.get("margin_of_safety", 0.30)) * 100.0

    if mos >= buy_mos:
        verdict = "UNDERVALUED"
        code = "DEEP_UNDERVALUED"
        label = f"Below Base Value (≥{buy_mos:g}% MoS; {mos:.1f}% below base IV)"
    elif mos >= 10.0:
        verdict = "UNDERVALUED"
        code = "UNDERVALUED"
        label = f"Below Base Value ({mos:.1f}% below base IV)"
    elif mos >= -10.0:
        verdict = "FAIRLY VALUED"
        code = "FAIR"
        label = f"Near Base Value ({price_vs_iv:+.1f}% vs base IV)"
    else:
        verdict = "OVERVALUED"
        code = "OVERVALUED"
        label = f"Above Base Value ({abs(price_vs_iv):.1f}% above base IV)"

    return {
        "verdict": verdict,
        "code": code,
        "label": label,
        "price_vs_iv_pct": round(price_vs_iv, 1),
        "margin_of_safety_pct": round(mos, 1),
        "summary": f"Price {_fmt_px(p, currency_symbol)} vs Base IV {_fmt_px(v, currency_symbol)} (≥{buy_mos:g}% MoS reference)",
        "non_advisory_note": "Price vs. base-case intrinsic value comparison only — not a buy/sell recommendation.",
        "tag": "ASSUMPTION",
    }


# ─── Technicals (Layer 2 context + Layer 3 entry) ───────────────────────────

def compute_technicals(symbol: str, force_refresh: bool = False) -> Optional[Dict[str, Any]]:
    key = f"TECH_{symbol.upper()}"
    if not force_refresh:
        cached = _cache_get(key, TECH_TTL_HOURS)
        if cached and _f(cached.get("last_close")) is not None:
            return cached
    try:
        hist = yf.Ticker(symbol).history(period="1y", interval="1d", auto_adjust=False)
    except Exception as exc:
        logger.warning(f"technicals history failed {symbol}: {exc}")
        return None
    if hist is None or hist.empty:
        return None
    hist = hist.dropna(subset=["Close"])
    if len(hist) < 30:
        return None

    close = hist["Close"].astype(float)
    high = hist["High"].astype(float)
    low = hist["Low"].astype(float)
    vol = hist["Volume"].fillna(0.0).astype(float)
    last = _f(close.iloc[-1])
    if last is None:
        return None

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi_series = 100 - (100 / (1 + rs))
    rsi = _f(rsi_series.iloc[-1])
    if rsi is None and _f(loss.iloc[-1]) == 0:
        rsi = 100.0

    def _sma(n: int) -> Optional[float]:
        return _f(close.rolling(n).mean().iloc[-1]) if len(close) >= n else None

    sma20, sma50, sma200 = _sma(20), _sma(50), _sma(200)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    macd_sig = macd_line.ewm(span=9, adjust=False).mean()
    macd_v, macd_s = _f(macd_line.iloc[-1]), _f(macd_sig.iloc[-1])

    std20 = _f(close.rolling(20).std().iloc[-1])
    bb_up = _f((sma20 + 2 * std20)) if (sma20 is not None and std20 is not None) else None
    bb_lo = _f((sma20 - 2 * std20)) if (sma20 is not None and std20 is not None) else None
    pct_b = _f(((last - bb_lo) / (bb_up - bb_lo) * 100.0)) if (bb_up is not None and bb_lo is not None and bb_up != bb_lo) else None

    hi52 = _f(high.max())
    lo52 = _f(low.min())
    support = _f(low.tail(60).min())
    v20 = _f(vol.tail(20).mean())
    v50 = _f(vol.tail(50).mean())
    vol_ratio = _f(v20 / v50) if (v20 and v50) else None
    vol_trend = "N/A" if vol_ratio is None else ("Rising" if vol_ratio > 1.10 else "Falling" if vol_ratio < 0.90 else "Stable")

    if rsi is None:
        label = "N/A"
    elif rsi < 30:
        label = "OVERSOLD"
    elif rsi > 70:
        label = "OVERBOUGHT"
    else:
        label = "NEUTRAL"

    pct_200 = _f((last / sma200 - 1) * 100.0) if sma200 else None
    pct_50 = _f((last / sma50 - 1) * 100.0) if sma50 else None
    pos_52w = _f((last - lo52) / (hi52 - lo52) * 100.0) if (hi52 is not None and lo52 is not None and hi52 > lo52) else None

    data = {
        "as_of": str(hist.index[-1].date()),
        "last_close": round(last, 2),
        "rsi14": round(rsi, 1) if rsi is not None else None,
        "label": label,
        "sma20": round(sma20, 2) if sma20 is not None else None,
        "sma50": round(sma50, 2) if sma50 is not None else None,
        "sma200": round(sma200, 2) if sma200 is not None else None,
        "pct_from_200dma": round(pct_200, 1) if pct_200 is not None else None,
        "pct_from_50dma": round(pct_50, 1) if pct_50 is not None else None,
        "macd": round(macd_v, 3) if macd_v is not None else None,
        "macd_signal": round(macd_s, 3) if macd_s is not None else None,
        "macd_state": None if (macd_v is None or macd_s is None) else ("Bullish" if macd_v > macd_s else "Bearish"),
        "bollinger_upper": round(bb_up, 2) if bb_up is not None else None,
        "bollinger_lower": round(bb_lo, 2) if bb_lo is not None else None,
        "bollinger_pct_b": round(pct_b, 1) if pct_b is not None else None,
        "high_52w": round(hi52, 2) if hi52 is not None else None,
        "low_52w": round(lo52, 2) if lo52 is not None else None,
        "position_52w_pct": round(pos_52w, 1) if pos_52w is not None else None,
        "support_60d": round(support, 2) if support is not None else None,
        "volume_trend": vol_trend,
        "volume_ratio_20_50": round(vol_ratio, 2) if vol_ratio is not None else None,
        "source": "Yahoo Finance daily OHLCV (split-adjusted Close)",
    }
    _cache_put(key, data)
    return data


# ─── 30-day news + analyst sentiment (Layer 2) ─────────────────────────────

def _score_text(text: str) -> int:
    t = text.lower()
    bull = sum(1 for w in BULL_WORDS if re.search(rf"\b{re.escape(w)}\b", t))
    bear = sum(1 for w in BEAR_WORDS if re.search(rf"\b{re.escape(w)}\b", t))
    return (1 if bull > bear else -1 if bear > bull else 0)


def compute_sentiment(symbol: str, force_refresh: bool = False) -> Dict[str, Any]:
    key = f"SENT30_V2_{symbol.upper()}"
    if not force_refresh:
        cached = _cache_get(key, SENT_TTL_HOURS)
        if cached:
            return cached

    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=30)).timestamp()
    articles: List[Dict[str, Any]] = []
    try:
        from services.news_summary import _fetch_yfinance_ticker_news
        for a in _fetch_yfinance_ticker_news(symbol, strict_headline_match=True) or []:
            if (a.get("published_ts") or 0) >= cutoff:
                articles.append(a)
    except Exception as exc:
        logger.warning(f"sentiment news failed {symbol}: {exc}")

    news_scores = [_score_text(a.get("title", "")) for a in articles]
    pos = sum(1 for s in news_scores if s > 0)
    neg = sum(1 for s in news_scores if s < 0)

    ups = downs = 0
    analyst_changes: List[Dict[str, Any]] = []
    try:
        ud = yf.Ticker(symbol).upgrades_downgrades
        if ud is not None and not ud.empty:
            for idx, row in ud.iterrows():
                try:
                    ts = idx.to_pydatetime()
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                except Exception:
                    continue
                if ts.timestamp() < cutoff:
                    continue
                action = str(row.get("Action", "")).lower()
                if action == "up":
                    ups += 1
                elif action == "down":
                    downs += 1
                if len(analyst_changes) < 5:
                    analyst_changes.append({
                        "date": ts.date().isoformat(),
                        "firm": str(row.get("Firm", "")),
                        "action": action,
                        "from_grade": str(row.get("FromGrade", "")),
                        "to_grade": str(row.get("ToGrade", "")),
                    })
    except Exception:
        pass

    has_data = bool(articles) or bool(ups or downs or analyst_changes)
    score = (pos - neg) + 2 * (ups - downs)
    if not has_data:
        label = "N/A"
    elif score >= 2:
        label = "Bullish"
    elif score <= -2:
        label = "Bearish"
    else:
        label = "Neutral"

    data = {
        "label": label,
        "score": score,
        "window": "Last 30 days",
        "news_count": len(articles),
        "news_positive": pos,
        "news_negative": neg,
        "analyst_upgrades": ups,
        "analyst_downgrades": downs,
        "analyst_changes": analyst_changes,
        "sources": [
            {
                "date": datetime.fromtimestamp(a["published_ts"], tz=timezone.utc).date().isoformat(),
                "source": a.get("source"),
                "title": a.get("title"),
                "url": a.get("url"),
            }
            for a in sorted(articles, key=lambda x: x.get("published_ts", 0), reverse=True)[:5]
        ],
        "holding_changes_note": "Promoter / institutional holding-change history not available from the free data source; not used.",
        "method": "Headline keyword polarity (+1/-1 per story) + 2 x (analyst upgrades - downgrades)",
        "as_of": now.date().isoformat(),
    }
    _cache_put(key, data)
    return data


# ─── Evidence-Backed Heuristic Moat Classification (Phase 3) ────────────────

MOAT_RUBRIC: List[Dict[str, str]] = [
    {
        "moat_type": "Intangible Assets",
        "required_evidence": "R&D/IP-intensive sector + R&D Intensity ≥ 8% of revenue + 5Y Avg ROIC ≥ 15%.",
    },
    {
        "moat_type": "Switching Costs",
        "required_evidence": "Mission-critical software/IT/equipment/workflow sector + 5Y Avg ROIC ≥ 15% + (Gross Margin 5Y Std ≤ 6.0% or FCF Conversion ≥ 70%).",
    },
    {
        "moat_type": "Network Effects",
        "required_evidence": "Platform/marketplace/exchange/payments sector + 5Y Avg ROIC ≥ 15% + FCF Conversion ≥ 70%.",
    },
    {
        "moat_type": "Brand",
        "required_evidence": "Consumer franchise sector ONLY (gross margin alone cannot qualify) + 5Y Gross Margin ≥ 40% + Gross Margin Std ≤ 4.5% + 5Y ROIC ≥ 15%.",
    },
    {
        "moat_type": "Cost Advantage",
        "required_evidence": "Low gross margin (< 35%) paired with 5Y Avg ROIC ≥ 15% and positive FCF conversion (unit-cost/scale edge).",
    },
    {
        "moat_type": "Scale",
        "required_evidence": "5Y Avg ROIC ≥ 15% backed by Stable/Expanding ROIC trend or FCF Conversion ≥ 65% without a narrower archetype.",
    },
]


def evaluate_heuristic_moat(model: Dict[str, Any]) -> Dict[str, Any]:
    """
    Evidence-backed heuristic moat classifier across Brand, Cost Advantage,
    Network Effects, Switching Costs, Intangible Assets, Scale, or None.
    Explicitly labeled HEURISTIC with quantitative evidence & published rubric.
    """
    hb = model.get("historical_baseline", {}) or {}
    moat = model.get("moat_analysis", {}) or {}
    score = int(moat.get("moat_score") or 0)
    txt = f"{model.get('sector') or ''} {model.get('industry') or ''}".lower()

    gm = _f(hb.get("gross_margin_rev_weighted_5y_pct")) or _f(hb.get("gross_margin_5y_pct"))
    gm_std = _f(hb.get("gross_margin_std_5y_pct"))
    roic = _f(hb.get("roic_5y_avg_pct"))
    roic_trend = hb.get("roic_trend") or "Insufficient Data"
    roic_delta = _f(hb.get("roic_trend_delta_pp"))
    rd_int = _f(hb.get("rd_intensity_pct"))
    reinv = _f(hb.get("reinvestment_rate_pct"))
    reinv_basis = hb.get("reinvestment_basis") or "Reinvestment Rate"
    fcf_conv = _f(hb.get("fcf_conversion_pct"))

    evidence = {
        "roic_5y_pct": roic,
        "roic_trend": roic_trend,
        "roic_trend_delta_pp": roic_delta,
        "gross_margin_5y_pct": gm,
        "gross_margin_std_5y_pct": gm_std,
        "rd_intensity_pct": rd_int,
        "reinvestment_rate_pct": reinv,
        "reinvestment_basis": reinv_basis,
        "fcf_conversion_pct": fcf_conv,
    }

    matched_types: List[str] = []
    reasons: List[str] = []

    has_roic_edge = roic is not None and roic >= 15.0
    if score >= 5 and has_roic_edge:
        if (
            any(k in txt for k in ("semiconductor", "pharma", "biotech", "medical", "aerospace", "software", "technology", "hardware", "drug", "chemical"))
            and rd_int is not None and rd_int >= 8.0
        ):
            matched_types.append("Intangible Assets")
            reasons.append(f"R&D intensity ({rd_int:.1f}% of rev) + 5Y ROIC ({roic:.1f}%) indicate IP/engineering barriers")

        if (
            any(k in txt for k in ("software", "information technology services", "it services", "semiconductor", "medical devices", "electronic design", "data processing", "enterprise"))
            and ((gm_std is not None and gm_std <= 6.0) or (fcf_conv is not None and fcf_conv >= 70.0) or (rd_int is not None and rd_int >= 6.0))
        ):
            matched_types.append("Switching Costs")
            reasons.append(f"Mission-critical platform/workflow ecosystem backed by {roic:.1f}% ROIC" + (f" and {fcf_conv:.1f}% FCF conversion" if fcf_conv is not None else ""))

        if (
            any(k in txt for k in ("internet content", "interactive media", "credit services", "financial data", "stock exchange", "internet retail", "marketplace", "payment"))
            and (fcf_conv is None or fcf_conv >= 65.0)
        ):
            matched_types.append("Network Effects")
            reasons.append(f"Two-sided platform/network economics supported by {roic:.1f}% 5Y ROIC")

        # Strict Brand Rule: consumer sector + high GM + stable GM + ROIC >= 15% (gross margin alone NEVER grants Brand)
        is_consumer = any(k in txt for k in (
            "consumer", "beverage", "household", "personal products", "apparel",
            "footwear", "luxury", "packaged foods", "tobacco", "confection", "restaurant", "fmcg",
        ))
        gm_stable = gm_std is not None and gm_std <= 4.5
        if is_consumer and gm is not None and gm >= 40.0 and gm_stable:
            matched_types.append("Brand")
            reasons.append(f"Consumer franchise with {gm:.1f}% 5Y gross margin (std {gm_std:.2f}%), {roic:.1f}% ROIC")

        if gm is not None and gm < 35.0 and (fcf_conv is None or fcf_conv >= 50.0):
            matched_types.append("Cost Advantage")
            reasons.append(f"Gross margin {gm:.1f}% paired with {roic:.1f}% ROIC reflects unit-cost efficiency")

        if not matched_types and (roic_trend in ("Stable", "Expanding") or (fcf_conv is not None and fcf_conv >= 65.0)):
            matched_types.append("Scale")
            reasons.append(f"{roic:.1f}% 5Y ROIC ({roic_trend} trend)" + (f" & {fcf_conv:.1f}% FCF conversion" if fcf_conv is not None else ""))

    if not matched_types:
        primary_type = "None"
        tier = "None"
        reason = (
            f"Heuristic score {score}/10 — insufficient quantitative moat evidence "
            f"(ROIC {f'{roic:.1f}%' if roic is not None else 'N/A'}, R&D {f'{rd_int:.1f}%' if rd_int is not None else 'N/A'}, FCF conv {f'{fcf_conv:.1f}%' if fcf_conv is not None else 'N/A'})."
        )
    else:
        primary_type = matched_types[0]
        tier = "Wide" if score >= 8 else ("Narrow" if score >= 5 else "None")
        reason = " | ".join(reasons)

    return {
        "is_heuristic": True,
        "label": "Heuristic Moat Assessment (0–10)",
        "score": score,
        "tier": tier,
        "primary_type": primary_type,
        "moat_types": matched_types or ["None"],
        "reason": reason,
        "evidence": evidence,
        "rubric": MOAT_RUBRIC,
        "type_tag": "HEURISTIC (CALCULATED + RULE)",
    }


def classify_moat_type(model: Dict[str, Any]) -> Dict[str, str]:
    res = evaluate_heuristic_moat(model)
    return {"type": res["primary_type"], "reason": res["reason"]}


# ─── Main evaluator ────────────────────────────────────────────────────────

def evaluate_buffet_layers(model: Dict[str, Any], force_refresh: bool = False) -> Dict[str, Any]:
    market = "IN" if model.get("market") == "IN" else "US"
    cfg = load_config(market)
    sym = model.get("currency_symbol") or ("\u20b9" if market == "IN" else "$")
    hb = model.get("historical_baseline", {}) or {}
    dcf = model.get("dcf_valuation", {}) or {}
    moat = model.get("moat_analysis", {}) or {}
    badge = model.get("verification_badge", {}) or {}
    is_fin = bool(model.get("is_financial"))
    price = _f(model.get("market_price"))
    mcap = _f(model.get("market_cap"))
    iv = _f(dcf.get("intrinsic_value_per_share"))
    mos = _f(dcf.get("margin_of_safety_pct"))
    min_5y = int(cfg["min_years_for_5y_avg"])
    min_10y = int(cfg["min_years_for_10y_avg"])

    segment = market_cap_segment(mcap, market, cfg)
    y1_check = model.get("year1_revenue_check") or {}
    if y1_check.get("withhold_verdict"):
        valuation = {
            "verdict": "WITHHELD",
            "code": "WITHHELD",
            "label": "Verdict Withheld (Year 1 Revenue Check Failed)",
            "price_vs_iv_pct": None,
            "margin_of_safety_pct": None,
            "summary": y1_check.get("warning") or "Year 1 revenue below YTD + guided remaining quarters.",
            "tag": "CALCULATED",
        }
    else:
        valuation = classify_valuation(price, iv, mos, cfg, sym)

    # ── LAYER 1: HARD FILTERS ────────────────────────────────────────────
    l1: List[Dict[str, Any]] = []

    min_mcap = float(cfg["min_market_cap_usd"]) if market == "US" else float(cfg["min_market_cap_cr"]) * 1e7
    l1.append(_check(
        "market_cap", "Market Cap", mcap,
        f"{_fmt_money(mcap, market)} · {segment['label']}",
        f"> {_fmt_money(min_mcap, market)}",
        "NA" if mcap is None else ("PASS" if mcap > min_mcap else "FAIL"),
        note=None if mcap is not None else "Market cap unavailable",
    ))

    def _avg_check(key: str, label: str, val: Any, years: Any, need: int, thr: float, note_extra: str = "") -> None:
        v, n = _f(val), int(years or 0)
        if v is None or n < need:
            l1.append(_check(key, label, v, "N/A" if v is None else f"{v:.1f}%", f"> {thr:g}%", "NA",
                             note=f"Only {n} fiscal year(s) of data; need ≥ {need}. {note_extra}".strip()))
        else:
            l1.append(_check(key, label, v, f"{v:.1f}% ({n}-FY avg)", f"> {thr:g}%",
                             "PASS" if v > thr else "FAIL", note=note_extra or None))

    _avg_check("roe_5y", "ROE (5Y avg)", hb.get("roe_5y_avg_pct"), hb.get("roe_5y_years"), min_5y, cfg["min_roe_5y"])
    roce_note = "ROIC = EBIT x (1 - tax) / (Debt + Equity - Cash); ROCE fallback EBIT / (Assets - Current Liab.)"
    _avg_check("roce_5y", "ROCE / ROIC (5Y avg)", hb.get("roic_5y_avg_pct"), hb.get("roic_5y_years"), min_5y, cfg["min_roce_5y"], roce_note)
    _avg_check("roce_10y", "ROCE / ROIC (10Y avg)", hb.get("roic_10y_avg_strict_pct"), hb.get("roic_10y_years"), min_10y, cfg["min_roce_10y"], roce_note)

    de = _f(hb.get("debt_to_equity"))
    if is_fin:
        l1.append(_check("de_ratio", "Debt / Equity", de, "N/A (financial)", f"≤ {cfg['max_de_ratio']:g}", "NA",
                         note="Leverage ratio not meaningful for banks / financials"))
    else:
        l1.append(_check("de_ratio", "Debt / Equity", de, "N/A" if de is None else f"{de:.2f}", f"≤ {cfg['max_de_ratio']:g}",
                         "NA" if de is None else ("PASS" if de <= float(cfg["max_de_ratio"]) else "FAIL")))

    ic = _f(hb.get("interest_coverage"))
    if is_fin:
        l1.append(_check("interest_coverage", "Interest Coverage", ic, "N/A (financial)", f"> {cfg['min_interest_coverage']:g}x", "NA",
                         note="Interest is a core operating cost for lenders; not meaningful"))
    elif hb.get("debt_free"):
        l1.append(_check("interest_coverage", "Interest Coverage", None, "No interest-bearing debt", f"> {cfg['min_interest_coverage']:g}x",
                         "PASS", note="Debt-free with positive EBIT"))
    else:
        l1.append(_check("interest_coverage", "Interest Coverage", ic, "N/A" if ic is None else f"{ic:.1f}x",
                         f"> {cfg['min_interest_coverage']:g}x",
                         "NA" if ic is None else ("PASS" if ic > float(cfg["min_interest_coverage"]) else "FAIL")))

    rg = _f(hb.get("revenue_cagr_5y_pct"))
    l1.append(_check("sales_growth_5y", "Sales Growth (5Y CAGR)", rg, "N/A" if rg is None else f"{rg:.1f}%",
                     f"> {cfg['min_sales_growth_5y']:g}%",
                     "NA" if rg is None else ("PASS" if rg > float(cfg["min_sales_growth_5y"]) else "FAIL")))

    pg = _f(hb.get("net_income_cagr_5y_pct"))
    pg_thr = float(cfg["min_eps_growth_5y"] if market == "US" else cfg["min_profit_growth_5y"])
    l1.append(_check(
        "profit_growth_5y",
        "EPS / Net Income Growth (5Y CAGR)" if market == "US" else "Profit Growth (5Y CAGR)",
        pg, "N/A" if pg is None else f"{pg:.1f}%", f"> {pg_thr:g}%",
        "NA" if pg is None else ("PASS" if pg > pg_thr else "FAIL"),
        note=("Net income CAGR used as EPS proxy (as-reported share counts are not split-adjusted)" if market == "US"
              else ("CAGR needs positive start & end profits" if pg is None else None)),
    ))

    if market == "IN":
        nse_shp: Dict[str, Any] = {}
        try:
            from services.filing_thesis import get_nse_shareholding_snapshot
            nse_shp = get_nse_shareholding_snapshot(model["symbol"], force_refresh=force_refresh)
        except Exception:
            nse_shp = {}

        pledged_pct = _f(nse_shp.get("promoter_pledged_pct"))
        disclosed_flag = nse_shp.get("promoter_pledged_disclosed")
        shp_date = nse_shp.get("as_of_date")
        if nse_shp.get("promoter_holding_pct") is not None and model.get("promoter_holding_pct") is None:
            model["promoter_holding_pct"] = nse_shp.get("promoter_holding_pct")

        if pledged_pct is not None:
            l1.append(_check(
                "promoter_pledged", "Promoter Pledged %", pledged_pct,
                f"{pledged_pct:.2f}% (Promoter {nse_shp.get('promoter_holding_pct')}% · {shp_date or 'NSE'})",
                f"= {cfg['max_promoter_pledged_pct']:g}%",
                "PASS" if pledged_pct <= float(cfg["max_promoter_pledged_pct"]) else "FAIL",
                blocking=bool(cfg.get("india_pledge_blocks_pass", False)),
                tag="REPORTED",
                note=f"Sourced from NSE India Official Shareholding XBRL ({shp_date or 'latest'})",
            ))
        elif disclosed_flag is True:
            l1.append(_check(
                "promoter_pledged", "Promoter Pledged %", None, "Pledged (see XBRL)",
                f"= {cfg['max_promoter_pledged_pct']:g}%", "FAIL",
                blocking=bool(cfg.get("india_pledge_blocks_pass", False)),
                tag="REPORTED",
                note="NSE Shareholding XBRL indicates promoter encumbrance/pledging; review XBRL filing.",
            ))
        else:
            l1.append(_check(
                "promoter_pledged", "Promoter Pledged %", None, "Data N/A",
                f"= {cfg['max_promoter_pledged_pct']:g}%", "NA",
                blocking=bool(cfg.get("india_pledge_blocks_pass", False)),
                note="NSE shareholding XBRL pledge flag unavailable; check NSE/BSE shareholding tab.",
            ))
    else:
        l1.append(_check("promoter_pledged", "Promoter Pledging", None, "Not applicable", "-", "NA", blocking=False,
                         note="Pledging data not available for US"))

    buy_zone = round(iv * (1 - float(cfg["margin_of_safety"])), 2) if iv else None
    if iv is None or price is None:
        l1.append(_check("margin_of_safety", "Price ≤ 0.7 x Base Intrinsic Value", mos, "N/A",
                         f"MoS ≥ {cfg['margin_of_safety'] * 100:g}%", "NA", tag="ASSUMPTION",
                         note="Base intrinsic value could not be computed or was withheld"))
    else:
        l1.append(_check(
            "margin_of_safety", f"Price ≤ {1 - cfg['margin_of_safety']:.2f} x Base Intrinsic Value", mos,
            f"MoS {mos:.1f}% · {_fmt_px(price, sym)} vs ≤ {_fmt_px(buy_zone, sym)}",
            f"MoS ≥ {cfg['margin_of_safety'] * 100:g}%",
            "PASS" if price <= buy_zone else "FAIL", tag="ASSUMPTION",
            note=f"IV method: {dcf.get('iv_method') or 'N/A'} (comparison only; not advice)",
        ))

    l1_status = _layer_status(l1)
    l1_failed_items = [
        {"key": c["key"], "label": c["label"], "display": c["display"], "threshold": c["threshold"], "note": c.get("note")}
        for c in l1 if c["status"] == "FAIL"
    ]
    l1_na_items = [
        {"key": c["key"], "label": c["label"], "display": c["display"], "threshold": c["threshold"], "note": c.get("note")}
        for c in l1 if c["status"] == "NA" and c.get("blocking")
    ]
    if l1_failed_items:
        fail_desc = ", ".join(f"{f['label']} ({f['display']} vs {f['threshold']})" for f in l1_failed_items)
        l1_summary_line = f"{len(l1_failed_items)} criterion(a) failed: {fail_desc}."
    elif l1_na_items:
        na_desc = ", ".join(n["label"] for n in l1_na_items)
        l1_summary_line = f"0 failures; {len(l1_na_items)} blocking criterion(a) incomplete ({na_desc})."
    else:
        l1_summary_line = "All blocking Buffett-style quality screen criteria passed."
    l1_failed_summary = {
        "failed_count": len(l1_failed_items),
        "na_blocking_count": len(l1_na_items),
        "failed_checks": l1_failed_items,
        "na_checks": l1_na_items,
        "summary_line": l1_summary_line,
    }

    # ── LAYER 2: SCORECARD & HEURISTIC MOAT ──────────────────────────────
    tech = compute_technicals(model["symbol"], force_refresh=force_refresh)
    sent = compute_sentiment(model["symbol"], force_refresh=force_refresh)
    moat_assessment = evaluate_heuristic_moat(model)
    moat_type = {"type": moat_assessment["primary_type"], "reason": moat_assessment["reason"]}
    moat_score = moat_assessment["score"]

    l2: List[Dict[str, Any]] = []
    l2.append(_check("moat_score", "Moat Score (0-10)", _f(moat_score),
                     "N/A" if moat_score is None else f"{moat_score}/10 · {moat_type['type']}",
                     f"≥ {cfg['layer2_min_moat_score']}", "NA" if moat_score is None else
                     ("PASS" if moat_score >= int(cfg["layer2_min_moat_score"]) else "FAIL"),
                     tag="ASSUMPTION", note=moat_type["reason"]))
    s_label = sent.get("label", "N/A")
    l2.append(_check("sentiment", "Headline Tone & Analyst Activity (30D)", _f(sent.get("score")),
                     f"{s_label} (score {sent.get('score', 0):+d}; {sent.get('news_count', 0)} ticker-matched stories, "
                     f"{sent.get('analyst_upgrades', 0)}↑/{sent.get('analyst_downgrades', 0)}↓ ratings)",
                     "Descriptive context", "NA" if s_label == "N/A" else ("FAIL" if s_label == "Bearish" else "PASS"),
                     tag="CALCULATED",
                     note="No ticker-matched headlines or rating changes in last 30 days" if s_label == "N/A"
                     else "Descriptive tone & analyst activity only (not an investment signal)"))
    a_status = badge.get("status") or "NOT_AVAILABLE"
    l2.append(_check("audit_quality", "Reconciliation Checks", None,
                     f"{a_status} · BS {badge.get('balance_sheet_check', 'N/A')} · CF {badge.get('cash_flow_check', 'N/A')}",
                     "CHECKS_PASSED or PARTIAL_CHECKS", "PASS" if a_status in ("CHECKS_PASSED", "PARTIAL_CHECKS", "VERIFIED", "PARTIAL") else
                     ("FAIL" if a_status in ("CHECK_WARNING", "WARNING") else "NA"),
                     tag="CALCULATED"))
    if tech:
        l2.append(_check("technical_position", "Technical Position (context)", _f(tech.get("rsi14")),
                         f"{tech['label']} · RSI {tech.get('rsi14')} · {tech.get('pct_from_200dma'):+.1f}% vs 200 DMA"
                         if tech.get("pct_from_200dma") is not None else f"{tech['label']} · RSI {tech.get('rsi14')}",
                         "Informational", "PASS" if tech["label"] != "N/A" else "NA", blocking=False,
                         note=f"MACD {tech.get('macd_state')}, volume {tech.get('volume_trend')}, as of {tech.get('as_of')}"))
    else:
        l2.append(_check("technical_position", "Technical Position (context)", None, "N/A", "Informational", "NA",
                         blocking=False, note="Price history unavailable"))
    l2_status = _layer_status(l2)

    # ── LAYER 3: ENTRY / EXIT ───────────────────────────────────────────
    l3: List[Dict[str, Any]] = []
    rsi = _f(tech.get("rsi14")) if tech else None
    sma50 = _f(tech.get("sma50")) if tech else None
    support = _f(tech.get("support_60d")) if tech else None
    prox = float(cfg["layer3_support_proximity_pct"])

    l3.append(_check("entry_valuation", "Price ≤ Buy Zone (0.7 x IV)", price,
                     "N/A" if (price is None or buy_zone is None) else f"{_fmt_px(price, sym)} vs ≤ {_fmt_px(buy_zone, sym)}",
                     "Price ≤ buy zone", "NA" if (price is None or buy_zone is None) else
                     ("PASS" if price <= buy_zone else "FAIL"), tag="ASSUMPTION"))
    l3.append(_check("entry_rsi", "Not Overbought (RSI 14)", rsi, "N/A" if rsi is None else f"RSI {rsi:.1f}",
                     f"< {cfg['layer3_max_rsi']:g}", "NA" if rsi is None else ("PASS" if rsi < float(cfg["layer3_max_rsi"]) else "FAIL")))
    near_50 = (abs(price / sma50 - 1) * 100.0 <= prox) if (price and sma50) else None
    near_sup = ((price / support - 1) * 100.0 <= prox) if (price and support) else None
    if near_50 is None and near_sup is None:
        l3.append(_check("entry_support", "Near Support or 50 DMA", None, "N/A", f"within {prox:g}%", "NA"))
    else:
        parts = []
        if sma50:
            parts.append(f"{(price / sma50 - 1) * 100:+.1f}% vs 50 DMA {_fmt_px(sma50, sym)}")
        if support:
            parts.append(f"{(price / support - 1) * 100:+.1f}% vs 60D support {_fmt_px(support, sym)}")
        l3.append(_check("entry_support", "Near Support or 50 DMA", None, " · ".join(parts), f"within {prox:g}%",
                         "PASS" if (near_50 or near_sup) else "FAIL"))

    latest_roce = _f(hb.get("roic_latest_pct"))
    exit_thr = float(cfg["exit_min_roce"])
    exit_triggered = latest_roce is not None and latest_roce < exit_thr
    l3.append(_check("exit_trigger", "No Fundamental Exit Trigger", latest_roce,
                     "N/A" if latest_roce is None else f"Latest FY ROCE/ROIC {latest_roce:.1f}%",
                     f"ROCE ≥ {exit_thr:g}%" + (" & no pledging" if market == "IN" else ""),
                     "NA" if latest_roce is None else ("FAIL" if exit_triggered else "PASS"),
                     note="Pledging cannot be monitored with the free data source" if market == "IN" else None))
    l3_status = _layer_status(l3)

    # Entry / stop / target levels (formulas shown; never invented)
    levels: Dict[str, Any] = {"available": False}
    if iv and price:
        entry_ref = min(price, buy_zone) if buy_zone else price
        pct_stop = entry_ref * (1 - float(cfg["stop_loss_pct"]) / 100.0)
        sup_stop = support * (1 - float(cfg["stop_below_support_pct"]) / 100.0) if support else None
        candidates = [s for s in (pct_stop, sup_stop) if s is not None and s < entry_ref]
        stop = max(candidates) if candidates else pct_stop
        t1 = iv * float(cfg["target1_iv_multiple"])
        t2 = iv * float(cfg["target2_iv_multiple"])
        rr = ((t1 - entry_ref) / (entry_ref - stop)) if (entry_ref > stop and t1 > entry_ref) else None
        levels = {
            "available": True,
            "entry_reference": round(entry_ref, 2),
            "buy_zone_max": buy_zone,
            "stop_loss": round(stop, 2),
            "stop_method": "below 60D support" if (sup_stop is not None and stop == sup_stop) else f"{cfg['stop_loss_pct']:g}% below entry",
            "target_1": round(t1, 2),
            "target_2": round(t2, 2),
            "risk_reward_t1": round(rr, 2) if rr is not None else None,
            "formulas": {
                "entry": f"Entry ref = min(Price, {1 - cfg['margin_of_safety']:.2f} x IV); act only if RSI < {cfg['layer3_max_rsi']:g} and price within {prox:g}% of 50 DMA or support",
                "stop": f"Stop = tighter (higher) of [60D support x (1 - {cfg['stop_below_support_pct']:g}%)] and [Entry x (1 - {cfg['stop_loss_pct']:g}%)]",
                "target_1": f"Target 1 = {cfg['target1_iv_multiple']:g} x IV",
                "target_2": f"Target 2 = {cfg['target2_iv_multiple']:g} x IV",
                "exit": f"Fundamental exit if latest ROCE/ROIC < {exit_thr:g}%" + (" or promoter pledging appears" if market == "IN" else ""),
            },
            "tag": "ASSUMPTION (rule-based levels on model IV)",
        }
        if not support:
            levels["note"] = "Support level unavailable - stop uses % rule only"
    else:
        levels["note"] = "Data too weak for entry/stop/target levels (intrinsic value or price unavailable)"

    if exit_triggered:
        signal = "EXIT TRIGGER"
    elif l3_status == "PASS":
        signal = "ENTRY ZONE"
    elif any(c["key"] == "entry_valuation" and c["status"] == "FAIL" for c in l3):
        signal = "WAIT · ABOVE BUY ZONE"
    elif l3_status == "FAIL":
        signal = "WAIT · TIMING"
    else:
        signal = "INSUFFICIENT DATA"

    stage = 0
    if l1_status == "PASS":
        stage = 1
        if l2_status == "PASS":
            stage = 2
            if l3_status == "PASS":
                stage = 3

    def _summ(checks: List[Dict[str, Any]]) -> Dict[str, int]:
        return {
            "passed": sum(1 for c in checks if c["status"] == "PASS"),
            "failed": sum(1 for c in checks if c["status"] == "FAIL"),
            "na": sum(1 for c in checks if c["status"] == "NA"),
            "total": len(checks),
        }

    # ── 4 SEPARATE UNCOMBINED RATINGS (Phase 3: Quality vs. Valuation) ────
    roe_5y = _f(hb.get("roe_5y_avg_pct"))
    roic_5y = _f(hb.get("roic_5y_avg_pct"))
    op_m = _f(hb.get("operating_margin_ttm_pct"))
    fcf_conv = _f(hb.get("fcf_conversion_pct"))
    bq_signals = sum([
        1 if (roe_5y is not None and roe_5y > 15.0) else 0,
        1 if (roic_5y is not None and roic_5y > 15.0) else 0,
        1 if (op_m is not None and op_m >= 15.0) else 0,
        1 if (fcf_conv is not None and fcf_conv >= 70.0) else 0,
        1 if (rg is not None and rg > 10.0) else 0,
    ])
    bq_rating = "Incomplete" if (roe_5y is None and roic_5y is None) else ("Strong" if bq_signals >= 4 else "Moderate" if bq_signals >= 2 else "Weak")
    roic_tr = hb.get("roic_trend") or "Insufficient Data"
    bq_evidence = [
        f"5Y Avg ROE: {f'{roe_5y:.1f}%' if roe_5y is not None else 'N/A'}",
        f"5Y Avg ROIC: {f'{roic_5y:.1f}% ({roic_tr})' if roic_5y is not None else 'N/A'}",
        f"TTM Op Margin: {f'{op_m:.1f}%' if op_m is not None else 'N/A'} · 5Y Sales CAGR: {f'{rg:.1f}%' if rg is not None else 'N/A'}",
        f"5Y FCF Conversion: {f'{fcf_conv:.1f}%' if fcf_conv is not None else 'N/A'}",
    ]

    cash_tot = _f(dcf.get("cash_and_equivalents"))
    debt_tot = _f(dcf.get("total_debt"))
    curr_r = _f(hb.get("current_ratio"))
    fh_signals = sum([
        1 if (is_fin or (de is not None and de <= 0.5)) else 0,
        1 if (is_fin or hb.get("debt_free") or (ic is not None and ic > 4.0)) else 0,
        1 if (curr_r is not None and curr_r >= 1.2) else 0,
        1 if (cash_tot is not None and debt_tot is not None and cash_tot >= debt_tot) else 0,
    ])
    fh_rating = "Incomplete" if (not is_fin and de is None and curr_r is None) else ("Strong" if fh_signals >= 3 else "Moderate" if fh_signals >= 2 else "Weak")
    fh_evidence = [
        f"Debt / Equity: {f'{de:.2f}x' if de is not None else ('N/A (Financial)' if is_fin else 'N/A')}",
        f"Interest Coverage: {'Debt-Free' if hb.get('debt_free') else (f'{ic:.1f}x' if ic is not None else 'N/A')}",
        f"Current Ratio: {f'{curr_r:.2f}x' if curr_r is not None else 'N/A'}",
        f"Net Cash Position: {'Net Cash' if (cash_tot or 0) >= (debt_tot or 0) else 'Net Debt'}",
    ]

    val_range = model.get("valuation_range") or {}
    val_code = valuation.get("verdict")
    val_sep_rating = (
        "Withheld" if val_code == "WITHHELD"
        else "Below Base Value" if val_code == "UNDERVALUED"
        else "Near Base Value" if val_code == "FAIRLY VALUED"
        else "Above Base Value" if val_code == "OVERVALUED"
        else "Not Available"
    )
    val_evidence = [
        f"Price vs Base IV: {_fmt_px(price, sym)} vs {_fmt_px(iv, sym)}" if (price and iv) else "Price or Base IV unavailable",
        f"Margin of Safety: {mos:.1f}%" if mos is not None else "MoS: N/A",
        (
            f"Bear–Bull Range: {_fmt_px(val_range.get('range_low'), sym)} – {_fmt_px(val_range.get('range_high'), sym)}"
            if val_range.get("range_low") and val_range.get("range_high")
            else f"Basis: {dcf.get('iv_method') or 'N/A'}"
        ),
    ]

    separate_ratings = {
        "combined_verdict_note": "Dimensions are evaluated independently and never combined into a buy/sell verdict.",
        "business_quality": {"label": "Business Quality", "rating": bq_rating, "score": bq_signals, "max_score": 5, "evidence": bq_evidence, "type_tag": "CALCULATED"},
        "financial_health": {"label": "Financial Health", "rating": fh_rating, "score": fh_signals, "max_score": 4, "evidence": fh_evidence, "type_tag": "CALCULATED"},
        "economic_moat": {
            "label": "Economic Moat (Heuristic)",
            "rating": f"{moat_assessment['tier']} ({moat_assessment['primary_type']})",
            "score": moat_assessment["score"],
            "max_score": 10,
            "is_heuristic": True,
            "primary_type": moat_assessment["primary_type"],
            "moat_types": moat_assessment["moat_types"],
            "evidence": moat_assessment["evidence"],
            "reason": moat_assessment["reason"],
            "type_tag": "HEURISTIC",
        },
        "valuation": {
            "label": "Valuation (Price vs. Base Value)",
            "rating": val_sep_rating,
            "verdict_code": val_code,
            "mos_pct": mos,
            "evidence": val_evidence,
            "non_advisory_note": "Separate valuation comparison — not a buy/sell recommendation. Educational research only.",
            "type_tag": "ASSUMPTION",
        },
    }

    return {
        "market": market,
        "screen_name": "Buffett-style quality screen",
        "config_file": f"buffet_config/config_{'us' if market == 'US' else 'india'}.json",
        "market_cap_segment": segment,
        "valuation": valuation,
        "separate_ratings": separate_ratings,
        "moat_assessment": moat_assessment,
        "layer1": {
            "name": "Buffett-style Quality Screen — Hard Filters",
            "status": l1_status,
            "pass": l1_status == "PASS",
            "counts": _summ(l1),
            "failed_summary": l1_failed_summary,
            "checks": l1,
        },
        "layer2": {
            "name": "Quality & Heuristic Moat Scorecard", "status": l2_status, "pass": l2_status == "PASS", "counts": _summ(l2), "checks": l2,
            "moat_type": moat_type["type"], "moat_reason": moat_type["reason"], "sentiment": sent, "technicals": tech,
            "gated_by_layer1": l1_status != "PASS",
        },
        "layer3": {
            "name": "Rule-Based Timing & Exit Triggers", "status": l3_status, "pass": l3_status == "PASS", "counts": _summ(l3), "checks": l3,
            "signal": signal, "levels": levels, "gated_by_layer2": stage < 2,
        },
        "pipeline_stage": stage,
        "pipeline_label": ["Fails Quality Screen (L1)", "Quality Screen survivor (L1)", "Scorecard survivor (L2)", "Timing criteria met (L3)"][stage],
        "data_date": tech.get("as_of") if tech else None,
        "latest_filing_date": badge.get("latest_filing_date"),
        "disclaimer": "Educational research tool. Not investment advice. Do your own research.",
    }
