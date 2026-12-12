"""
Historical Valuation Backtesting Agent (SEC EDGAR + Yahoo Finance)
==================================================================
Validates historical SEC-derived Buffett valuations against historical market
returns with strict point-in-time and stock-split integrity:

  1. Zero Look-Ahead Bias:
     Only SEC 10-K/10-Q facts with `filed <= rebalance_date` are visible.
  2. Split-Adjustment Alignment:
     Reconstructs unadjusted historical price on `trade_date` using Yahoo Finance
     stock split history (`auto_adjust=False, actions=True`), and aligns SEC
     as-reported share counts across any split occurring between `filed_date` and
     `trade_date`. Uses `Adj Close` for dividend+split-adjusted forward total returns.
  3. Non-Blocking Execution:
     Designed to run via FastAPI BackgroundTasks, persisting live progress and
     results in SQLite `backtest_jobs`.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests
import yfinance as yf

from database import SessionLocal, BacktestJob
from services.sec_edgar import (
    get_sec_company_facts,
    build_point_in_time_financials,
)
from services.valuation import compute_ratios_and_valuation_from_pit

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Accept": "*/*",
})

_PRICE_MEM_CACHE: Dict[str, pd.DataFrame] = {}


def fetch_historical_price_and_splits(ticker: str, years: int = 12) -> pd.DataFrame:
    """
    Fetch daily Close, Adj Close, and Stock Splits via yfinance (with direct
    Yahoo v8 chart fallback if yfinance is rate-limited).
    Index is normalized YYYY-MM-DD strings sorted ascending.
    """
    t = ticker.upper().strip()
    cache_key = f"{t}_{years}"
    if cache_key in _PRICE_MEM_CACHE:
        return _PRICE_MEM_CACHE[cache_key]

    df_clean = pd.DataFrame()

    # 1. Try yfinance with custom browser session
    try:
        tk = yf.Ticker(t, session=_HTTP_SESSION)
        period_str = f"{max(11, years + 2)}y" if years <= 13 else "max"
        hist = tk.history(period=period_str, interval="1d", auto_adjust=False, actions=True)
        if hist is not None and not hist.empty:
            if hist.columns.nlevels > 1:
                hist.columns = [c[0] for c in hist.columns]
            dates = [str(idx)[:10] for idx in hist.index]
            df_clean = pd.DataFrame({
                "date": dates,
                "close": pd.to_numeric(hist["Close"], errors="coerce").values,
                "adj_close": pd.to_numeric(
                    hist["Adj Close"] if "Adj Close" in hist.columns else hist["Close"],
                    errors="coerce",
                ).values,
                "splits": pd.to_numeric(
                    hist["Stock Splits"] if "Stock Splits" in hist.columns else 0.0,
                    errors="coerce",
                ).fillna(0.0).values,
            })
    except Exception:
        df_clean = pd.DataFrame()

    # 2. Fallback to direct Yahoo v8 chart endpoint (events=div,split)
    if df_clean.empty:
        try:
            range_str = f"{max(11, years + 2)}y"
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range={range_str}&interval=1d&events=div,split"
            r = _HTTP_SESSION.get(url, timeout=12)
            if r.status_code == 200:
                res_list = r.json().get("chart", {}).get("result", [])
                if res_list:
                    res = res_list[0]
                    ts_list = res.get("timestamp", [])
                    quote = res.get("indicators", {}).get("quote", [{}])[0]
                    adj = res.get("indicators", {}).get("adjclose", [{}])[0]
                    closes = quote.get("close", [])
                    adj_closes = adj.get("adjclose", closes)
                    splits_map: Dict[str, float] = {}
                    raw_splits = res.get("events", {}).get("splits", {})
                    for sp in raw_splits.values():
                        sp_ts = sp.get("date")
                        num = sp.get("numerator") or 1.0
                        den = sp.get("denominator") or 1.0
                        if sp_ts and den:
                            sp_dt = datetime.utcfromtimestamp(sp_ts).strftime("%Y-%m-%d")
                            splits_map[sp_dt] = float(num) / float(den)

                    rows = []
                    for i, ts in enumerate(ts_list):
                        c_val = closes[i] if i < len(closes) else None
                        a_val = adj_closes[i] if i < len(adj_closes) else c_val
                        if c_val is None or a_val is None:
                            continue
                        d_str = datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d")
                        rows.append({
                            "date": d_str,
                            "close": float(c_val),
                            "adj_close": float(a_val),
                            "splits": splits_map.get(d_str, 0.0),
                        })
                    df_clean = pd.DataFrame(rows)
        except Exception:
            df_clean = pd.DataFrame()

    if not df_clean.empty:
        df_clean = df_clean.dropna(subset=["close", "adj_close"])
        df_clean = df_clean.drop_duplicates(subset=["date"]).sort_values("date").reset_index(drop=True)
        _PRICE_MEM_CACHE[cache_key] = df_clean

    return df_clean


def _find_next_trading_row(df: pd.DataFrame, target_date: str, max_lag_days: int = 10) -> Optional[Dict[str, Any]]:
    """Find the first trading bar on or after `target_date` within `max_lag_days`."""
    if df.empty:
        return None
    sub = df[df["date"] >= target_date]
    if sub.empty:
        return None
    row = sub.iloc[0]
    dt_target = datetime.strptime(target_date, "%Y-%m-%d")
    dt_row = datetime.strptime(str(row["date"]), "%Y-%m-%d")
    if (dt_row - dt_target).days > max_lag_days:
        return None
    return {
        "date": str(row["date"]),
        "close": float(row["close"]),
        "adj_close": float(row["adj_close"]),
    }


def _find_forward_trading_row(df: pd.DataFrame, entry_date: str, years_ahead: int) -> Optional[Dict[str, Any]]:
    """Find trading bar ~`years_ahead` after `entry_date` for total return calculation."""
    if df.empty:
        return None
    dt_entry = datetime.strptime(entry_date, "%Y-%m-%d")
    dt_target = dt_entry + timedelta(days=int(round(365.25 * years_ahead)))
    target_str = dt_target.strftime("%Y-%m-%d")
    last_date = str(df.iloc[-1]["date"])
    if target_str > last_date:
        # Allow a tiny 5-day grace window if we are right at the latest date
        dt_last = datetime.strptime(last_date, "%Y-%m-%d")
        if (dt_target - dt_last).days <= 5:
            last_row = df.iloc[-1]
            return {
                "date": str(last_row["date"]),
                "adj_close": float(last_row["adj_close"]),
            }
        return None
    sub = df[df["date"] >= target_str]
    if sub.empty:
        return None
    row = sub.iloc[0]
    return {"date": str(row["date"]), "adj_close": float(row["adj_close"])}


def _split_product_in_window(
    splits_list: List[Tuple[str, float]],
    after_date: str,
    up_to_date: Optional[str] = None,
) -> float:
    """
    Compute product of all split factors in (after_date, up_to_date].
    If up_to_date is None, computes product for all splits strictly after `after_date`.
    """
    prod = 1.0
    for sp_date, factor in splits_list:
        if factor <= 0:
            continue
        if sp_date > after_date and (up_to_date is None or sp_date <= up_to_date):
            prod *= factor
    return prod


def _generate_rebalance_dates(years: int, frequency: str) -> List[str]:
    """
    Generate historical rebalance dates going back `years` years.
    Uses quarter-end + 45d (e.g. mid-May, mid-Aug, mid-Nov, mid-Mar) or annual April 1
    so 10-K / 10-Q filings are freshly submitted.
    """
    now = datetime.utcnow()
    # End at least 3 months ago so at least partial forward performance exists,
    # or include up to 1 year ago for clean 1Y return tracking + recent dates for signal inspection.
    start_dt = now - timedelta(days=365 * years)
    dates: List[str] = []

    if frequency == "quarterly":
        anchor_months = [(3, 15), (5, 20), (8, 20), (11, 20)]
        for yr in range(start_dt.year, now.year + 1):
            for mo, dy in anchor_months:
                d = datetime(yr, mo, dy)
                if start_dt <= d <= now - timedelta(days=15):
                    dates.append(d.strftime("%Y-%m-%d"))
    else:
        # Annual: April 1 (after standard Dec-FY 10-K filings in Feb/Mar)
        for yr in range(start_dt.year, now.year + 1):
            d = datetime(yr, 4, 1)
            if start_dt <= d <= now - timedelta(days=15):
                dates.append(d.strftime("%Y-%m-%d"))

    return dates


def _compute_max_drawdown(equity_points: List[float]) -> Optional[float]:
    if len(equity_points) < 2:
        return 0.0 if equity_points else None
    peak = equity_points[0]
    max_dd = 0.0
    for val in equity_points:
        if val > peak:
            peak = val
        if peak > 0:
            dd = (val - peak) / peak * 100.0
            if dd < max_dd:
                max_dd = dd
    return round(max_dd, 2)


def _update_job(
    job_id: str,
    status: Optional[str] = None,
    progress: Optional[float] = None,
    current_step: Optional[str] = None,
    result_json: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
) -> None:
    db = SessionLocal()
    try:
        job = db.query(BacktestJob).filter(BacktestJob.job_id == job_id).first()
        if not job:
            return
        if status is not None:
            job.status = status
        if progress is not None:
            job.progress = round(float(progress), 1)
        if current_step is not None:
            job.current_step = current_step
        if result_json is not None:
            job.result_json = result_json
        if error is not None:
            job.error = error
        job.updated_at = datetime.utcnow()
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def create_backtest_job(params: Dict[str, Any]) -> str:
    job_id = str(uuid.uuid4())[:12]
    db = SessionLocal()
    try:
        db.add(BacktestJob(
            job_id=job_id,
            status="pending",
            progress=0.0,
            current_step="Queued for execution",
            params_json=params,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        ))
        db.commit()
    finally:
        db.close()
    return job_id


def get_backtest_job(job_id: str) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        job = db.query(BacktestJob).filter(BacktestJob.job_id == job_id).first()
        if not job:
            return None
        return {
            "job_id": job.job_id,
            "status": job.status,
            "progress": job.progress,
            "current_step": job.current_step,
            "params": job.params_json,
            "result": job.result_json,
            "error": job.error,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        }
    finally:
        db.close()


def list_backtest_jobs(limit: int = 15) -> List[Dict[str, Any]]:
    db = SessionLocal()
    try:
        jobs = (
            db.query(BacktestJob)
            .order_by(BacktestJob.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "job_id": j.job_id,
                "status": j.status,
                "progress": j.progress,
                "current_step": j.current_step,
                "params": j.params_json,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
            for j in jobs
        ]
    finally:
        db.close()


def run_backtest_simulation(
    tickers: List[str],
    years: int = 8,
    frequency: str = "annual",
    discount_rate: float = 0.10,
    terminal_growth: float = 0.03,
    require_quality_pass: bool = False,
    fcf_basis: str = "fcf",
    job_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute a full split-aware, point-in-time SEC EDGAR + Yahoo Finance backtest.
    """
    clean_tickers = list(dict.fromkeys([t.upper().strip() for t in tickers if t.strip()]))
    years = max(5, min(10, int(years)))
    frequency = "quarterly" if frequency == "quarterly" else "annual"
    rebalance_dates = _generate_rebalance_dates(years=years, frequency=frequency)

    if job_id:
        _update_job(job_id, status="running", progress=5.0, current_step="Fetching S&P 500 (SPY) benchmark history...")

    spy_df = fetch_historical_price_and_splits("SPY", years=years + 3)
    if spy_df.empty:
        err_msg = "Failed to fetch SPY benchmark price history from Yahoo Finance."
        if job_id:
            _update_job(job_id, status="failed", progress=100.0, current_step="Failed", error=err_msg)
        return {"error": err_msg}

    observations: List[Dict[str, Any]] = []
    warnings: List[str] = []
    skipped_tickers: List[Dict[str, str]] = []
    price_dfs: Dict[str, pd.DataFrame] = {}

    total_tickers = max(1, len(clean_tickers))

    try:
        for idx, tk in enumerate(clean_tickers):
            pct = 10.0 + (idx / total_tickers) * 75.0
            if job_id:
                _update_job(
                    job_id,
                    progress=pct,
                    current_step=f"Analyzing SEC filings & split history for {tk} ({idx + 1}/{total_tickers})...",
                )

            try:
                facts = get_sec_company_facts(tk)
                if not facts.get("is_sec_filer"):
                    skipped_tickers.append({"ticker": tk, "reason": "Non-SEC Filer (no CIK match)"})
                    continue

                price_df = fetch_historical_price_and_splits(tk, years=years + 3)
                if price_df.empty:
                    skipped_tickers.append({"ticker": tk, "reason": "No Yahoo Finance price history (delisted or invalid)"})
                    continue
                price_dfs[tk] = price_df

                splits_df = price_df[price_df["splits"] > 0]
                splits_list: List[Tuple[str, float]] = [
                    (str(r["date"]), float(r["splits"])) for _, r in splits_df.iterrows()
                ]

                for reb_date in rebalance_dates:
                    pit = build_point_in_time_financials(facts, as_of_date=reb_date)
                    ttm = pit.get("ttm", {})
                    shares_raw = ttm.get("diluted_shares")
                    shares_filed_date = ttm.get("shares_filed_date") or pit.get("latest_filed_date")
                    latest_filed_date = pit.get("latest_filed_date")

                    if not shares_raw or shares_raw <= 0 or not latest_filed_date or not shares_filed_date:
                        continue

                    if tk in ("BRK-B", "BRK.B") and shares_raw < 10_000_000:
                        shares_raw = shares_raw * 1500.0

                    # Entry trade on the next trading day after rebalance_date (after SEC filing was public)
                    entry_bar = _find_next_trading_row(price_df, reb_date)
                    spy_entry = _find_next_trading_row(spy_df, reb_date)
                    if not entry_bar or not spy_entry or entry_bar["adj_close"] <= 0 or spy_entry["adj_close"] <= 0:
                        continue

                    trade_date = entry_bar["date"]
                    # Ensure zero look-ahead: trade_date >= latest_filed_date
                    if trade_date < latest_filed_date:
                        continue

                    # Split-Adjustment Alignment:
                    # 1. Reconstruct unadjusted price as of trade_date
                    future_split_factor = _split_product_in_window(splits_list, after_date=trade_date, up_to_date=None)
                    unadjusted_price = entry_bar["close"] * future_split_factor

                    # 2. Align as-reported shares across any split occurring in (shares_filed_date, trade_date]
                    filing_to_trade_splits = _split_product_in_window(
                        splits_list, after_date=shares_filed_date, up_to_date=trade_date
                    )
                    aligned_shares = shares_raw * filing_to_trade_splits

                    val_res = compute_ratios_and_valuation_from_pit(
                        pit,
                        market_price=unadjusted_price,
                        discount_rate=discount_rate,
                        terminal_growth=terminal_growth,
                        shares_override=aligned_shares,
                        fcf_basis=fcf_basis,
                    )

                    bval = val_res.get("buffett_valuation", {})
                    qual = val_res.get("quality_screen", {})
                    iv_per_sh = bval.get("intrinsic_value_per_share")
                    mos_pct = bval.get("margin_of_safety_pct")

                    if iv_per_sh is None or mos_pct is None:
                        continue

                    # Filter extreme outliers that indicate broken XBRL tags (e.g. share unit mismatch)
                    if mos_pct < -500 or mos_pct > 99:
                        warnings.append(f"{tk} on {reb_date}: skipped extreme MoS outlier ({mos_pct:.1f}%)")
                        continue

                    if require_quality_pass and not qual.get("quality_business_pass"):
                        continue

                    if mos_pct > 30.0:
                        bucket = "Undervalued"
                    elif mos_pct >= 0.0:
                        bucket = "Fairly Valued"
                    else:
                        bucket = "Overvalued"

                    # Track 1Y, 3Y, 5Y forward total returns (Adj Close) vs SPY over identical dates
                    fwd_metrics: Dict[str, Optional[float]] = {}
                    for h_yr in (1, 3, 5):
                        exit_bar = _find_forward_trading_row(price_df, trade_date, h_yr)
                        spy_exit = _find_forward_trading_row(spy_df, spy_entry["date"], h_yr)
                        if exit_bar and spy_exit and exit_bar["adj_close"] > 0 and spy_exit["adj_close"] > 0:
                            ret = (exit_bar["adj_close"] / entry_bar["adj_close"] - 1.0) * 100.0
                            spy_ret = (spy_exit["adj_close"] / spy_entry["adj_close"] - 1.0) * 100.0
                            fwd_metrics[f"return_{h_yr}y_pct"] = round(ret, 2)
                            fwd_metrics[f"spy_{h_yr}y_pct"] = round(spy_ret, 2)
                            fwd_metrics[f"alpha_{h_yr}y_pct"] = round(ret - spy_ret, 2)
                        else:
                            fwd_metrics[f"return_{h_yr}y_pct"] = None
                            fwd_metrics[f"spy_{h_yr}y_pct"] = None
                            fwd_metrics[f"alpha_{h_yr}y_pct"] = None

                    observations.append({
                        "ticker": tk,
                        "rebalance_date": reb_date,
                        "trade_date": trade_date,
                        "filed_date": latest_filed_date,
                        "shares_filed_date": shares_filed_date,
                        "split_factor_to_today": round(future_split_factor, 4),
                        "split_adjusted_close": round(entry_bar["close"], 2),
                        "unadjusted_price": round(unadjusted_price, 2),
                        "aligned_shares": round(aligned_shares, 0),
                        "historical_market_cap": round(unadjusted_price * aligned_shares, 0),
                        "intrinsic_value_per_share": round(iv_per_sh, 2),
                        "margin_of_safety_pct": round(mos_pct, 2),
                        "bucket": bucket,
                        "quality_business_pass": bool(qual.get("quality_business_pass")),
                        "buffett_quality_pass": bool(qual.get("buffett_quality_pass")),
                        "quality_score": qual.get("quality_score"),
                        "roe_5y_avg_pct": val_res.get("ratios", {}).get("roe_5y_avg_pct"),
                        "roic_5y_avg_pct": val_res.get("ratios", {}).get("roic_5y_avg_pct"),
                        **fwd_metrics,
                    })
            except Exception as e:
                skipped_tickers.append({"ticker": tk, "reason": str(e)})

        if job_id:
            _update_job(job_id, progress=90.0, current_step="Aggregating bucket returns, Alpha, Win Rate & Drawdowns...")

        # ── Bucket Performance Aggregation ─────────────────────────────────────
        bucket_names = ["Undervalued", "Fairly Valued", "Overvalued"]
        bucket_summary: Dict[str, Dict[str, Any]] = {}

        for bname in bucket_names:
            b_obs = [o for o in observations if o["bucket"] == bname]
            b_stat: Dict[str, Any] = {"bucket": bname, "total_signals": len(b_obs)}

            for h_yr in (1, 3, 5):
                r_key = f"return_{h_yr}y_pct"
                s_key = f"spy_{h_yr}y_pct"
                a_key = f"alpha_{h_yr}y_pct"
                valid = [o for o in b_obs if o.get(r_key) is not None and o.get(s_key) is not None]
                if valid:
                    avg_r = sum(o[r_key] for o in valid) / len(valid)
                    avg_s = sum(o[s_key] for o in valid) / len(valid)
                    avg_a = sum(o[a_key] for o in valid) / len(valid)
                    wins = sum(1 for o in valid if o[r_key] > o[s_key])
                    b_stat[f"count_{h_yr}y"] = len(valid)
                    b_stat[f"avg_return_{h_yr}y_pct"] = round(avg_r, 2)
                    b_stat[f"spy_return_{h_yr}y_pct"] = round(avg_s, 2)
                    b_stat[f"avg_alpha_{h_yr}y_pct"] = round(avg_a, 2)
                    b_stat[f"win_rate_{h_yr}y_pct"] = round((wins / len(valid)) * 100.0, 1)
                else:
                    b_stat[f"count_{h_yr}y"] = 0
                    b_stat[f"avg_return_{h_yr}y_pct"] = None
                    b_stat[f"spy_return_{h_yr}y_pct"] = None
                    b_stat[f"avg_alpha_{h_yr}y_pct"] = None
                    b_stat[f"win_rate_{h_yr}y_pct"] = None

            bucket_summary[bname] = b_stat

        # ── Sequential Portfolio Equity Curve & Max Drawdown ───────────────────
        equity_curve: List[Dict[str, Any]] = []
        uv_eq = 100.0
        all_eq = 100.0
        spy_eq = 100.0
        uv_series = [100.0]
        spy_series = [100.0]

        for i in range(len(rebalance_dates) - 1):
            d_start = rebalance_dates[i]
            d_end = rebalance_dates[i + 1]

            spy_b0 = _find_next_trading_row(spy_df, d_start)
            spy_b1 = _find_next_trading_row(spy_df, d_end)
            if not spy_b0 or not spy_b1 or spy_b0["adj_close"] <= 0:
                continue
            spy_period_ret = spy_b1["adj_close"] / spy_b0["adj_close"] - 1.0

            period_obs = [o for o in observations if o["rebalance_date"] == d_start]
            uv_obs = [o for o in period_obs if o["bucket"] == "Undervalued"]

            def _avg_period_ret(obs_subset: List[Dict[str, Any]]) -> float:
                rets = []
                for o in obs_subset:
                    pdf = price_dfs.get(o["ticker"])
                    if pdf is None or pdf.empty:
                        continue
                    b0 = _find_next_trading_row(pdf, d_start)
                    b1 = _find_next_trading_row(pdf, d_end)
                    if b0 and b1 and b0["adj_close"] > 0:
                        rets.append(b1["adj_close"] / b0["adj_close"] - 1.0)
                return (sum(rets) / len(rets)) if rets else spy_period_ret

            uv_ret = _avg_period_ret(uv_obs) if uv_obs else spy_period_ret
            all_ret = _avg_period_ret(period_obs) if period_obs else spy_period_ret

            uv_eq *= (1.0 + uv_ret)
            all_eq *= (1.0 + all_ret)
            spy_eq *= (1.0 + spy_period_ret)

            uv_series.append(uv_eq)
            spy_series.append(spy_eq)

            equity_curve.append({
                "date": d_end,
                "undervalued_equity": round(uv_eq, 2),
                "all_universe_equity": round(all_eq, 2),
                "spy_equity": round(spy_eq, 2),
                "undervalued_picks": len(uv_obs),
            })

        uv_summary = bucket_summary["Undervalued"]
        headline_win_rate = (
            uv_summary["win_rate_3y_pct"]
            if uv_summary.get("win_rate_3y_pct") is not None
            else uv_summary.get("win_rate_1y_pct")
        )
        headline_alpha = (
            uv_summary["avg_alpha_3y_pct"]
            if uv_summary.get("avg_alpha_3y_pct") is not None
            else uv_summary.get("avg_alpha_1y_pct")
        )

        scatter_points = [
            {
                "ticker": o["ticker"],
                "rebalance_date": o["rebalance_date"],
                "filed_date": o["filed_date"],
                "margin_of_safety_pct": o["margin_of_safety_pct"],
                "return_1y_pct": o["return_1y_pct"],
                "return_3y_pct": o["return_3y_pct"],
                "spy_3y_pct": o["spy_3y_pct"],
                "alpha_3y_pct": o["alpha_3y_pct"],
                "bucket": o["bucket"],
                "buffett_quality_pass": o["buffett_quality_pass"],
            }
            for o in observations
            if o.get("return_3y_pct") is not None or o.get("return_1y_pct") is not None
        ]

        result = {
            "summary": {
                "tickers_requested": len(clean_tickers),
                "tickers_tested": len(clean_tickers) - len(skipped_tickers),
                "rebalance_dates_count": len(rebalance_dates),
                "total_observations": len(observations),
                "undervalued_win_rate_vs_spy_pct": headline_win_rate,
                "undervalued_avg_alpha_pct": headline_alpha,
                "undervalued_max_drawdown_pct": _compute_max_drawdown(uv_series),
                "spy_max_drawdown_pct": _compute_max_drawdown(spy_series),
                "undervalued_final_equity": round(uv_eq, 2),
                "spy_final_equity": round(spy_eq, 2),
            },
            "buckets": [
                bucket_summary["Undervalued"],
                bucket_summary["Fairly Valued"],
                bucket_summary["Overvalued"],
            ],
            "equity_curve": equity_curve,
            "scatter_points": scatter_points,
            "observations": sorted(observations, key=lambda x: (x["rebalance_date"], x["ticker"]), reverse=True),
            "skipped_tickers": skipped_tickers,
            "warnings": warnings[:25],
            "completed_at": datetime.utcnow().isoformat(),
        }

        if job_id:
            _update_job(
                job_id,
                status="completed",
                progress=100.0,
                current_step=f"Completed: {len(observations)} point-in-time valuations across {len(clean_tickers) - len(skipped_tickers)} stocks",
                result_json=result,
            )

        return result
    except Exception as exc:
        if job_id:
            _update_job(
                job_id,
                status="failed",
                progress=100.0,
                current_step="Backtest failed",
                error=str(exc),
            )
        return {"error": str(exc)}
