"""
Buffet Screener Threshold Config (ONE config file per market)
=============================================================
Files: finding-alpha/buffet_config/config_us.json and config_india.json
Edit those JSON files to change any threshold. Missing keys are filled from
the defaults below (existing user values are never overwritten).
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_DIR = os.path.normpath(os.path.join(_DIR, "..", "..", "buffet_config"))
os.makedirs(CONFIG_DIR, exist_ok=True)

_COMMON_DEFAULTS: Dict[str, Any] = {
    # Layer 1 hard filters
    "min_roe_5y": 15.0,
    "min_roce_5y": 15.0,
    "min_roce_10y": 15.0,
    "max_de_ratio": 0.3,
    "min_interest_coverage": 4.0,
    "min_sales_growth_5y": 10.0,
    "margin_of_safety": 0.30,          # price <= (1 - 0.30) x intrinsic value
    "min_years_for_5y_avg": 3,         # fewer FY available -> check is N/A
    "min_years_for_10y_avg": 8,        # fewer FY available -> 10Y check is N/A
    # Layer 2 scorecard gates
    "layer2_min_moat_score": 6,
    # Layer 3 entry / exit rules
    "layer3_max_rsi": 60.0,
    "layer3_support_proximity_pct": 5.0,
    "stop_loss_pct": 8.0,              # tighter end of the 8-10% rule
    "stop_below_support_pct": 1.0,
    "target1_iv_multiple": 0.85,
    "target2_iv_multiple": 1.0,
    "exit_min_roce": 15.0,
    "graham_multiplier": 22.5,
}

DEFAULT_CONFIG_US: Dict[str, Any] = {
    **_COMMON_DEFAULTS,
    "min_market_cap_usd": 500_000_000,
    "min_eps_growth_5y": 10.0,
    # Market-cap size segments (USD) - common US convention (ASSUMPTION)
    "segment_mega_usd": 200_000_000_000,
    "segment_large_usd": 10_000_000_000,
    "segment_mid_usd": 2_000_000_000,
    "segment_small_usd": 300_000_000,
    "currency": "USD",
    "currency_symbol": "$",
}

DEFAULT_CONFIG_INDIA: Dict[str, Any] = {
    **_COMMON_DEFAULTS,
    "min_market_cap_cr": 500,
    "min_profit_growth_5y": 10.0,
    "max_promoter_pledged_pct": 0.0,
    # Market-cap size segments (Rs. Cr) - approx. AMFI cut-offs, revised half-yearly (ASSUMPTION)
    "segment_large_cr": 100_000,
    "segment_mid_cr": 33_000,
    "segment_small_cr": 5_000,
    "currency": "INR",
    "currency_symbol": "\u20b9",
}


def _market_key(market: str) -> str:
    m = (market or "us").strip().lower()
    return "india" if m in ("in", "india", "ind") or m.startswith("ind") else "us"


def config_path(market: str) -> str:
    return os.path.join(CONFIG_DIR, f"config_{_market_key(market)}.json")


def load_config(market: str) -> Dict[str, Any]:
    """Load thresholds for 'US' or 'IN'. User values win; missing keys get defaults."""
    key = _market_key(market)
    defaults = DEFAULT_CONFIG_US if key == "us" else DEFAULT_CONFIG_INDIA
    path = config_path(market)
    user_cfg: Dict[str, Any] = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                user_cfg = json.load(f) or {}
        except Exception:
            user_cfg = {}
    merged = {**defaults, **user_cfg}
    if merged != user_cfg:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(merged, f, indent=2, ensure_ascii=False)
        except Exception:
            pass
    return merged


def save_config(market: str, cfg: Dict[str, Any]) -> None:
    with open(config_path(market), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
