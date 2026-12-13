"""
SEC EDGAR Company Facts Ingestion & Normalization Service
=========================================================
Fetches, caches, and normalizes official XBRL financial data from:
  - Ticker -> CIK mapping: https://www.sec.gov/files/company_tickers.json
  - Company Facts API:    https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json

Compliance:
  - Mandatory SEC User-Agent header ("FindingAlpha Research@findingalpha.local")
  - Thread-safe rate limiter capped at 8 requests/sec (SEC limit is 10 req/sec)
  - Persistent SQLite + local JSON caching to minimize SEC API calls
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests

from database import SessionLocal, SecCikMapping, SecFactsCache

SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "FindingAlpha Research@findingalpha.local")
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS_URL_TMPL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
SEC_SUBMISSIONS_URL_TMPL = "https://data.sec.gov/submissions/CIK{cik}.json"

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_SEC_DISK_CACHE_DIR = os.path.abspath(os.path.join(_BASE_DIR, "..", "cache", "sec"))
os.makedirs(_SEC_DISK_CACHE_DIR, exist_ok=True)

# Non-US Yahoo Finance exchange suffixes that are not domestic SEC 10-K/10-Q filers
NON_US_SUFFIXES = (
    ".NS", ".BO", ".L", ".TO", ".V", ".AX", ".HK", ".DE", ".PA",
    ".SW", ".T", ".SS", ".SZ", ".KS", ".KQ", ".SI", ".TW", ".SA", ".MX",
)


class _RateLimiter:
    """Thread-safe sliding-window rate limiter for SEC EDGAR compliance."""

    def __init__(self, max_per_second: float = 8.0):
        self.min_interval = 1.0 / max_per_second
        self._lock = threading.Lock()
        self._last_ts = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_ts
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)
            self._last_ts = time.monotonic()


_sec_limiter = _RateLimiter(max_per_second=8.0)
_cik_mem_cache: Dict[str, Dict[str, str]] = {}
_cik_mem_loaded_at: float = 0.0
_cik_lock = threading.Lock()
_facts_mem_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_facts_lock = threading.Lock()


def _sec_headers() -> Dict[str, str]:
    return {
        "User-Agent": SEC_USER_AGENT,
        "Accept-Encoding": "gzip, deflate",
        "Accept": "application/json",
    }


def _ticker_variants(ticker: str) -> List[str]:
    """Generate ticker lookup variants between Yahoo Finance and SEC EDGAR formats."""
    t = ticker.upper().strip()
    variants = [t]
    if "-" in t:
        variants.append(t.replace("-", "."))
        variants.append(t.replace("-", ""))
    if "." in t and not any(t.endswith(sfx) for sfx in NON_US_SUFFIXES):
        variants.append(t.replace(".", "-"))
        variants.append(t.replace(".", ""))
    return list(dict.fromkeys(variants))


def is_likely_non_us_ticker(ticker: str) -> bool:
    t = ticker.upper().strip()
    return any(t.endswith(sfx) for sfx in NON_US_SUFFIXES)


def _load_cik_directory(force_refresh: bool = False) -> Dict[str, Dict[str, str]]:
    """Load ticker -> {cik, company_name} mapping from memory, SQLite, or SEC."""
    global _cik_mem_cache, _cik_mem_loaded_at

    with _cik_lock:
        if not force_refresh and _cik_mem_cache and (time.time() - _cik_mem_loaded_at < 3600 * 6):
            return _cik_mem_cache

        db = SessionLocal()
        try:
            count = db.query(SecCikMapping).count()
            sample = db.query(SecCikMapping).first()
            stale = True
            if count > 1000 and sample and sample.updated_at:
                if datetime.utcnow() - sample.updated_at < timedelta(days=7):
                    stale = False

            if not force_refresh and not stale:
                rows = db.query(SecCikMapping).all()
                mapping = {
                    r.ticker: {"cik": r.cik, "company_name": r.company_name or r.ticker}
                    for r in rows
                }
                _cik_mem_cache = mapping
                _cik_mem_loaded_at = time.time()
                return mapping
        finally:
            db.close()

        # Fetch fresh directory from SEC
        _sec_limiter.wait()
        resp = requests.get(SEC_TICKERS_URL, headers=_sec_headers(), timeout=20)
        resp.raise_for_status()
        raw = resp.json()

        mapping: Dict[str, Dict[str, str]] = {}
        now = datetime.utcnow()
        records = []
        for entry in raw.values():
            tk = str(entry.get("ticker", "")).upper().strip()
            cik_int = entry.get("cik_str")
            title = str(entry.get("title", "")).strip()
            if not tk or cik_int is None:
                continue
            cik_padded = str(int(cik_int)).zfill(10)
            mapping[tk] = {"cik": cik_padded, "company_name": title}
            records.append(SecCikMapping(ticker=tk, cik=cik_padded, company_name=title, updated_at=now))

        db = SessionLocal()
        try:
            db.query(SecCikMapping).delete()
            db.bulk_save_objects(records)
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

        _cik_mem_cache = mapping
        _cik_mem_loaded_at = time.time()
        return mapping


def resolve_cik(ticker: str) -> Optional[Dict[str, str]]:
    """
    Resolve a stock ticker to its 10-digit zero-padded SEC CIK.
    Returns None gracefully for non-US tickers or unknown symbols.
    """
    t = ticker.upper().strip()
    if not t or is_likely_non_us_ticker(t):
        return None

    try:
        directory = _load_cik_directory()
    except Exception:
        return None

    for variant in _ticker_variants(t):
        if variant in directory:
            info = directory[variant]
            return {
                "ticker": t,
                "sec_ticker": variant,
                "cik": info["cik"],
                "company_name": info["company_name"],
            }
    return None


# ─── GAAP Tag Normalization Rules ──────────────────────────────────────────────

# Flow metrics (duration-based: 10-K full year vs 10-Q quarter/YTD)
FLOW_TAG_MAP: Dict[str, List[Tuple[str, str]]] = {
    "revenue": [
        ("us-gaap", "Revenues"),
        ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
        ("us-gaap", "SalesRevenueNet"),
        ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
        ("us-gaap", "SalesRevenueGoodsNet"),
        ("us-gaap", "SalesRevenueServicesNet"),
        ("us-gaap", "RevenuesNetOfInterestExpense"),
        ("us-gaap", "InterestAndDividendIncomeOperating"),
    ],
    "cost_of_revenue": [
        ("us-gaap", "CostOfGoodsAndServicesSold"),
        ("us-gaap", "CostOfRevenue"),
        ("us-gaap", "CostOfGoodsSold"),
        ("us-gaap", "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"),
    ],
    "gross_profit": [
        ("us-gaap", "GrossProfit"),
    ],
    "sga_expense": [
        ("us-gaap", "SellingGeneralAndAdministrativeExpense"),
        ("us-gaap", "GeneralAndAdministrativeExpense"),
    ],
    "rd_expense": [
        ("us-gaap", "ResearchAndDevelopmentExpense"),
        ("us-gaap", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"),
    ],
    "operating_expenses": [
        ("us-gaap", "OperatingExpenses"),
        ("us-gaap", "CostsAndExpenses"),
    ],
    "operating_income": [
        ("us-gaap", "OperatingIncomeLoss"),
        ("us-gaap", "IncomeLossFromContinuingOperationsBeforeInterestAndTaxes"),
    ],
    "net_income": [
        ("us-gaap", "NetIncomeLoss"),
        ("us-gaap", "ProfitLoss"),
        ("us-gaap", "NetIncomeLossAvailableToCommonStockholdersBasic"),
    ],
    "interest_expense": [
        ("us-gaap", "InterestExpense"),
        ("us-gaap", "InterestExpenseDebt"),
        ("us-gaap", "InterestAndDebtExpense"),
        ("us-gaap", "InterestExpenseNonoperating"),
    ],
    "depreciation_amortization": [
        ("us-gaap", "DepreciationDepletionAndAmortization"),
        ("us-gaap", "DepreciationAndAmortization"),
        ("us-gaap", "Depreciation"),
        ("us-gaap", "AmortizationOfIntangibleAssets"),
    ],
    "operating_cash_flow": [
        ("us-gaap", "NetCashProvidedByUsedInOperatingActivities"),
        ("us-gaap", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"),
    ],
    "capex": [
        ("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment"),
        ("us-gaap", "PaymentsToAcquireProductiveAssets"),
        ("us-gaap", "CapitalExpendituresIncurredButNotYetPaid"),
        ("us-gaap", "PaymentsForCapitalImprovements"),
        ("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets"),
    ],
    "dividends_paid": [
        ("us-gaap", "PaymentsOfDividendsCommonStock"),
        ("us-gaap", "PaymentsOfDividends"),
    ],
    "diluted_shares_flow": [
        ("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding"),
        ("us-gaap", "WeightedAverageNumberOfSharesOutstandingBasic"),
    ],
    "income_tax_expense": [
        ("us-gaap", "IncomeTaxExpenseBenefit"),
    ],
    "pretax_income": [
        ("us-gaap", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"),
        ("us-gaap", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"),
    ],
    "eps_diluted": [
        ("us-gaap", "EarningsPerShareDiluted"),
    ],
    "eps_basic": [
        ("us-gaap", "EarningsPerShareBasic"),
    ],
}

# Instant metrics (balance sheet point-in-time)
INSTANT_TAG_MAP: Dict[str, List[Tuple[str, str]]] = {
    "total_assets": [
        ("us-gaap", "Assets"),
    ],
    "total_liabilities": [
        ("us-gaap", "Liabilities"),
    ],
    "stockholders_equity": [
        ("us-gaap", "StockholdersEquity"),
        ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
    ],
    "minority_interest": [
        ("us-gaap", "MinorityInterest"),
        ("us-gaap", "RedeemableNoncontrollingInterestEquityCarryingAmount"),
    ],
    "accounts_receivable": [
        ("us-gaap", "AccountsReceivableNetCurrent"),
        ("us-gaap", "ReceivablesNetCurrent"),
    ],
    "inventory": [
        ("us-gaap", "InventoryNet"),
        ("us-gaap", "InventoryFinishedGoodsNetOfReserves"),
    ],
    "accounts_payable": [
        ("us-gaap", "AccountsPayableCurrent"),
        ("us-gaap", "AccountsPayableAndAccruedLiabilitiesCurrent"),
    ],
    "ppe_net": [
        ("us-gaap", "PropertyPlantAndEquipmentNet"),
    ],
    "long_term_debt": [
        ("us-gaap", "LongTermDebtNoncurrent"),
        ("us-gaap", "LongTermDebt"),
        ("us-gaap", "LongTermDebtAndCapitalLeaseObligations"),
        ("us-gaap", "DebtLongtermAndShorttermCombinedAmount"),
    ],
    "short_term_debt": [
        ("us-gaap", "LongTermDebtCurrent"),
        ("us-gaap", "ShortTermBorrowings"),
        ("us-gaap", "DebtCurrent"),
    ],
    "current_assets": [
        ("us-gaap", "AssetsCurrent"),
    ],
    "current_liabilities": [
        ("us-gaap", "LiabilitiesCurrent"),
    ],
    "cash_and_equivalents": [
        ("us-gaap", "CashAndCashEquivalentsAtCarryingValue"),
        ("us-gaap", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"),
        ("us-gaap", "Cash"),
    ],
    "short_term_investments": [
        ("us-gaap", "MarketableSecuritiesCurrent"),
        ("us-gaap", "DebtSecuritiesCurrent"),
        ("us-gaap", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"),
        ("us-gaap", "AvailableForSaleSecuritiesCurrent"),
        ("us-gaap", "ShortTermInvestments"),
        ("us-gaap", "OtherShortTermInvestments"),
    ],
    "cash_and_st_investments_combined": [
        ("us-gaap", "CashCashEquivalentsAndShortTermInvestments"),
        ("us-gaap", "CashCashEquivalentsAndMarketableSecurities"),
    ],
    "common_shares_outstanding": [
        ("dei", "EntityCommonStockSharesOutstanding"),
        ("us-gaap", "CommonStockSharesOutstanding"),
    ],
}

SEC_SCHEMA_VERSION = 4
_COMBINED_DEBT_TAGS = {"us-gaap:DebtLongtermAndShorttermCombinedAmount"}

VALID_ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "40-F"}
VALID_QUARTER_FORMS = {"10-Q", "10-Q/A"}
VALID_FORMS = VALID_ANNUAL_FORMS | VALID_QUARTER_FORMS


def _parse_date(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str[:10], "%Y-%m-%d")
    except Exception:
        return None


def _extract_metric_observations(
    facts_root: Dict[str, Any],
    tag_specs: List[Tuple[str, str]],
    expected_unit: str,
    is_flow: bool,
) -> List[Dict[str, Any]]:
    """Extract normalized XBRL observations with exact filing dates and period durations."""
    observations: List[Dict[str, Any]] = []
    min_year = datetime.utcnow().year - 13  # keep ~12+ years for 10Y CAGR & backtests

    for priority, (taxonomy, tag_name) in enumerate(tag_specs):
        tag_obj = facts_root.get(taxonomy, {}).get(tag_name)
        if not tag_obj:
            continue
        units = tag_obj.get("units", {})
        unit_items = units.get(expected_unit)
        if not unit_items and expected_unit == "USD":
            unit_items = units.get("USD")
        if not unit_items:
            continue

        for item in unit_items:
            form = str(item.get("form", "")).upper().strip()
            if form not in VALID_FORMS:
                continue
            end_str = item.get("end")
            filed_str = item.get("filed")
            val = item.get("val")
            if not end_str or not filed_str or val is None:
                continue
            end_dt = _parse_date(end_str)
            if not end_dt or end_dt.year < min_year:
                continue

            start_str = item.get("start")
            days: Optional[int] = None
            period_kind = "instant"

            if is_flow:
                start_dt = _parse_date(start_str)
                if not start_dt:
                    continue
                days = (end_dt - start_dt).days
                if 300 <= days <= 390:
                    period_kind = "annual"
                elif 70 <= days <= 110:
                    period_kind = "quarter"
                elif 150 <= days <= 299:
                    period_kind = "ytd"
                else:
                    continue
            else:
                if start_str is not None:
                    # Instant balance sheet tags should not have a start date
                    continue

            frame_str = str(item.get("frame") or "").upper().strip()
            observations.append({
                "val": float(val),
                "end": end_str[:10],
                "start": start_str[:10] if start_str else None,
                "filed": filed_str[:10],
                "form": form,
                "fy": item.get("fy"),
                "fp": str(item.get("fp", "")).upper(),
                "frame": frame_str or None,
                "accn": item.get("accn"),
                "tag": f"{taxonomy}:{tag_name}",
                "priority": priority,
                "kind": period_kind,
                "days": days,
            })

    return observations


def _normalize_company_facts(raw_json: Dict[str, Any], ticker: str, cik: str) -> Dict[str, Any]:
    """Convert raw SEC CompanyFacts JSON into a compact, query-ready normalized payload."""
    facts_root = raw_json.get("facts", {})
    entity_name = raw_json.get("entityName") or ticker

    metrics: Dict[str, List[Dict[str, Any]]] = {}

    for metric_name, specs in FLOW_TAG_MAP.items():
        if metric_name == "diluted_shares_flow":
            unit = "shares"
        elif metric_name in ("eps_diluted", "eps_basic"):
            unit = "USD/shares"
        else:
            unit = "USD"
        metrics[metric_name] = _extract_metric_observations(facts_root, specs, unit, is_flow=True)

    for metric_name, specs in INSTANT_TAG_MAP.items():
        unit = "shares" if metric_name == "common_shares_outstanding" else "USD"
        metrics[metric_name] = _extract_metric_observations(facts_root, specs, unit, is_flow=False)

    return {
        "schema_version": SEC_SCHEMA_VERSION,
        "ticker": ticker.upper(),
        "cik": cik,
        "entity_name": entity_name,
        "fetched_at": datetime.utcnow().isoformat(),
        "metrics": metrics,
    }


def get_sec_company_facts(ticker: str, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Retrieve normalized SEC EDGAR Company Facts for a ticker.
    Gracefully handles non-US tickers with status='Non-SEC Filer'.
    """
    t = ticker.upper().strip()
    cik_info = resolve_cik(t)
    if not cik_info:
        return {
            "ticker": t,
            "cik": None,
            "is_sec_filer": False,
            "sec_status": "Non-SEC Filer",
            "entity_name": None,
            "metrics": {},
        }

    cik = cik_info["cik"]

    with _facts_lock:
        if not force_refresh and cik in _facts_mem_cache:
            ts, payload = _facts_mem_cache[cik]
            if time.time() - ts < 3600 * 6:
                return payload

    # Check SQLite cache
    if not force_refresh:
        db = SessionLocal()
        try:
            row = db.query(SecFactsCache).filter(SecFactsCache.cik == cik).first()
            if row and row.fetched_at and (datetime.utcnow() - row.fetched_at < timedelta(hours=24)):
                payload = dict(row.normalized_json)
                if payload.get("schema_version") == SEC_SCHEMA_VERSION:
                    payload["is_sec_filer"] = True
                    payload["sec_status"] = "SEC EDGAR"
                    payload["ticker"] = t
                    with _facts_lock:
                        _facts_mem_cache[cik] = (time.time(), payload)
                    return payload
        finally:
            db.close()

    # Check raw disk cache before hitting SEC API (24h TTL)
    disk_path = os.path.join(_SEC_DISK_CACHE_DIR, f"CIK{cik}.json")
    raw_json: Optional[Dict[str, Any]] = None
    if not force_refresh and os.path.exists(disk_path):
        if time.time() - os.path.getmtime(disk_path) < 86400:
            try:
                with open(disk_path, "r", encoding="utf-8") as f:
                    raw_json = json.load(f)
            except Exception:
                raw_json = None

    if raw_json is None:
        _sec_limiter.wait()
        url = SEC_FACTS_URL_TMPL.format(cik=cik)
        resp = requests.get(url, headers=_sec_headers(), timeout=25)
        if resp.status_code == 404:
            return {
                "ticker": t,
                "cik": cik,
                "is_sec_filer": False,
                "sec_status": "Non-SEC Filer",
                "entity_name": cik_info.get("company_name"),
                "metrics": {},
            }
        resp.raise_for_status()
        raw_json = resp.json()
        try:
            with open(disk_path, "w", encoding="utf-8") as f:
                json.dump(raw_json, f)
        except Exception:
            pass

    normalized = _normalize_company_facts(raw_json, t, cik)
    normalized["is_sec_filer"] = True
    normalized["sec_status"] = "SEC EDGAR"

    # Persist compact normalized facts in SQLite
    db = SessionLocal()
    try:
        existing = db.query(SecFactsCache).filter(SecFactsCache.cik == cik).first()
        if existing:
            existing.ticker = t
            existing.entity_name = normalized["entity_name"]
            existing.normalized_json = normalized
            existing.fetched_at = datetime.utcnow()
        else:
            db.add(SecFactsCache(
                cik=cik,
                ticker=t,
                entity_name=normalized["entity_name"],
                normalized_json=normalized,
                fetched_at=datetime.utcnow(),
            ))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()

    with _facts_lock:
        _facts_mem_cache[cik] = (time.time(), normalized)

    return normalized


# ─── Point-in-Time & Multi-Year Extraction Helpers ────────────────────────────

def _select_annual_series(
    obs_list: List[Dict[str, Any]],
    as_of_date: Optional[str] = None,
    is_flow: bool = True,
) -> List[Dict[str, Any]]:
    """
    Build a clean, deduplicated annual series sorted oldest -> newest.
    Strictly filters `filed <= as_of_date` when `as_of_date` is provided (zero look-ahead bias).
    """
    filtered = []
    for o in obs_list:
        if as_of_date and o["filed"] > as_of_date:
            continue
        if is_flow:
            if o["kind"] != "annual":
                continue
        else:
            if o["form"] not in VALID_ANNUAL_FORMS:
                continue
        filtered.append(o)

    # Group by fiscal year-end date (or year bucket to handle 52/53 week calendar shifts)
    # Reject obvious quarter frames (e.g. CY2025Q1) if accidentally tagged with annual form
    by_year: Dict[int, Dict[str, Any]] = {}
    for o in filtered:
        frame = o.get("frame") or ""
        if is_flow and "Q" in frame:
            continue
        end_dt = _parse_date(o["end"])
        if not end_dt:
            continue
        yr_bucket = (end_dt - timedelta(days=20)).year
        cur = by_year.get(yr_bucket)
        # Prefer most recently filed date per end date (captures restatements automatically),
        # then canonical tag priority when from the same filing
        o_key = (o["end"], o["filed"], -o["priority"])
        if cur is None:
            by_year[yr_bucket] = {**o, "fiscal_year": yr_bucket}
        else:
            cur_key = (cur["end"], cur["filed"], -cur["priority"])
            if o_key > cur_key:
                by_year[yr_bucket] = {**o, "fiscal_year": yr_bucket}

    series = sorted(by_year.values(), key=lambda x: x["end"])
    return series


def _select_latest_point_in_time(
    obs_list: List[Dict[str, Any]],
    as_of_date: Optional[str] = None,
    kind_filter: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Return the most recent observation filed on or before `as_of_date`."""
    candidates = []
    for o in obs_list:
        if as_of_date and o["filed"] > as_of_date:
            continue
        if kind_filter and o["kind"] != kind_filter:
            continue
        candidates.append(o)

    if not candidates:
        return None

    # Sort by period end desc, then tag priority asc, then filed desc
    candidates.sort(key=lambda x: (x["end"], -x["priority"], x["filed"]), reverse=True)
    return candidates[0]


def _compute_ttm_flow(
    obs_list: List[Dict[str, Any]],
    annual_series: List[Dict[str, Any]],
    as_of_date: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Compute Trailing Twelve Months (TTM) for a flow metric using:
      TTM = Latest Annual + Latest Post-Annual YTD (or Q1) - Prior-Year Same-Period YTD (or Q1)
    Falls back cleanly to the latest Annual 10-K if no newer 10-Q exists.
    Preserves full filing date, accession number, XBRL tag, and period provenance.
    """
    if not annual_series:
        return None
    latest_ann = annual_series[-1]

    # Look for a 10-Q period whose end is strictly after latest_ann["end"]
    valid_q_or_ytd = [
        o for o in obs_list
        if (not as_of_date or o["filed"] <= as_of_date)
        and o["form"] in VALID_QUARTER_FORMS
        and o["end"] > latest_ann["end"]
        and o["kind"] in ("quarter", "ytd")
    ]
    if not valid_q_or_ytd:
        return {
            **latest_ann,
            "is_ttm": False,
            "reporting_period": f"FY{latest_ann.get('fiscal_year')} ({latest_ann.get('end')})",
        }

    # Prefer latest period end, then longest duration (so YTD 180d/270d beats 90d quarter!),
    # then canonical tag priority, then latest filing date.
    valid_q_or_ytd.sort(
        key=lambda x: (x["end"], x.get("days") or 0, -x["priority"], x["filed"]),
        reverse=True,
    )
    latest_q = valid_q_or_ytd[0]

    latest_q_end = _parse_date(latest_q["end"])
    if not latest_q_end or latest_q["days"] is None:
        return {
            **latest_ann,
            "is_ttm": False,
            "reporting_period": f"FY{latest_ann.get('fiscal_year')} ({latest_ann.get('end')})",
        }

    target_days = latest_q["days"]
    target_prior_end = latest_q_end - timedelta(days=365)

    prior_matches = []
    for o in obs_list:
        if as_of_date and o["filed"] > as_of_date:
            continue
        if o["days"] is None:
            continue
        o_end = _parse_date(o["end"])
        if not o_end:
            continue
        if abs((o_end - target_prior_end).days) <= 20 and abs(o["days"] - target_days) <= 20:
            prior_matches.append(o)

    if prior_matches:
        prior_matches.sort(
            key=lambda x: (1 if x.get("tag") == latest_q.get("tag") else 0, -x["priority"], x["filed"]),
            reverse=True,
        )
        prior_q = prior_matches[0]
        ttm_val = latest_ann["val"] + latest_q["val"] - prior_q["val"]
        return {
            "val": ttm_val,
            "end": latest_q["end"],
            "filed": latest_q["filed"],
            "accn": latest_q.get("accn"),
            "tag": latest_q.get("tag"),
            "fy": latest_q.get("fy"),
            "fp": latest_q.get("fp"),
            "form": f"TTM ({latest_ann['form']} + {latest_q['form']})",
            "reporting_period": f"TTM ended {latest_q['end']}",
            "is_ttm": True,
            "ytd_val": latest_q["val"],
            "ytd_end": latest_q["end"],
            "ytd_start": latest_q.get("start"),
            "ytd_days": latest_q["days"],
            "ytd_accn": latest_q.get("accn"),
            "ytd_filed": latest_q.get("filed"),
            "ytd_fp": latest_q.get("fp"),
            "ytd_fy": latest_q.get("fy"),
            "ann_val": latest_ann["val"],
            "ann_end": latest_ann["end"],
            "ann_accn": latest_ann.get("accn"),
            "ann_filed": latest_ann.get("filed"),
            "prior_ytd_val": prior_q["val"],
            "prior_ytd_end": prior_q["end"],
            "prior_ytd_accn": prior_q.get("accn"),
        }

    return {
        **latest_ann,
        "is_ttm": False,
        "reporting_period": f"FY{latest_ann.get('fiscal_year')} ({latest_ann.get('end')})",
    }


def build_point_in_time_financials(
    facts_payload: Dict[str, Any],
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build normalized 10-year annual table, TTM snapshot, and latest balance sheet
    strictly using SEC filings submitted on or before `as_of_date`.
    """
    if not facts_payload or not facts_payload.get("is_sec_filer"):
        return {"is_sec_filer": False, "annual": [], "ttm": {}, "latest_filed_date": None}

    metrics = facts_payload.get("metrics", {})

    annual_by_metric: Dict[str, Dict[int, Dict[str, Any]]] = {}
    for m in FLOW_TAG_MAP:
        series = _select_annual_series(metrics.get(m, []), as_of_date=as_of_date, is_flow=True)
        annual_by_metric[m] = {row["fiscal_year"]: row for row in series}

    for m in INSTANT_TAG_MAP:
        series = _select_annual_series(metrics.get(m, []), as_of_date=as_of_date, is_flow=False)
        annual_by_metric[m] = {row["fiscal_year"]: row for row in series}

    # Collect all fiscal years present in revenue or net_income or total_assets
    all_years = sorted(
        set(annual_by_metric.get("revenue", {}).keys())
        | set(annual_by_metric.get("net_income", {}).keys())
        | set(annual_by_metric.get("total_assets", {}).keys())
    )[-11:]  # up to 11 years so 10-year CAGR (yr[0] -> yr[10]) is exact

    annual_rows: List[Dict[str, Any]] = []
    for yr in all_years:
        rev_o = annual_by_metric["revenue"].get(yr)
        cogs_o = annual_by_metric["cost_of_revenue"].get(yr)
        gp_o = annual_by_metric["gross_profit"].get(yr)
        sga_o = annual_by_metric["sga_expense"].get(yr)
        rd_o = annual_by_metric["rd_expense"].get(yr)
        opex_o = annual_by_metric["operating_expenses"].get(yr)
        ebit_o = annual_by_metric["operating_income"].get(yr)
        ni_o = annual_by_metric["net_income"].get(yr)
        int_o = annual_by_metric["interest_expense"].get(yr)
        da_o = annual_by_metric["depreciation_amortization"].get(yr)
        ocf_o = annual_by_metric["operating_cash_flow"].get(yr)
        capex_o = annual_by_metric["capex"].get(yr)
        div_o = annual_by_metric["dividends_paid"].get(yr)
        tax_o = annual_by_metric["income_tax_expense"].get(yr)
        ptx_o = annual_by_metric["pretax_income"].get(yr)
        eps_dil_o = annual_by_metric["eps_diluted"].get(yr)
        eps_bas_o = annual_by_metric["eps_basic"].get(yr)
        sh_flow_o = annual_by_metric["diluted_shares_flow"].get(yr)

        ta_o = annual_by_metric["total_assets"].get(yr)
        tl_o = annual_by_metric["total_liabilities"].get(yr)
        eq_o = annual_by_metric["stockholders_equity"].get(yr)
        mi_o = annual_by_metric["minority_interest"].get(yr)
        ar_o = annual_by_metric["accounts_receivable"].get(yr)
        inv_o = annual_by_metric["inventory"].get(yr)
        ap_o = annual_by_metric["accounts_payable"].get(yr)
        ppe_o = annual_by_metric["ppe_net"].get(yr)
        ltd_o = annual_by_metric["long_term_debt"].get(yr)
        std_o = annual_by_metric["short_term_debt"].get(yr)
        ca_o = annual_by_metric["current_assets"].get(yr)
        cl_o = annual_by_metric["current_liabilities"].get(yr)
        cash_o = annual_by_metric["cash_and_equivalents"].get(yr)
        sti_o = annual_by_metric["short_term_investments"].get(yr)
        cash_comb_o = annual_by_metric["cash_and_st_investments_combined"].get(yr)
        sh_inst_o = annual_by_metric["common_shares_outstanding"].get(yr)

        rev = rev_o["val"] if rev_o else None
        cogs = cogs_o["val"] if cogs_o else None
        gp = gp_o["val"] if gp_o else ((rev - cogs) if (rev is not None and cogs is not None) else None)
        if cogs is None and rev is not None and gp is not None:
            cogs = rev - gp
        sga = sga_o["val"] if sga_o else None
        rd = rd_o["val"] if rd_o else None
        opex = opex_o["val"] if opex_o else None
        ebit = ebit_o["val"] if ebit_o else None
        ni = ni_o["val"] if ni_o else None
        int_exp = abs(int_o["val"]) if int_o else None
        da = da_o["val"] if da_o else None
        # Strict Phase 1 rule: EBITDA = GAAP Operating Income + Cash-Flow D&A (require both)
        ebitda = (ebit + da) if (ebit is not None and da is not None) else None
        ocf = ocf_o["val"] if ocf_o else None
        capex = abs(capex_o["val"]) if capex_o else None
        fcf = (ocf - capex) if (ocf is not None and capex is not None) else None
        owner_earnings = (
            (ni + da - capex)
            if (ni is not None and da is not None and capex is not None)
            else None
        )

        ta = ta_o["val"] if ta_o else None
        eq = eq_o["val"] if eq_o else None
        mi = mi_o["val"] if mi_o else 0.0
        tl = tl_o["val"] if tl_o else ((ta - eq - (mi_o["val"] if mi_o else 0.0)) if (ta is not None and eq is not None) else None)
        ar = ar_o["val"] if ar_o else None
        inv = inv_o["val"] if inv_o else None
        ap = ap_o["val"] if ap_o else None
        ppe = ppe_o["val"] if ppe_o else None
        ltd_val = ltd_o["val"] if ltd_o else None
        ltd_tag = ltd_o.get("tag") if ltd_o else None
        ltd_end = ltd_o.get("end") if ltd_o else None
        std_valid = False
        if std_o and ltd_tag not in _COMBINED_DEBT_TAGS:
            if not ltd_end or std_o.get("end") == ltd_end:
                std_valid = True
        if ltd_o is None and std_o is None:
            total_debt = None
        else:
            total_debt = (ltd_val or 0.0) + (std_o["val"] if std_valid else 0.0)
        if not std_valid:
            std_o = None
        cash = cash_o["val"] if cash_o else None
        sti = sti_o["val"] if (sti_o and cash_o and sti_o.get("end") == cash_o.get("end")) else (sti_o["val"] if (sti_o and not cash_o) else None)
        if cash_comb_o and (not cash_o or cash_comb_o.get("end") == cash_o.get("end")):
            cash_total = cash_comb_o["val"]
        elif cash is not None and sti is not None:
            cash_total = cash + sti
        else:
            cash_total = cash
        ca = ca_o["val"] if ca_o else None
        cl = cl_o["val"] if cl_o else None
        shares = (
            sh_flow_o["val"] if sh_flow_o else (sh_inst_o["val"] if sh_inst_o else None)
        )

        eff_tax = None
        if tax_o and ptx_o and ptx_o["val"] and ptx_o["val"] > 0:
            eff_tax = max(0.0, min(0.45, tax_o["val"] / ptx_o["val"]))

        filed_dates = [
            o["filed"] for o in [rev_o, ni_o, ocf_o, ta_o, eq_o] if o and o.get("filed")
        ]
        end_dates = [o["end"] for o in [rev_o, ni_o, ta_o] if o and o.get("end")]
        accn_candidates = [
            o["accn"] for o in [rev_o, ni_o, ocf_o, ta_o, eq_o] if o and o.get("accn")
        ]

        audit_tags: Dict[str, str] = {}
        audit_meta: Dict[str, Dict[str, Any]] = {}
        for k, obj in [
            ("revenue", rev_o), ("cost_of_revenue", cogs_o), ("gross_profit", gp_o),
            ("sga_expense", sga_o), ("rd_expense", rd_o), ("operating_income", ebit_o),
            ("net_income", ni_o), ("interest_expense", int_o), ("depreciation_amortization", da_o),
            ("operating_cash_flow", ocf_o), ("capex", capex_o),
            ("eps_diluted", eps_dil_o), ("eps_basic", eps_bas_o),
            ("accounts_receivable", ar_o), ("inventory", inv_o), ("accounts_payable", ap_o),
            ("ppe_net", ppe_o), ("total_assets", ta_o), ("total_liabilities", tl_o),
            ("stockholders_equity", eq_o), ("minority_interest", mi_o),
            ("long_term_debt", ltd_o), ("short_term_debt", std_o),
            ("cash_and_equivalents", cash_o), ("short_term_investments", sti_o),
            ("cash_and_st_investments_combined", cash_comb_o),
            ("diluted_shares", sh_flow_o or sh_inst_o),
        ]:
            if obj and obj.get("tag"):
                audit_tags[k] = obj["tag"]
                audit_meta[k] = {
                    "tag": obj.get("tag"),
                    "accn": obj.get("accn"),
                    "filed": obj.get("filed"),
                    "end": obj.get("end"),
                    "form": obj.get("form"),
                }

        annual_rows.append({
            "fiscal_year": yr,
            "period_label": f"FY{yr}",
            "period_end": max(end_dates) if end_dates else f"{yr}-12-31",
            "filed_date": max(filed_dates) if filed_dates else None,
            "accession_number": accn_candidates[-1] if accn_candidates else None,
            "revenue": rev,
            "cost_of_revenue": cogs,
            "gross_profit": gp,
            "sga_expense": sga,
            "rd_expense": rd,
            "operating_expenses": opex,
            "operating_income": ebit,
            "ebitda": ebitda,
            "interest_expense": int_exp,
            "pretax_income": ptx_o["val"] if ptx_o else None,
            "income_tax_expense": tax_o["val"] if tax_o else None,
            "net_income": ni,
            "eps_diluted": eps_dil_o["val"] if eps_dil_o else None,
            "eps_basic": eps_bas_o["val"] if eps_bas_o else None,
            "depreciation_amortization": da,
            "operating_cash_flow": ocf,
            "capex": capex,
            "free_cash_flow": fcf,
            "owner_earnings": owner_earnings,
            "dividends_paid": abs(div_o["val"]) if div_o else None,
            "accounts_receivable": ar,
            "inventory": inv,
            "accounts_payable": ap,
            "ppe_net": ppe,
            "total_assets": ta,
            "total_liabilities": tl,
            "stockholders_equity": eq,
            "minority_interest": mi_o["val"] if mi_o else 0.0,
            "long_term_debt": ltd_o["val"] if ltd_o else None,
            "short_term_debt": std_o["val"] if std_o else None,
            "total_debt": total_debt,
            "current_assets": ca,
            "current_liabilities": cl,
            "cash_and_equivalents": cash,
            "short_term_investments": sti,
            "cash_and_marketable_securities": cash_total,
            "diluted_shares": shares,
            "effective_tax_rate": eff_tax,
            "audit_tags": audit_tags,
            "audit_meta": audit_meta,
        })

    # TTM Flow Snapshot + Latest Point-in-Time Balance Sheet
    ttm: Dict[str, Any] = {}
    ttm_audit_tags: Dict[str, str] = {}
    ttm_audit_meta: Dict[str, Dict[str, Any]] = {}
    latest_filed_candidates: List[str] = []
    latest_accn_candidates: List[str] = []
    ttm_period_ends: List[str] = []
    ttm_is_actual_ttm = False

    for m in ["revenue", "cost_of_revenue", "gross_profit", "sga_expense", "rd_expense",
              "operating_expenses", "operating_income", "net_income", "interest_expense",
              "depreciation_amortization", "operating_cash_flow", "capex",
              "income_tax_expense", "pretax_income", "eps_diluted", "eps_basic"]:
        ann_series = list(annual_by_metric.get(m, {}).values())
        ann_series.sort(key=lambda x: x["end"])
        ttm_res = _compute_ttm_flow(metrics.get(m, []), ann_series, as_of_date=as_of_date)
        if ttm_res:
            val = abs(ttm_res["val"]) if m in ("capex", "interest_expense") else ttm_res["val"]
            ttm[m] = val
            if ttm_res.get("is_ttm"):
                ttm_is_actual_ttm = True
            if ttm_res.get("end"):
                ttm_period_ends.append(ttm_res["end"])
            if ttm_res.get("tag"):
                ttm_audit_tags[m] = ttm_res["tag"]
            if ttm_res.get("filed"):
                latest_filed_candidates.append(ttm_res["filed"])
            if ttm_res.get("accn"):
                latest_accn_candidates.append(ttm_res["accn"])
            ttm_audit_meta[m] = {
                "tag": ttm_res.get("tag"),
                "accn": ttm_res.get("accn"),
                "filed": ttm_res.get("filed"),
                "end": ttm_res.get("end"),
                "form": ttm_res.get("form"),
                "reporting_period": ttm_res.get("reporting_period"),
                "is_ttm": bool(ttm_res.get("is_ttm")),
                "ytd_val": ttm_res.get("ytd_val"),
                "ytd_end": ttm_res.get("ytd_end"),
                "ytd_days": ttm_res.get("ytd_days"),
                "ytd_accn": ttm_res.get("ytd_accn"),
                "ytd_filed": ttm_res.get("ytd_filed"),
                "ann_val": ttm_res.get("ann_val"),
                "ann_end": ttm_res.get("ann_end"),
                "ann_accn": ttm_res.get("ann_accn"),
                "prior_ytd_val": ttm_res.get("prior_ytd_val"),
                "prior_ytd_end": ttm_res.get("prior_ytd_end"),
            }
        else:
            ttm[m] = None

    if ttm.get("gross_profit") is None and ttm.get("revenue") is not None and ttm.get("cost_of_revenue") is not None:
        ttm["gross_profit"] = ttm["revenue"] - ttm["cost_of_revenue"]
    if ttm.get("cost_of_revenue") is None and ttm.get("revenue") is not None and ttm.get("gross_profit") is not None:
        ttm["cost_of_revenue"] = ttm["revenue"] - ttm["gross_profit"]

    # Phase 1 Strict Rule: EBITDA = GAAP Operating Income + Cash-Flow Statement D&A (same period)
    if ttm.get("operating_income") is not None and ttm.get("depreciation_amortization") is not None:
        ttm["ebitda"] = ttm["operating_income"] + ttm["depreciation_amortization"]
    else:
        ttm["ebitda"] = None

    if ttm.get("operating_cash_flow") is not None and ttm.get("capex") is not None:
        ttm["free_cash_flow"] = ttm["operating_cash_flow"] - ttm["capex"]
    else:
        ttm["free_cash_flow"] = None

    if ttm.get("net_income") is not None and ttm.get("depreciation_amortization") is not None and ttm.get("capex") is not None:
        ttm["owner_earnings"] = ttm["net_income"] + ttm["depreciation_amortization"] - ttm["capex"]
    else:
        ttm["owner_earnings"] = None

    # Latest instant balance sheet items as of `as_of_date`
    for m in ["total_assets", "total_liabilities", "stockholders_equity", "minority_interest",
              "accounts_receivable", "inventory", "accounts_payable", "ppe_net",
              "long_term_debt", "short_term_debt", "current_assets",
              "current_liabilities", "cash_and_equivalents",
              "short_term_investments", "cash_and_st_investments_combined"]:
        obs = _select_latest_point_in_time(metrics.get(m, []), as_of_date=as_of_date)
        ttm[m] = obs["val"] if obs else (0.0 if m == "minority_interest" else None)
        if obs:
            if obs.get("tag"):
                ttm_audit_tags[m] = obs["tag"]
            if obs.get("filed"):
                latest_filed_candidates.append(obs["filed"])
            if obs.get("accn"):
                latest_accn_candidates.append(obs["accn"])
            ttm_audit_meta[m] = {
                "tag": obs.get("tag"),
                "accn": obs.get("accn"),
                "filed": obs.get("filed"),
                "end": obs.get("end"),
                "form": obs.get("form"),
                "reporting_period": f"As of {obs.get('end')}",
            }

    # Explicit Cash Definition (Cash & Equivalents vs Marketable Securities)
    # Guard against stale short_term_investments (> 35 days from cash_and_equivalents end date)
    c_only = ttm.get("cash_and_equivalents")
    c_meta = ttm_audit_meta.get("cash_and_equivalents") or {}
    sti_val = ttm.get("short_term_investments")
    sti_meta = ttm_audit_meta.get("short_term_investments") or {}
    comb_val = ttm.get("cash_and_st_investments_combined")
    comb_meta = ttm_audit_meta.get("cash_and_st_investments_combined") or {}

    c_dt = _parse_date(c_meta.get("end"))
    sti_dt = _parse_date(sti_meta.get("end"))
    comb_dt = _parse_date(comb_meta.get("end"))
    sti_aligned = bool(
        sti_val is not None
        and (c_dt is None or (sti_dt is not None and abs((c_dt - sti_dt).days) <= 35))
    )
    comb_aligned = bool(
        comb_val is not None
        and (c_dt is None or (comb_dt is not None and abs((c_dt - comb_dt).days) <= 35))
    )
    if sti_val is not None and not sti_aligned:
        ttm["short_term_investments"] = None
        ttm_audit_meta.pop("short_term_investments", None)
        ttm_audit_tags.pop("short_term_investments", None)

    if comb_aligned:
        ttm["cash_and_marketable_securities"] = comb_val
        ttm["cash_definition"] = (
            "Includes cash, cash equivalents, and short-term marketable securities "
            f"(reported combined line item {comb_meta.get('tag')})"
        )
        ttm["cash_type_tag"] = "REPORTED"
        ttm["cash_includes_marketable_securities"] = True
    elif c_only is not None and sti_aligned:
        ttm["cash_and_marketable_securities"] = c_only + sti_val
        ttm["cash_definition"] = (
            "Includes cash & cash equivalents + current marketable securities "
            f"({c_meta.get('tag')} + {sti_meta.get('tag')} as of {c_meta.get('end')})"
        )
        ttm["cash_type_tag"] = "CALCULATED"
        ttm["cash_includes_marketable_securities"] = True
    else:
        ttm["cash_and_marketable_securities"] = c_only
        ttm["cash_definition"] = (
            "Cash & cash equivalents only (marketable securities not separately aggregated on latest balance sheet)"
        )
        ttm["cash_type_tag"] = "REPORTED"
        ttm["cash_includes_marketable_securities"] = False

    if ttm.get("total_liabilities") is None and ttm.get("total_assets") is not None and ttm.get("stockholders_equity") is not None:
        ttm["total_liabilities"] = ttm["total_assets"] - ttm["stockholders_equity"]

    # Guard against debt double-counting (combined debt tags) & stale short-term debt (> 35d from BS anchor)
    bs_anchor_end = (
        (ttm_audit_meta.get("total_assets") or {}).get("end")
        or c_meta.get("end")
        or (ttm_audit_meta.get("long_term_debt") or {}).get("end")
    )
    bs_anchor_dt = _parse_date(bs_anchor_end)
    ltd_meta = ttm_audit_meta.get("long_term_debt") or {}
    std_meta = ttm_audit_meta.get("short_term_debt") or {}
    ltd_tag = ltd_meta.get("tag")
    ltd_dt = _parse_date(ltd_meta.get("end"))
    std_dt = _parse_date(std_meta.get("end"))

    if ttm.get("long_term_debt") is not None and bs_anchor_dt and ltd_dt and abs((bs_anchor_dt - ltd_dt).days) > 400:
        ttm["long_term_debt"] = None
        ttm_audit_meta.pop("long_term_debt", None)
        ttm_audit_tags.pop("long_term_debt", None)

    std_valid = False
    if ttm.get("short_term_debt") is not None and ltd_tag not in _COMBINED_DEBT_TAGS:
        ref_dt = ltd_dt or bs_anchor_dt
        if ref_dt is None or (std_dt is not None and abs((ref_dt - std_dt).days) <= 35):
            std_valid = True
    if not std_valid and ttm.get("short_term_debt") is not None:
        ttm["short_term_debt"] = None
        ttm_audit_meta.pop("short_term_debt", None)
        ttm_audit_tags.pop("short_term_debt", None)

    ltd_val = ttm.get("long_term_debt") or 0.0
    std_val = ttm.get("short_term_debt") or 0.0
    ttm["total_debt"] = (ltd_val + std_val) if (ttm.get("long_term_debt") is not None or ttm.get("short_term_debt") is not None) else None

    # Latest unrounded Diluted Shares selection:
    # Prefer SEC WeightedAverageNumberOfDilutedSharesOutstanding (latest quarter/YTD) over rounded cover-page DEI shares (e.g. NVDA 24,000M).
    sh_inst = _select_latest_point_in_time(metrics.get("common_shares_outstanding", []), as_of_date=as_of_date)
    sh_flow_q = _select_latest_point_in_time(metrics.get("diluted_shares_flow", []), as_of_date=as_of_date, kind_filter="quarter")
    sh_flow = sh_flow_q or _select_latest_point_in_time(metrics.get("diluted_shares_flow", []), as_of_date=as_of_date)

    def _is_coarsely_rounded_shares(val: Optional[float]) -> bool:
        return bool(val and val >= 1e9 and (round(val) % 100_000_000 == 0))

    chosen_shares = None
    shares_filed_date = None
    shares_end_date = None
    shares_tag = None
    shares_accn = None
    shares_basis = None
    shares_form = None

    if sh_flow and (not sh_inst or _is_coarsely_rounded_shares(sh_inst.get("val")) or sh_flow["filed"] >= sh_inst["filed"]):
        chosen_shares = sh_flow["val"]
        shares_filed_date = sh_flow["filed"]
        shares_end_date = sh_flow["end"]
        shares_tag = sh_flow.get("tag")
        shares_accn = sh_flow.get("accn")
        shares_form = sh_flow.get("form")
        shares_basis = (
            f"Weighted Average Diluted Shares ({shares_form} quarter ended {shares_end_date})"
            if not sh_inst or not _is_coarsely_rounded_shares(sh_inst.get("val"))
            else f"Weighted Average Diluted Shares ({shares_form} ended {shares_end_date}; avoided coarsely rounded cover-page count {sh_inst['val']/1e6:,.0f}M)"
        )
    elif sh_inst:
        chosen_shares = sh_inst["val"]
        shares_filed_date = sh_inst["filed"]
        shares_end_date = sh_inst["end"]
        shares_tag = sh_inst.get("tag")
        shares_accn = sh_inst.get("accn")
        shares_form = sh_inst.get("form")
        shares_basis = f"Common Shares Outstanding ({shares_form} as of {shares_end_date})"
    elif sh_flow:
        chosen_shares = sh_flow["val"]
        shares_filed_date = sh_flow["filed"]
        shares_end_date = sh_flow["end"]
        shares_tag = sh_flow.get("tag")
        shares_accn = sh_flow.get("accn")
        shares_form = sh_flow.get("form")
        shares_basis = f"Weighted Average Diluted Shares ({shares_form} ended {shares_end_date})"

    ttm["diluted_shares"] = chosen_shares
    ttm["shares_filed_date"] = shares_filed_date
    ttm["shares_end_date"] = shares_end_date
    ttm["shares_tag"] = shares_tag
    ttm["shares_accn"] = shares_accn
    ttm["shares_basis"] = shares_basis
    ttm["shares_form"] = shares_form
    if shares_tag:
        ttm_audit_tags["diluted_shares"] = shares_tag
        ttm_audit_meta["diluted_shares"] = {
            "tag": shares_tag,
            "accn": shares_accn,
            "filed": shares_filed_date,
            "end": shares_end_date,
            "form": shares_form,
            "reporting_period": shares_basis,
        }
    if shares_filed_date:
        latest_filed_candidates.append(shares_filed_date)
    if shares_accn:
        latest_accn_candidates.append(shares_accn)

    # Extract current-fiscal-year YTD snapshot from latest post-annual 10-Q
    ytd_info: Dict[str, Any] = {"quarters_reported": 0, "remaining_quarters": 0}
    rev_ttm_meta = ttm_audit_meta.get("revenue") or {}
    if rev_ttm_meta.get("is_ttm") and rev_ttm_meta.get("ytd_val") is not None:
        d = rev_ttm_meta.get("ytd_days") or 0
        q_rep = 1 if d <= 120 else (2 if d <= 215 else 3)
        ni_ttm_meta = ttm_audit_meta.get("net_income") or {}
        ebit_ttm_meta = ttm_audit_meta.get("operating_income") or {}
        eps_ttm_meta = ttm_audit_meta.get("eps_diluted") or {}
        ytd_info = {
            "quarters_reported": q_rep,
            "remaining_quarters": max(0, 4 - q_rep),
            "revenue": rev_ttm_meta.get("ytd_val"),
            "operating_income": ebit_ttm_meta.get("ytd_val"),
            "net_income": ni_ttm_meta.get("ytd_val"),
            "eps_diluted": eps_ttm_meta.get("ytd_val"),
            "period_start": rev_ttm_meta.get("ytd_start"),
            "period_end": rev_ttm_meta.get("ytd_end"),
            "days": d,
            "filed_date": rev_ttm_meta.get("ytd_filed"),
            "accession_number": rev_ttm_meta.get("ytd_accn"),
            "form": "10-Q",
            "fp": (metrics.get("revenue") or [{}])[0].get("fp") if False else None,
            "tag": rev_ttm_meta.get("tag"),
        }

    # Exact TTM period label & latest filing provenance
    rev_period_label = rev_ttm_meta.get("reporting_period") or (
        f"TTM ended {max(ttm_period_ends)}" if (ttm_is_actual_ttm and ttm_period_ends)
        else (annual_rows[-1]["period_label"] if annual_rows else "Latest Filing")
    )
    ttm["period_label"] = rev_period_label
    ttm["period_end"] = rev_ttm_meta.get("end") or (max(ttm_period_ends) if ttm_period_ends else None)
    ttm["is_ttm"] = ttm_is_actual_ttm
    ttm["latest_filed_date"] = rev_ttm_meta.get("filed") or (max(latest_filed_candidates) if latest_filed_candidates else None)
    ttm["latest_accn"] = rev_ttm_meta.get("accn") or (latest_accn_candidates[-1] if latest_accn_candidates else None)
    ttm["audit_tags"] = ttm_audit_tags
    ttm["audit_meta"] = ttm_audit_meta

    # Detect SEC amended filings (10-K/A, 10-Q/A) and annual value revisions across filings
    amend_forms = 0
    restated_periods: List[Dict[str, Any]] = []
    seen_restated: set = set()
    for m_name in ("revenue", "operating_income", "net_income"):
        by_end_tag: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        for o in metrics.get(m_name, []):
            if as_of_date and o["filed"] > as_of_date:
                continue
            if "/A" in str(o.get("form") or ""):
                amend_forms += 1
            if o.get("kind") == "annual" and o.get("tag"):
                by_end_tag.setdefault((o["end"], o["tag"]), []).append(o)
        for (end_d, tag_s), grp in by_end_tag.items():
            distinct_vals = {round(g["val"], 2) for g in grp}
            if len(distinct_vals) > 1 and (m_name, end_d) not in seen_restated:
                grp_sorted = sorted(grp, key=lambda x: x["filed"])
                seen_restated.add((m_name, end_d))
                restated_periods.append({
                    "metric": m_name,
                    "period_end": end_d,
                    "tag": tag_s,
                    "initial_filed": grp_sorted[0]["filed"],
                    "initial_val": grp_sorted[0]["val"],
                    "latest_filed": grp_sorted[-1]["filed"],
                    "latest_val": grp_sorted[-1]["val"],
                    "latest_form": grp_sorted[-1]["form"],
                })
    restatement_info = {
        "has_amendments": bool(amend_forms > 0 or restated_periods),
        "amendment_count": amend_forms,
        "restated_annual_periods": sorted(restated_periods, key=lambda x: x["period_end"], reverse=True)[:5],
        "selection_rule": "Latest filed date selected automatically per period end date",
    }

    return {
        "is_sec_filer": True,
        "filing_source": "SEC 10-K / 10-Q",
        "currency": "USD",
        "ticker": facts_payload.get("ticker"),
        "cik": facts_payload.get("cik"),
        "entity_name": facts_payload.get("entity_name"),
        "as_of_date": as_of_date,
        "latest_filed_date": max(latest_filed_candidates) if latest_filed_candidates else None,
        "latest_accn": rev_ttm_meta.get("accn") or (latest_accn_candidates[-1] if latest_accn_candidates else None),
        "annual": annual_rows,
        "ttm": ttm,
        "ytd": ytd_info,
        "restatement_info": restatement_info,
    }


def _parse_money_phrase(num_str: str, unit_str: Optional[str]) -> Optional[float]:
    try:
        val = float(num_str.replace(",", "").strip())
    except Exception:
        return None
    u = (unit_str or "").lower()
    if "billion" in u:
        return val * 1e9
    if "million" in u:
        return val * 1e6
    return val


def get_latest_8k_guidance(cik: Optional[str], ticker: str, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Fetch latest Item 2.02 earnings 8-K from SEC EDGAR Submissions API and parse
    explicit management revenue guidance if disclosed. Never invents guidance.
    """
    if not cik:
        return {"available": False, "source": "SEC EDGAR 8-K (Item 2.02)", "note": "No CIK"}

    cik_pad = str(cik).zfill(10)
    cache_path = os.path.join(_SEC_DISK_CACHE_DIR, f"CIK{cik_pad}_8k_guidance.json")
    if not force_refresh and os.path.exists(cache_path):
        if time.time() - os.path.getmtime(cache_path) < 3600 * 12:
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

    default_na: Dict[str, Any] = {
        "available": False,
        "source": "SEC EDGAR 8-K (Item 2.02)",
        "type_tag": "REPORTED",
        "note": "No explicit revenue guidance found in recent Item 2.02 8-K",
    }

    try:
        _sec_limiter.wait()
        sub_url = SEC_SUBMISSIONS_URL_TMPL.format(cik=cik_pad)
        r_sub = requests.get(sub_url, headers=_sec_headers(), timeout=15)
        if r_sub.status_code != 200:
            return default_na
        recent = r_sub.json().get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        filed_dates = recent.get("filingDate", [])
        accns = recent.get("accessionNumber", [])
        items_list = recent.get("items", [])

        target = None
        for i in range(len(forms)):
            if str(forms[i]).upper().strip() == "8-K" and "2.02" in str(items_list[i] if i < len(items_list) else ""):
                target = {
                    "filing_date": filed_dates[i],
                    "accession_number": accns[i],
                }
                break

        if not target:
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(default_na, f)
            return default_na

        accn = target["accession_number"]
        accn_nodash = accn.replace("-", "")
        cik_int = str(int(cik_pad))

        _sec_limiter.wait()
        idx_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_nodash}/index.json"
        r_idx = requests.get(idx_url, headers=_sec_headers(), timeout=15)
        if r_idx.status_code != 200:
            return {**default_na, **target}

        doc_names = [
            it.get("name", "")
            for it in r_idx.json().get("directory", {}).get("item", [])
            if str(it.get("name", "")).lower().endswith((".htm", ".html"))
            and "index" not in str(it.get("name", "")).lower()
            and not re.match(r"^R\d+\.htm$", str(it.get("name", "")), re.I)
        ]
        # Prefer earnings press release exhibits (pr, 99, release, cfo commentary)
        doc_names.sort(
            key=lambda n: (
                0 if ("pr" in n.lower() or "99" in n.lower() or "release" in n.lower() or "earnings" in n.lower())
                else (1 if "cfo" in n.lower() else 2),
                len(n),
            )
        )

        for doc in doc_names[:3]:
            _sec_limiter.wait()
            doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_nodash}/{doc}"
            r_doc = requests.get(doc_url, headers=_sec_headers(), timeout=15)
            if r_doc.status_code != 200:
                continue
            txt = re.sub(r"<[^>]+>", " ", r_doc.text)
            txt = re.sub(r"&#\d+;|&nbsp;|&amp;|&quot;|&apos;", " ", txt)
            txt = re.sub(r"\s+", " ", txt)

            # Match range: "Revenue is expected to be between $X billion and $Y billion" or "$X - $Y billion"
            m_range = re.search(
                r"(?:revenue|net sales|total revenue)\s+(?:for[^.]{0,80})?(?:is|are)\s+expected\s+to\s+be\s+(?:between\s+)?\$\s*([\d,\.]+)\s*(billion|million)?\s*(?:and|to|-)\s*\$?\s*([\d,\.]+)\s*(billion|million)",
                txt,
                re.I,
            )
            m_single = re.search(
                r"(?:revenue|net sales|total revenue)\s+(?:for[^.]{0,80})?(?:is|are)\s+expected\s+to\s+be\s+(?:approximately\s+|about\s+)?\$\s*([\d,\.]+)\s*(billion|million)",
                txt,
                re.I,
            )

            low_v = high_v = mid_v = None
            excerpt = None
            if m_range:
                u2 = m_range.group(4)
                u1 = m_range.group(2) or u2
                low_v = _parse_money_phrase(m_range.group(1), u1)
                high_v = _parse_money_phrase(m_range.group(3), u2)
                if low_v and high_v:
                    mid_v = (low_v + high_v) / 2.0
                    excerpt = txt[max(0, m_range.start() - 60) : min(len(txt), m_range.end() + 80)].strip()
            elif m_single:
                mid_v = _parse_money_phrase(m_single.group(1), m_single.group(2))
                low_v = mid_v
                high_v = mid_v
                if mid_v:
                    excerpt = txt[max(0, m_single.start() - 60) : min(len(txt), m_single.end() + 80)].strip()

            if mid_v and mid_v > 0:
                per_m = re.search(
                    r"(first|second|third|fourth|q[1-4]|full)\s+(?:quarter|fiscal\s+year)(?:\s+of\s+fiscal\s+\d{4}|\s+fy\d{2,4})?",
                    excerpt or "",
                    re.I,
                )
                out = {
                    "available": True,
                    "ticker": ticker.upper(),
                    "cik": cik_pad,
                    "guided_revenue": round(mid_v, 0),
                    "guidance_low": round(low_v, 0) if low_v else None,
                    "guidance_high": round(high_v, 0) if high_v else None,
                    "guidance_period": per_m.group(0) if per_m else "Next Quarter",
                    "raw_excerpt": excerpt,
                    "filing_date": target["filing_date"],
                    "accession_number": accn,
                    "document": doc,
                    "document_url": doc_url,
                    "source": "SEC EDGAR 8-K (Item 2.02)",
                    "type_tag": "REPORTED",
                }
                with open(cache_path, "w", encoding="utf-8") as f:
                    json.dump(out, f)
                return out

        out_none = {**default_na, **target}
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(out_none, f)
        return out_none
    except Exception as exc:
        return {**default_na, "note": f"8-K guidance lookup unavailable ({exc})"}
