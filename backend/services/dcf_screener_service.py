"""
Multi-Market 3-Statement DCF Screener Service & Batch Worker
============================================================
Combines:
  - Unified TickerMaster (10,279 US + 2,648+ India stocks)
  - Live Nasdaq Screener snapshot (Price, MCap, Sector for ~7,300 US stocks)
  - DcfValuationCache SQLite table (full 3-Statement DCF, WACC, Moat, Audit Gate)
  - Rate-limited background batch worker (respects SEC 8-10 req/s limit)
  - Manual per-ticker Re-sync & Recalculate
"""

from __future__ import annotations

import gc
import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import or_

from database import SessionLocal, TickerMaster, DcfValuationCache, DcfBatchJob
from services.ticker_master import ensure_ticker_master_synced
from services.three_statement_dcf import build_three_statement_dcf_model
from services.buffet_layers import market_cap_segment, classify_valuation
from services.buffet_config import load_config

logger = logging.getLogger("dcf_screener_service")
DCF_CACHE_SCHEMA_VERSION = 8
_warm_lock = threading.Lock()
_warming_markets: set[str] = set()

# Seed priority lists so initial cache warms institutional leaders quickly
SEED_PRIORITY_US = [
    "GOOGL", "MSFT", "AAPL", "NVDA", "META", "AMZN", "BRK-B", "V", "MA",
    "JNJ", "KO", "PG", "HD", "COST", "UNH", "CVX", "XOM", "CRM", "ADBE",
    "QCOM", "CSCO", "TXN", "ADI", "KLAC", "LRCX", "AMAT", "CROX", "DECK",
    "FIX", "FN", "MEDP", "BOOT", "GS", "CAT", "AMGN", "MRK", "ABBV", "WMT",
]

SEED_PRIORITY_INDIA = [
    "TCS.NS", "INFY.NS", "RELIANCE.NS", "HDFCBANK.NS", "ICICIBANK.NS", "HINDUNILVR.NS",
    "ITC.NS", "HCLTECH.NS", "LT.NS", "COALINDIA.NS", "TITAN.NS", "ASIANPAINT.NS",
    "NESTLEIND.NS", "BRITANNIA.NS", "PIDILITIND.NS", "BAJAJ-AUTO.NS", "MARUTI.NS",
    "SUNPHARMA.NS", "DIVISLAB.NS", "CIPLA.NS", "DRREDDY.NS", "POLYCAB.NS",
    "HAVELLS.NS", "DABUR.NS", "MARICO.NS", "GODREJCP.NS", "WIPRO.NS", "TRENT.NS",
]


def _layer_summary(model: Dict[str, Any]) -> Dict[str, Any]:
    """Compact Layer 1/2/3 signal fields for fast screener-grid rendering."""
    layers = model.get("buffet_layers") or {}
    if not layers:
        return {"layers_available": False, "pipeline_stage": 0}
    l1, l2, l3 = layers.get("layer1", {}), layers.get("layer2", {}), layers.get("layer3", {})
    tech = l2.get("technicals") or {}
    sent = l2.get("sentiment") or {}
    lv = l3.get("levels") or {}
    seg = layers.get("market_cap_segment") or {}
    val = layers.get("valuation") or {}

    def _slim(checks):
        return [
            {k: c.get(k) for k in ("key", "label", "display", "threshold", "status", "blocking", "tag", "note")}
            for c in checks or []
        ]

    return {
        "schema_version": DCF_CACHE_SCHEMA_VERSION,
        "layers_available": True,
        "pipeline_stage": layers.get("pipeline_stage", 0),
        "pipeline_label": layers.get("pipeline_label"),
        "market_cap_segment": seg.get("segment"),
        "market_cap_segment_basis": seg.get("basis"),
        "valuation_verdict": val.get("verdict"),
        "valuation_code": val.get("code"),
        "valuation_label": val.get("label"),
        "price_vs_iv_pct": val.get("price_vs_iv_pct"),
        "layer1_status": l1.get("status"),
        "layer1_counts": l1.get("counts"),
        "layer1_failed_summary": l1.get("failed_summary"),
        "layer1_checks": _slim(l1.get("checks")),
        "separate_ratings": layers.get("separate_ratings"),
        "moat_assessment": layers.get("moat_assessment"),
        "layer2_status": l2.get("status"),
        "layer2_counts": l2.get("counts"),
        "layer2_checks": _slim(l2.get("checks")),
        "layer3_status": l3.get("status"),
        "layer3_counts": l3.get("counts"),
        "layer3_checks": _slim(l3.get("checks")),
        "entry_signal": l3.get("signal"),
        "entry_reference": lv.get("entry_reference"),
        "stop_loss": lv.get("stop_loss"),
        "stop_method": lv.get("stop_method"),
        "target_1": lv.get("target_1"),
        "target_2": lv.get("target_2"),
        "risk_reward_t1": lv.get("risk_reward_t1"),
        "levels_note": lv.get("note"),
        "moat_source": l2.get("moat_type"),
        "moat_source_reason": l2.get("moat_reason"),
        "sentiment_label": sent.get("label"),
        "rsi14": tech.get("rsi14"),
        "technical_label": tech.get("label"),
        "pct_from_200dma": tech.get("pct_from_200dma"),
        "technicals_as_of": tech.get("as_of"),
        "valuation_methodology": model.get("valuation_methodology"),
    }


def _model_to_cache_row(model: Dict[str, Any]) -> Optional[DcfValuationCache]:
    if not model or not model.get("available"):
        return None
    sym = model["symbol"]
    dcf = model.get("dcf_valuation", {})
    wacc = model.get("wacc_breakdown", {})
    moat = model.get("moat_analysis", {})
    hb = model.get("historical_baseline", {})
    ver = model.get("verification_badge", {})
    tags = model.get("index_tags", [])
    tags_str = ",".join(tags) if isinstance(tags, list) else str(tags or "")

    # Store compact summary for fast screener grid rendering
    compact = {
        "symbol": sym,
        "ticker": sym,
        "company_name": model.get("company_name"),
        "company": model.get("company_name"),
        "market": model.get("market"),
        "exchange": model.get("exchange"),
        "index_tags": tags,
        "cik_or_isin": model.get("cik_or_isin"),
        "cik_label": model.get("cik_label"),
        "currency": model.get("currency"),
        "currency_symbol": model.get("currency_symbol"),
        "sector": model.get("sector"),
        "industry": model.get("industry"),
        "is_financial": model.get("is_financial"),
        "base_period": model.get("base_period"),
        "latest_accession_number": model.get("latest_accession_number"),
        "price": model.get("market_price"),
        "price_as_of": model.get("price_as_of"),
        "market_cap": model.get("market_cap"),
        "enterprise_value": model.get("enterprise_value"),
        "diluted_shares": model.get("diluted_shares"),
        "shares_basis": model.get("shares_basis"),
        "cash_definition": model.get("cash_definition"),
        "eps_ttm": dcf.get("eps_ttm"),
        "eps_basis": dcf.get("eps_basis"),
        "eps_period": dcf.get("eps_period"),
        "eps_type_tag": dcf.get("eps_type_tag"),
        "pe": dcf.get("pe_gaap_ttm"),
        "year1_revenue_check": model.get("year1_revenue_check"),
        "reconciliation_checks": model.get("reconciliation_checks"),
        "restatement_info": model.get("restatement_info"),
        "verdict_withheld": bool(model.get("verdict_withheld")),
        "verdict_withhold_reasons": model.get("verdict_withhold_reasons") or [],
        "roe": hb.get("roe_5y_avg_pct"),
        "roce_5y_avg": hb.get("roic_5y_avg_pct"),
        "roic_10y_avg": hb.get("roic_10y_avg_pct"),
        "de_ratio": hb.get("debt_to_equity"),
        "interest_coverage": hb.get("interest_coverage"),
        "current_ratio": hb.get("current_ratio"),
        "revenue_cagr_5y": hb.get("revenue_cagr_5y_pct"),
        "revenue_cagr_10y": hb.get("revenue_cagr_10y_pct"),
        "profit_cagr_5y": hb.get("net_income_cagr_5y_pct"),
        "operating_margin": hb.get("operating_margin_ttm_pct"),
        "fcf_margin": hb.get("fcf_margin_ttm_pct"),
        "wacc_pct": wacc.get("wacc_pct"),
        "risk_free_pct": wacc.get("risk_free_rate_pct"),
        "beta": wacc.get("beta"),
        "beta_high_flag": bool(wacc.get("beta_high_flag")),
        "beta_low_flag": bool(wacc.get("beta_low_flag")),
        "intrinsic_value": dcf.get("intrinsic_value_per_share"),
        "intrinsic_value_perpetuity": dcf.get("intrinsic_value_perpetuity"),
        "intrinsic_value_exit_multiple": dcf.get("intrinsic_value_exit_multiple"),
        "implied_g_from_exit_pct": dcf.get("implied_g_from_exit_pct"),
        "exit_implied_growth_warning": dcf.get("exit_implied_growth_warning"),
        "valuation_range": model.get("valuation_range"),
        "research_quality_score": model.get("research_quality_score"),
        "scenarios": model.get("scenarios"),
        "reverse_dcf": model.get("reverse_dcf"),
        "sensitivity_grid": model.get("sensitivity_grid"),
        "graham_number": dcf.get("graham_number"),
        "epv_intrinsic_value": dcf.get("epv_value"),
        "iv_method": dcf.get("iv_method"),
        "margin_of_safety_pct": dcf.get("margin_of_safety_pct"),
        "buy_zone_max": dcf.get("buy_zone_max"),
        "owner_earnings_ttm": dcf.get("owner_earnings_ttm"),
        "free_cash_flow_ttm": dcf.get("free_cash_flow_ttm"),
        "moat_score": moat.get("moat_score"),
        "moat_type": moat.get("moat_type"),
        "moat_reasons": moat.get("moat_reasons", []),
        "quality_score": moat.get("quality_score"),
        "consistent_positive_fcf": moat.get("consistent_positive_fcf"),
        "buffet_pass": bool(moat.get("buffet_pass")),
        "filters": moat.get("criteria", {}),
        "verification_status": ver.get("status"),
        "filing_source": ver.get("filing_source"),
        "latest_filing_date": ver.get("latest_filing_date"),
        "balance_sheet_check": ver.get("balance_sheet_check"),
        "cash_flow_check": ver.get("cash_flow_check"),
        "promoter_holding_pct": model.get("promoter_holding_pct"),
        "dividend_yield": model.get("dividend_yield_pct"),
        **_layer_summary(model),
        "dcf_computed": True,
        "updated_at": datetime.utcnow().isoformat(),
    }

    return DcfValuationCache(
        symbol=sym,
        market=model["market"],
        exchange=model.get("exchange"),
        index_tags=tags_str,
        company_name=model.get("company_name"),
        sector=model.get("sector"),
        currency=model.get("currency", "USD"),
        price=model.get("market_price"),
        market_cap=model.get("market_cap"),
        intrinsic_value=dcf.get("intrinsic_value_per_share"),
        margin_of_safety_pct=dcf.get("margin_of_safety_pct"),
        wacc_pct=wacc.get("wacc_pct"),
        moat_score=moat.get("moat_score"),
        quality_score=moat.get("quality_score"),
        buffet_pass=bool(moat.get("buffet_pass")),
        verification_status=ver.get("status"),
        filing_source=ver.get("filing_source"),
        summary_json=compact,
        updated_at=datetime.utcnow(),
    )


def compute_and_cache_ticker(symbol: str, force_refresh: bool = False) -> Optional[Dict[str, Any]]:
    """Compute 3-Statement DCF for one ticker and upsert into DcfValuationCache."""
    try:
        model = build_three_statement_dcf_model(symbol, force_refresh=force_refresh)
        row = _model_to_cache_row(model)
        if not row:
            return model
        db = SessionLocal()
        try:
            existing = db.query(DcfValuationCache).filter(DcfValuationCache.symbol == row.symbol).first()
            if existing:
                existing.market = row.market
                existing.exchange = row.exchange
                existing.index_tags = row.index_tags
                existing.company_name = row.company_name
                existing.sector = row.sector
                existing.currency = row.currency
                existing.price = row.price
                existing.market_cap = row.market_cap
                existing.intrinsic_value = row.intrinsic_value
                existing.margin_of_safety_pct = row.margin_of_safety_pct
                existing.wacc_pct = row.wacc_pct
                existing.moat_score = row.moat_score
                existing.quality_score = row.quality_score
                existing.buffet_pass = row.buffet_pass
                existing.verification_status = row.verification_status
                existing.filing_source = row.filing_source
                existing.summary_json = row.summary_json
                existing.updated_at = row.updated_at
            else:
                db.add(row)
            # Also enrich TickerMaster sector if discovered
            if model.get("sector"):
                tm = db.query(TickerMaster).filter(TickerMaster.symbol == row.symbol).first()
                if tm and not tm.sector:
                    tm.sector = model["sector"]
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
        return model
    except Exception as exc:
        logger.warning(f"compute_and_cache_ticker failed for {symbol}: {exc}")
        return None
    finally:
        gc.collect()


def _run_background_warm(market: str) -> None:
    m = market.upper()
    try:
        seeds = SEED_PRIORITY_US[:18] if m == "US" else SEED_PRIORITY_INDIA[:16]
        for sym in seeds:
            compute_and_cache_ticker(sym, False)
    finally:
        with _warm_lock:
            _warming_markets.discard(m)
        gc.collect()


def warm_initial_cache_if_needed(market: str) -> None:
    """Non-blocking cache warmup for low-memory cloud instances (never stalls HTTP requests)."""
    m = market.upper()
    db = SessionLocal()
    try:
        rows = db.query(DcfValuationCache).filter(DcfValuationCache.market == m).all()
        v2_count = sum(
            1 for r in rows if (r.summary_json or {}).get("schema_version", 0) >= DCF_CACHE_SCHEMA_VERSION
        )
    finally:
        db.close()

    if v2_count >= 12:
        return

    with _warm_lock:
        if m in _warming_markets:
            return
        _warming_markets.add(m)
    threading.Thread(target=_run_background_warm, args=(m,), daemon=True).start()


def upgrade_stale_cache_rows(market: Optional[str] = None, max_workers: int = 4) -> Dict[str, Any]:
    """Re-compute any DcfValuationCache rows below DCF_CACHE_SCHEMA_VERSION."""
    db = SessionLocal()
    try:
        q = db.query(DcfValuationCache)
        if market:
            m = "US" if market.upper() == "US" else "IN"
            q = q.filter(DcfValuationCache.market == m)
        rows = q.all()
        stale = [
            r.symbol for r in rows
            if (r.summary_json or {}).get("schema_version", 0) < DCF_CACHE_SCHEMA_VERSION
        ]
    finally:
        db.close()

    ok = 0
    failed: List[str] = []
    if stale:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            fmap = {ex.submit(compute_and_cache_ticker, sym, False): sym for sym in stale}
            for fut in as_completed(fmap):
                sym = fmap[fut]
                try:
                    res = fut.result()
                    if res and res.get("available"):
                        ok += 1
                    else:
                        failed.append(sym)
                except Exception:
                    failed.append(sym)
    return {"total_stale": len(stale), "upgraded": ok, "failed": failed}


def query_universe_screener(
    market: str = "US",
    index_filter: str = "ALL",
    search: Optional[str] = None,
    sector: Optional[str] = None,
    passes_only: bool = False,
    min_moat: int = 0,
    min_mos: Optional[float] = None,
    evaluated_only: bool = False,
    sort_by: str = "smart",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 50,
    min_layer: int = 0,
    segment: Optional[str] = None,
    valuation: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Query the FULL US (10,279) or India (2,648+) universe, merging live prices
    and cached 3-Statement DCF + Buffet Layer 1 + Moat metrics cleanly with pagination.
    Zero fake numbers: un-evaluated stocks clearly report dcf_computed=False and N/A metrics.
    """
    ensure_ticker_master_synced(force=False)
    m = "US" if market.upper() == "US" else "IN"
    warm_initial_cache_if_needed(m)

    # Strict Phase 1 rule: only Yahoo Finance and SEC EDGAR data are displayed (no Nasdaq API prices)
    nq_snap: Dict[str, Dict[str, Any]] = {}
    mkt_cfg = load_config(m)
    cur_sym = "$" if m == "US" else "₹"

    db = SessionLocal()
    try:
        # 1. Load evaluated DCF rows for this market
        cached_rows = db.query(DcfValuationCache).filter(DcfValuationCache.market == m).all()
        cached_map: Dict[str, Dict[str, Any]] = {
            r.symbol: dict(r.summary_json) for r in cached_rows if r.summary_json
        }

        # 2. Query TickerMaster filtered by market, index_tags, search, sector
        stmt = db.query(TickerMaster).filter(TickerMaster.market == m)
        if index_filter and index_filter != "ALL":
            stmt = stmt.filter(TickerMaster.index_tags.ilike(f"%{index_filter}%"))
        if search and search.strip():
            like = f"%{search.strip()}%"
            stmt = stmt.filter(
                or_(
                    TickerMaster.symbol.ilike(like),
                    TickerMaster.raw_symbol.ilike(like),
                    TickerMaster.company_name.ilike(like),
                    TickerMaster.cik_or_isin.ilike(like),
                )
            )
        master_rows = stmt.all()
    finally:
        db.close()

    items: List[Dict[str, Any]] = []
    evaluated_count = 0
    passes_count = 0
    stage_counts = {"layer1": 0, "layer2": 0, "layer3": 0}

    for tm in master_rows:
        sym = tm.symbol
        cached = cached_map.get(sym)
        if cached:
            evaluated_count += 1
            if cached.get("buffet_pass"):
                passes_count += 1
            st = int(cached.get("pipeline_stage") or 0)
            if st >= 1:
                stage_counts["layer1"] += 1
            if st >= 2:
                stage_counts["layer2"] += 1
            if st >= 3:
                stage_counts["layer3"] += 1

            # Merge index_tags/alt_symbol cleanly
            merged = dict(cached)
            merged["index_tags"] = [t for t in (tm.index_tags or "").split(",") if t]
            merged["cik_or_isin"] = tm.cik_or_isin
            merged["alt_symbol"] = tm.alt_symbol
            if not merged.get("market_cap_segment"):
                seg_info = market_cap_segment(merged.get("market_cap"), m, mkt_cfg)
                merged["market_cap_segment"] = seg_info.get("segment")
                merged["market_cap_segment_basis"] = seg_info.get("basis")
            if not merged.get("valuation_verdict"):
                val_info = classify_valuation(
                    merged.get("price"),
                    merged.get("intrinsic_value"),
                    merged.get("margin_of_safety_pct"),
                    mkt_cfg,
                    cur_sym,
                )
                merged["valuation_verdict"] = val_info.get("verdict")
                merged["valuation_code"] = val_info.get("code")
                merged["valuation_label"] = val_info.get("label")
                merged["price_vs_iv_pct"] = val_info.get("price_vs_iv_pct")
        else:
            if (
                evaluated_only
                or passes_only
                or min_moat > 0
                or min_mos is not None
                or min_layer > 0
                or (valuation and valuation.upper() != "ALL")
            ):
                continue
            snap = nq_snap.get(sym, {})
            seg_info = market_cap_segment(snap.get("market_cap"), m, mkt_cfg)
            merged = {
                "symbol": sym,
                "ticker": sym,
                "company_name": tm.company_name,
                "company": tm.company_name,
                "market": m,
                "exchange": tm.exchange,
                "index_tags": [t for t in (tm.index_tags or "").split(",") if t],
                "cik_or_isin": tm.cik_or_isin,
                "alt_symbol": tm.alt_symbol,
                "currency": tm.currency,
                "currency_symbol": cur_sym,
                "sector": tm.sector or snap.get("sector"),
                "industry": snap.get("industry"),
                "price": snap.get("price"),
                "change_pct": snap.get("change_pct"),
                "market_cap": snap.get("market_cap"),
                "market_cap_segment": seg_info.get("segment"),
                "market_cap_segment_basis": seg_info.get("basis"),
                "valuation_verdict": "N/A",
                "valuation_code": "NA",
                "valuation_label": "Pending DCF",
                "price_vs_iv_pct": None,
                "layers_available": False,
                "pipeline_stage": 0,
                "intrinsic_value": None,
                "margin_of_safety_pct": None,
                "wacc_pct": None,
                "moat_score": None,
                "quality_score": None,
                "buffet_pass": False,
                "verification_status": "PENDING_DCF",
                "filing_source": "SEC EDGAR 10-K / 10-Q" if m == "US" else "Yahoo Finance (Ind-AS Statements)",
                "dcf_computed": False,
            }

        if sector and sector.strip():
            sec_txt = str(merged.get("sector") or "").lower()
            if sector.strip().lower() not in sec_txt:
                continue
        if segment and segment.strip() and segment.strip().upper() != "ALL":
            if str(merged.get("market_cap_segment") or "").lower() != segment.strip().lower():
                continue
        if valuation and valuation.strip() and valuation.strip().upper() != "ALL":
            if str(merged.get("valuation_verdict") or "").lower() != valuation.strip().lower():
                continue
        if passes_only and not merged.get("buffet_pass"):
            continue
        if min_layer > 0 and int(merged.get("pipeline_stage") or 0) < min_layer:
            continue
        if min_moat > 0 and (merged.get("moat_score") or 0) < min_moat:
            continue
        if min_mos is not None:
            mos_v = merged.get("margin_of_safety_pct")
            if mos_v is None or mos_v < min_mos:
                continue

        items.append(merged)

    # Sort cleanly
    reverse = sort_dir.lower() != "asc"

    def _sort_key(x: Dict[str, Any]):
        if sort_by == "smart":
            return (
                x.get("pipeline_stage") or 0,
                1 if x.get("buffet_pass") else 0,
                1 if x.get("dcf_computed") else 0,
                x.get("moat_score") if x.get("moat_score") is not None else -1,
                x.get("margin_of_safety_pct") if x.get("margin_of_safety_pct") is not None else -9999,
                x.get("market_cap") or 0,
            )
        val = x.get(sort_by)
        if val is None:
            return (-1 if reverse else 1e18, 0)
        return (1 if not reverse else -1, val) if isinstance(val, str) else (val, 0)

    if sort_by == "smart":
        items.sort(key=_sort_key, reverse=True)
    else:
        has_str = any(isinstance(x.get(sort_by), str) for x in items)
        if has_str:
            items.sort(
                key=lambda x: (
                    x.get(sort_by) is not None,
                    str(x.get(sort_by) or "").lower(),
                ),
                reverse=reverse,
            )
        else:
            items.sort(
                key=lambda x: (
                    x.get(sort_by) is not None,
                    float(x.get(sort_by)) if isinstance(x.get(sort_by), (int, float)) else float("-inf"),
                ),
                reverse=reverse,
            )

    total_matching = len(items)
    total_pages = max(1, (total_matching + page_size - 1) // page_size)
    page = max(1, min(page, total_pages))
    start = (page - 1) * page_size
    page_items = items[start : start + page_size]

    return {
        "market": m,
        "currency": "USD" if m == "US" else "INR",
        "currency_symbol": "$" if m == "US" else "₹",
        "index_filter": index_filter,
        "total_universe_matching": total_matching,
        "total_evaluated_in_market": evaluated_count,
        "total_passes_in_market": passes_count,
        "stage_counts": stage_counts,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "stocks": page_items,
    }


# ─── Rate-Limited Background Batch Worker ──────────────────────────────────────

def create_dcf_batch_job(market: str, total: int) -> str:
    job_id = f"dcf_{str(uuid.uuid4())[:8]}"
    db = SessionLocal()
    try:
        db.add(DcfBatchJob(
            job_id=job_id,
            market=market.upper(),
            status="pending",
            progress=0.0,
            processed=0,
            total=total,
            current_symbol="Queued",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        ))
        db.commit()
    finally:
        db.close()
    return job_id


def get_dcf_batch_job(job_id: str) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        j = db.query(DcfBatchJob).filter(DcfBatchJob.job_id == job_id).first()
        if not j:
            return None
        return {
            "job_id": j.job_id,
            "market": j.market,
            "status": j.status,
            "progress": j.progress,
            "processed": j.processed,
            "total": j.total,
            "current_symbol": j.current_symbol,
            "error": j.error,
            "updated_at": j.updated_at.isoformat() if j.updated_at else None,
        }
    finally:
        db.close()


def run_dcf_batch_worker(
    job_id: str,
    market: str,
    index_filter: str = "ALL",
    limit: int = 50,
    force_refresh: bool = False,
) -> None:
    """
    Rate-limited background batch worker computing 3-Statement DCF across
    selected index/market universe tickers.
    """
    m = "US" if market.upper() == "US" else "IN"
    mkt_cfg = load_config(m)
    cur_sym = "$" if m == "US" else "₹"

    db = SessionLocal()
    try:
        stmt = db.query(TickerMaster).filter(TickerMaster.market == m)
        if index_filter and index_filter != "ALL":
            stmt = stmt.filter(TickerMaster.index_tags.ilike(f"%{index_filter}%"))
        candidates = [r.symbol for r in stmt.all()]
        already = {
            r.symbol for r in db.query(DcfValuationCache.symbol).filter(DcfValuationCache.market == m).all()
        }
    finally:
        db.close()

    seed_list = SEED_PRIORITY_US if m == "US" else SEED_PRIORITY_INDIA
    priority_set = {s: idx for idx, s in enumerate(seed_list)}
    candidates.sort(key=lambda s: priority_set.get(s, 99999))

    if not force_refresh:
        candidates = [s for s in candidates if s not in already] or candidates

    batch = candidates[:max(1, min(limit, 200))]
    total = max(1, len(batch))

    db = SessionLocal()
    try:
        j = db.query(DcfBatchJob).filter(DcfBatchJob.job_id == job_id).first()
        if j:
            j.status = "running"
            j.total = len(batch)
            db.commit()
    finally:
        db.close()

    try:
        for i, sym in enumerate(batch):
            compute_and_cache_ticker(sym, force_refresh=force_refresh)
            db = SessionLocal()
            try:
                j = db.query(DcfBatchJob).filter(DcfBatchJob.job_id == job_id).first()
                if j:
                    j.processed = i + 1
                    j.progress = round(((i + 1) / total) * 100.0, 1)
                    j.current_symbol = sym
                    j.updated_at = datetime.utcnow()
                    db.commit()
            finally:
                db.close()

        db = SessionLocal()
        try:
            j = db.query(DcfBatchJob).filter(DcfBatchJob.job_id == job_id).first()
            if j:
                j.status = "completed"
                j.progress = 100.0
                j.current_symbol = f"Completed {len(batch)} tickers"
                j.updated_at = datetime.utcnow()
                db.commit()
        finally:
            db.close()
    except Exception as exc:
        db = SessionLocal()
        try:
            j = db.query(DcfBatchJob).filter(DcfBatchJob.job_id == job_id).first()
            if j:
                j.status = "failed"
                j.error = str(exc)
                db.commit()
        finally:
            db.close()
