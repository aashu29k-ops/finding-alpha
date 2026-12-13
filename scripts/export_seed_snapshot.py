"""
Export compact, verified real-data snapshot from local finding_alpha.db into
backend/data/seed_snapshot.json.gz for fast zero-OOM cloud startup on Render.
"""
from __future__ import annotations

import gzip
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "backend"))
os.chdir(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)

from database import (
    SessionLocal,
    TickerMaster,
    SecCikMapping,
    DcfValuationCache,
    MacroSeriesCache,
)

OUT_PATH = os.path.join(BACKEND_DIR, "data", "seed_snapshot.json.gz")


def _iso(dt):
    return dt.isoformat() if dt else None


def main():
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    db = SessionLocal()
    try:
        tm_rows = db.query(TickerMaster).all()
        cik_rows = db.query(SecCikMapping).all()
        dcf_rows = db.query(DcfValuationCache).all()
        macro_keep = {
            "INDIA_10Y_GSEC",
            "INDIA_BUFFETT_INDICATOR",
            "US_GDP",
            "NEWS_BRIEF_DAILY",
            "NEWS_BRIEF_WEEKLY",
            "NEWS_BRIEF_V2_DAILY",
            "NEWS_BRIEF_V2_WEEKLY",
        }
        macro_rows = [
            m for m in db.query(MacroSeriesCache).all()
            if (m.series_id or "") in macro_keep
        ]

        payload = {
            "ticker_master": [
                {
                    "symbol": r.symbol,
                    "raw_symbol": r.raw_symbol,
                    "company_name": r.company_name,
                    "market": r.market,
                    "exchange": r.exchange,
                    "cik_or_isin": r.cik_or_isin,
                    "currency": r.currency,
                    "sector": r.sector,
                    "index_tags": r.index_tags,
                    "alt_symbol": r.alt_symbol,
                    "updated_at": _iso(r.updated_at),
                }
                for r in tm_rows
            ],
            "sec_cik_map": [
                {
                    "ticker": r.ticker,
                    "cik": r.cik,
                    "company_name": r.company_name,
                    "updated_at": _iso(r.updated_at),
                }
                for r in cik_rows
            ],
            "dcf_valuation_cache": [
                {
                    "symbol": r.symbol,
                    "market": r.market,
                    "exchange": r.exchange,
                    "index_tags": r.index_tags,
                    "company_name": r.company_name,
                    "sector": r.sector,
                    "currency": r.currency,
                    "price": r.price,
                    "market_cap": r.market_cap,
                    "intrinsic_value": r.intrinsic_value,
                    "margin_of_safety_pct": r.margin_of_safety_pct,
                    "wacc_pct": r.wacc_pct,
                    "moat_score": r.moat_score,
                    "quality_score": r.quality_score,
                    "buffet_pass": r.buffet_pass,
                    "verification_status": r.verification_status,
                    "filing_source": r.filing_source,
                    "summary_json": r.summary_json,
                    "updated_at": _iso(r.updated_at),
                }
                for r in dcf_rows
            ],
            "sec_macro_cache": [
                {
                    "series_id": r.series_id,
                    "data_json": r.data_json,
                    "fetched_at": _iso(r.fetched_at),
                }
                for r in macro_rows
            ],
        }
    finally:
        db.close()

    with gzip.open(OUT_PATH, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(payload, f, separators=(",", ":"))

    size_mb = os.path.getsize(OUT_PATH) / (1024 * 1024)
    print(
        f"Exported {OUT_PATH} ({size_mb:.2f} MB): "
        f"ticker_master={len(payload['ticker_master'])}, "
        f"sec_cik_map={len(payload['sec_cik_map'])}, "
        f"dcf_valuation_cache={len(payload['dcf_valuation_cache'])}, "
        f"sec_macro_cache={len(payload['sec_macro_cache'])}"
    )


if __name__ == "__main__":
    main()
