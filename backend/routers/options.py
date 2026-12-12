"""
Finding Alpha - Advanced Options Flow & Positioning Router
Computes Black-Scholes Greeks, Net Gamma Exposure (GEX), Call/Put Walls,
and Open-Interest-weighted Portfolio Greeks across active options chains.
"""
from fastapi import APIRouter, Query, HTTPException
from typing import Optional, List, Dict, Any
import math
import concurrent.futures
from datetime import datetime
from scipy.stats import norm
import yfinance as yf
from providers import cache_get, cache_set, get_providers

router = APIRouter()
_finviz, _yf = get_providers()

RISK_FREE_RATE = 0.045  # Standard 4.5% risk-free rate


def black_scholes_greeks(S: float, K: float, T: float, r: float, sigma: float, option_type: str = "call") -> Dict[str, float]:
    """Calculate Black-Scholes analytical Greeks."""
    try:
        if T <= 0:
            T = 0.5 / 365.0
        if sigma <= 0 or math.isnan(sigma):
            return {}
        if S <= 0 or K <= 0:
            return {}

        sqrt_T = math.sqrt(T)
        d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * sqrt_T)
        d2 = d1 - sigma * sqrt_T
        pdf_d1 = norm.pdf(d1)

        gamma = pdf_d1 / (S * sigma * sqrt_T)
        vega = (S * pdf_d1 * sqrt_T) / 100.0

        if option_type == "call":
            delta = norm.cdf(d1)
            theta = (-(S * pdf_d1 * sigma) / (2.0 * sqrt_T) - r * K * math.exp(-r * T) * norm.cdf(d2)) / 365.0
            price = S * norm.cdf(d1) - K * math.exp(-r * T) * norm.cdf(d2)
        else:
            delta = norm.cdf(d1) - 1.0
            theta = (-(S * pdf_d1 * sigma) / (2.0 * sqrt_T) + r * K * math.exp(-r * T) * norm.cdf(-d2)) / 365.0
            price = K * math.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)

        return {
            "delta": round(float(delta), 4),
            "gamma": round(float(gamma), 6),
            "theta": round(float(theta), 4),
            "vega": round(float(vega), 4),
            "bs_price": round(float(price), 4),
        }
    except Exception:
        return {}


def _process_chain_df(df, opt_type: str, S: float, T: float) -> List[Dict[str, Any]]:
    """Enrich options dataframe with Greeks."""
    if df is None or df.empty:
        return []
    enriched = []
    for _, row in df.iterrows():
        K = float(row.get("strike", 0.0))
        oi = float(row.get("openInterest", 0.0)) if row.get("openInterest") is not None and not math.isnan(row.get("openInterest", 0.0)) else 0.0
        vol = float(row.get("volume", 0.0)) if row.get("volume") is not None and not math.isnan(row.get("volume", 0.0)) else 0.0
        iv = float(row.get("impliedVolatility", 0.0)) if row.get("impliedVolatility") is not None and not math.isnan(row.get("impliedVolatility", 0.0)) else 0.0
        last = float(row.get("lastPrice", 0.0)) if row.get("lastPrice") is not None and not math.isnan(row.get("lastPrice", 0.0)) else 0.0
        bid = float(row.get("bid", 0.0)) if row.get("bid") is not None and not math.isnan(row.get("bid", 0.0)) else 0.0
        ask = float(row.get("ask", 0.0)) if row.get("ask") is not None and not math.isnan(row.get("ask", 0.0)) else 0.0

        item = {
            "contractSymbol": row.get("contractSymbol", ""),
            "strike": K,
            "lastPrice": last,
            "bid": bid,
            "ask": ask,
            "volume": int(vol),
            "openInterest": int(oi),
            "impliedVolatility": round(iv, 4),
            "delta": 0.0,
            "gamma": 0.0,
            "theta": 0.0,
            "vega": 0.0,
        }

        if S > 0 and K > 0 and iv > 0.005:
            greeks = black_scholes_greeks(S, K, T, RISK_FREE_RATE, iv, opt_type)
            if greeks:
                item.update(greeks)

        enriched.append(item)
    return enriched


@router.get("/{ticker}")
def get_options_data(
    ticker: str,
    expiration: Optional[str] = Query("all", description="'all' for aggregated full active chain, or specific YYYY-MM-DD"),
    max_expirations: int = Query(12, ge=1, le=25, description="Max expirations to scan for full chain aggregate"),
):
    """
    Advanced Option Flow & Positioning Engine
    Pulls entire active options chain or selected expiry and computes:
    1. Net GEX by Strike = (Call Gamma * Call OI) - (Put Gamma * Put OI)
    2. Total Aggregated Net GEX
    3. Call Wall: Strike with largest Call GEX
    4. Put Wall: Strike with largest Put GEX
    5. Portfolio Greeks: Total Outstanding Vega and Theta weighted by Open Interest
    """
    t_sym = ticker.upper().strip()
    cache_key = f"options_flow_{t_sym}_{expiration}_{max_expirations}"
    cached = cache_get(cache_key, ttl_seconds=90)
    if cached:
        return cached

    try:
        t = yf.Ticker(t_sym)
        all_expirations = list(t.options)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to query ticker {t_sym}: {str(e)}")

    if not all_expirations:
        return {
            "ticker": t_sym,
            "expirations": [],
            "selected_expiration": expiration,
            "calls": [],
            "puts": [],
            "analytics": None,
            "error": "No options available for this ticker",
        }

    # Fetch spot price
    quote = _yf.get_quote(t_sym)
    S = float(quote.get("price") or 0.0)
    if S <= 0:
        try:
            S = float(t.fast_info.last_price or 0.0)
        except Exception:
            pass

    now = datetime.utcnow()
    is_full_chain = not expiration or expiration.lower() == "all"

    expirations_to_fetch = all_expirations[:max_expirations] if is_full_chain else [expiration if expiration in all_expirations else all_expirations[0]]

    # Parallel fetch of expiration chains
    def fetch_single(exp):
        try:
            chain = t.option_chain(exp)
            return exp, chain.calls, chain.puts
        except Exception:
            return exp, None, None

    fetched_chains = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futures = [ex.submit(fetch_single, exp) for exp in expirations_to_fetch]
        for f in concurrent.futures.as_completed(futures):
            fetched_chains.append(f.result())

    # Aggregation structures
    call_gex_by_strike: Dict[float, float] = {}
    put_gex_by_strike: Dict[float, float] = {}
    call_oi_by_strike: Dict[float, int] = {}
    put_oi_by_strike: Dict[float, int] = {}
    call_vol_by_strike: Dict[float, int] = {}
    put_vol_by_strike: Dict[float, int] = {}

    total_vega_weighted = 0.0
    total_theta_weighted = 0.0
    total_call_oi = 0
    total_put_oi = 0

    all_enriched_calls = []
    all_enriched_puts = []

    for exp, calls_df, puts_df in fetched_chains:
        if calls_df is None or puts_df is None:
            continue
        try:
            exp_date = datetime.strptime(exp, "%Y-%m-%d")
            T = max((exp_date - now).days / 365.0, 0.5 / 365.0)
        except Exception:
            T = 30.0 / 365.0

        enriched_calls = _process_chain_df(calls_df, "call", S, T)
        enriched_puts = _process_chain_df(puts_df, "put", S, T)

        if not is_full_chain:
            all_enriched_calls.extend(enriched_calls)
            all_enriched_puts.extend(enriched_puts)

        for c in enriched_calls:
            K = c["strike"]
            oi = c["openInterest"]
            vol = c["volume"]
            gamma = c.get("gamma", 0.0)
            vega = c.get("vega", 0.0)
            theta = c.get("theta", 0.0)

            # Standard formula: Call Gamma * Call OI
            call_gex = gamma * oi
            call_gex_by_strike[K] = call_gex_by_strike.get(K, 0.0) + call_gex
            call_oi_by_strike[K] = call_oi_by_strike.get(K, 0) + oi
            call_vol_by_strike[K] = call_vol_by_strike.get(K, 0) + vol

            total_vega_weighted += vega * oi
            total_theta_weighted += theta * oi
            total_call_oi += oi

        for p in enriched_puts:
            K = p["strike"]
            oi = p["openInterest"]
            vol = p["volume"]
            gamma = p.get("gamma", 0.0)
            vega = p.get("vega", 0.0)
            theta = p.get("theta", 0.0)

            # Standard formula: Put Gamma * Put OI
            put_gex = gamma * oi
            put_gex_by_strike[K] = put_gex_by_strike.get(K, 0.0) + put_gex
            put_oi_by_strike[K] = put_oi_by_strike.get(K, 0) + oi
            put_vol_by_strike[K] = put_vol_by_strike.get(K, 0) + vol

            total_vega_weighted += vega * oi
            total_theta_weighted += theta * oi
            total_put_oi += oi

    # If full chain, synthesize sorted unique strikes for table display
    if is_full_chain:
        all_strikes_sorted = sorted(set(call_gex_by_strike.keys()) | set(put_gex_by_strike.keys()))
        for K in all_strikes_sorted:
            all_enriched_calls.append({
                "strike": K,
                "openInterest": call_oi_by_strike.get(K, 0),
                "volume": call_vol_by_strike.get(K, 0),
                "gamma": round(call_gex_by_strike.get(K, 0.0) / max(call_oi_by_strike.get(K, 1), 1), 6),
            })
            all_enriched_puts.append({
                "strike": K,
                "openInterest": put_oi_by_strike.get(K, 0),
                "volume": put_vol_by_strike.get(K, 0),
                "gamma": round(put_gex_by_strike.get(K, 0.0) / max(put_oi_by_strike.get(K, 1), 1), 6),
            })

    # Net GEX for every strike: (Call Gamma * Call OI) - (Put Gamma * Put OI)
    all_strikes = sorted(set(call_gex_by_strike.keys()) | set(put_gex_by_strike.keys()))
    gex_by_strike_list = []
    total_aggregated_net_gex = 0.0

    for K in all_strikes:
        c_gex = call_gex_by_strike.get(K, 0.0)
        p_gex = put_gex_by_strike.get(K, 0.0)
        net = c_gex - p_gex
        total_aggregated_net_gex += net
        gex_by_strike_list.append({
            "strike": K,
            "net_gex": round(net, 4),
            "call_gex": round(c_gex, 4),
            "put_gex": round(p_gex, 4),
            "call_oi": call_oi_by_strike.get(K, 0),
            "put_oi": put_oi_by_strike.get(K, 0),
            "call_vol": call_vol_by_strike.get(K, 0),
            "put_vol": put_vol_by_strike.get(K, 0),
        })

    # Key Levels: Call Wall & Put Wall
    call_wall = max(call_gex_by_strike, key=call_gex_by_strike.get) if call_gex_by_strike else None
    put_wall = max(put_gex_by_strike, key=put_gex_by_strike.get) if put_gex_by_strike else None

    # Zero Gamma Level (flip point where net GEX turns positive)
    zero_gamma = None
    if gex_by_strike_list and S > 0:
        # Find strike closest to spot where Net GEX crosses 0
        sorted_near_spot = sorted(gex_by_strike_list, key=lambda x: abs(x["strike"] - S))
        for item in sorted_near_spot[:15]:
            if abs(item["net_gex"]) < (max(call_gex_by_strike.values(), default=1.0) * 0.05):
                zero_gamma = item["strike"]
                break

    # Focus strike range around spot price (+/- 35%) to avoid extreme illiquid OTM tails
    if S > 0:
        lower_bound = S * 0.65
        upper_bound = S * 1.35
        filtered_gex_strikes = [g for g in gex_by_strike_list if lower_bound <= g["strike"] <= upper_bound]
        if not filtered_gex_strikes:
            filtered_gex_strikes = gex_by_strike_list[:50]
    else:
        filtered_gex_strikes = gex_by_strike_list[:50]

    put_call_ratio = round(total_put_oi / max(total_call_oi, 1), 3)

    result = {
        "ticker": t_sym,
        "mode": "all" if is_full_chain else "single",
        "expirations": all_expirations,
        "selected_expiration": "ALL" if is_full_chain else expirations_to_fetch[0],
        "calls": all_enriched_calls,
        "puts": all_enriched_puts,
        "analytics": {
            "current_price": round(S, 2),
            "call_wall": call_wall,
            "call_wall_gex": round(call_gex_by_strike.get(call_wall, 0.0), 2) if call_wall else 0.0,
            "put_wall": put_wall,
            "put_wall_gex": round(put_gex_by_strike.get(put_wall, 0.0), 2) if put_wall else 0.0,
            "net_gex": round(total_aggregated_net_gex, 2),
            "net_dollar_gex": round(total_aggregated_net_gex * 100.0 * S, 2) if S > 0 else 0.0,
            "total_vega": round(total_vega_weighted, 2),
            "total_theta": round(total_theta_weighted, 2),
            "total_call_oi": total_call_oi,
            "total_put_oi": total_put_oi,
            "put_call_ratio": put_call_ratio,
            "zero_gamma": zero_gamma,
            "gex_by_strike": filtered_gex_strikes,
            "full_strikes_count": len(all_strikes),
            "expirations_analyzed": len(expirations_to_fetch),
        },
        "data_freshness": "DELAYED",
        "last_updated": datetime.utcnow().isoformat(),
    }

    cache_set(cache_key, result)
    return result
