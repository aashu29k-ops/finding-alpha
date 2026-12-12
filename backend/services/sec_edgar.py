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
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests

from database import SessionLocal, SecCikMapping, SecFactsCache

SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "FindingAlpha Research@findingalpha.local")
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS_URL_TMPL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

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
        ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
        ("us-gaap", "Revenues"),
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
    "common_shares_outstanding": [
        ("dei", "EntityCommonStockSharesOutstanding"),
        ("us-gaap", "CommonStockSharesOutstanding"),
    ],
}

SEC_SCHEMA_VERSION = 2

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
        unit = "shares" if metric_name == "diluted_shares_flow" else "USD"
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
        return {**latest_ann, "is_ttm": False}

    # Prefer YTD (covers 6m or 9m), or Q1 (~90d) if end is ~3 months after annual end
    valid_q_or_ytd.sort(key=lambda x: (x["end"], -x["priority"], x["filed"]), reverse=True)
    latest_q = valid_q_or_ytd[0]

    # Find matching prior-year period ending ~365 days before latest_q["end"] with similar duration
    latest_q_end = _parse_date(latest_q["end"])
    if not latest_q_end or latest_q["days"] is None:
        return {**latest_ann, "is_ttm": False}

    # If the latest 10-Q is Q1 (~90 days), we also check if there's a 9M/6M YTD if Q2/Q3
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
        prior_matches.sort(key=lambda x: (-x["priority"], x["filed"]), reverse=True)
        prior_q = prior_matches[0]
        ttm_val = latest_ann["val"] + latest_q["val"] - prior_q["val"]
        return {
            "val": ttm_val,
            "end": latest_q["end"],
            "filed": latest_q["filed"],
            "form": f"TTM ({latest_q['form']})",
            "is_ttm": True,
        }

    return {**latest_ann, "is_ttm": False}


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
        ebitda = (ebit + (da or 0.0)) if ebit is not None else None
        ocf = ocf_o["val"] if ocf_o else None
        capex = abs(capex_o["val"]) if capex_o else None
        fcf = (ocf - capex) if (ocf is not None and capex is not None) else None
        owner_earnings = (
            (ni + (da or 0.0) - capex)
            if (ni is not None and capex is not None)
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
        total_debt = (ltd_o["val"] if ltd_o else 0.0) + (std_o["val"] if std_o else 0.0)
        if ltd_o is None and std_o is None:
            total_debt = None
        cash = cash_o["val"] if cash_o else None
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

        audit_tags = {}
        for k, obj in [
            ("revenue", rev_o), ("cost_of_revenue", cogs_o), ("gross_profit", gp_o),
            ("sga_expense", sga_o), ("rd_expense", rd_o), ("operating_income", ebit_o),
            ("net_income", ni_o), ("interest_expense", int_o), ("depreciation_amortization", da_o),
            ("operating_cash_flow", ocf_o), ("capex", capex_o),
            ("accounts_receivable", ar_o), ("inventory", inv_o), ("accounts_payable", ap_o),
            ("ppe_net", ppe_o), ("total_assets", ta_o), ("total_liabilities", tl_o),
            ("stockholders_equity", eq_o), ("minority_interest", mi_o),
            ("long_term_debt", ltd_o), ("short_term_debt", std_o), ("cash_and_equivalents", cash_o),
            ("diluted_shares", sh_flow_o or sh_inst_o),
        ]:
            if obj and obj.get("tag"):
                audit_tags[k] = obj["tag"]

        annual_rows.append({
            "fiscal_year": yr,
            "period_end": max(end_dates) if end_dates else f"{yr}-12-31",
            "filed_date": max(filed_dates) if filed_dates else None,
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
            "diluted_shares": shares,
            "effective_tax_rate": eff_tax,
            "audit_tags": audit_tags,
        })

    # TTM Flow Snapshot + Latest Point-in-Time Balance Sheet
    ttm: Dict[str, Any] = {}
    ttm_audit_tags: Dict[str, str] = {}
    latest_filed_candidates: List[str] = []

    for m in ["revenue", "cost_of_revenue", "gross_profit", "sga_expense", "rd_expense",
              "operating_expenses", "operating_income", "net_income", "interest_expense",
              "depreciation_amortization", "operating_cash_flow", "capex",
              "income_tax_expense", "pretax_income"]:
        ann_series = list(annual_by_metric.get(m, {}).values())
        ann_series.sort(key=lambda x: x["end"])
        ttm_res = _compute_ttm_flow(metrics.get(m, []), ann_series, as_of_date=as_of_date)
        if ttm_res:
            val = abs(ttm_res["val"]) if m in ("capex", "interest_expense") else ttm_res["val"]
            ttm[m] = val
            if ttm_res.get("tag"):
                ttm_audit_tags[m] = ttm_res["tag"]
            if ttm_res.get("filed"):
                latest_filed_candidates.append(ttm_res["filed"])
        else:
            ttm[m] = None

    if ttm.get("gross_profit") is None and ttm.get("revenue") is not None and ttm.get("cost_of_revenue") is not None:
        ttm["gross_profit"] = ttm["revenue"] - ttm["cost_of_revenue"]
    if ttm.get("cost_of_revenue") is None and ttm.get("revenue") is not None and ttm.get("gross_profit") is not None:
        ttm["cost_of_revenue"] = ttm["revenue"] - ttm["gross_profit"]
    if ttm.get("operating_income") is not None:
        ttm["ebitda"] = ttm["operating_income"] + (ttm.get("depreciation_amortization") or 0.0)
    else:
        ttm["ebitda"] = None

    if ttm.get("operating_cash_flow") is not None and ttm.get("capex") is not None:
        ttm["free_cash_flow"] = ttm["operating_cash_flow"] - ttm["capex"]
    else:
        ttm["free_cash_flow"] = None

    if ttm.get("net_income") is not None and ttm.get("capex") is not None:
        ttm["owner_earnings"] = (
            ttm["net_income"] + (ttm.get("depreciation_amortization") or 0.0) - ttm["capex"]
        )
    else:
        ttm["owner_earnings"] = None

    # Latest instant balance sheet items as of `as_of_date`
    for m in ["total_assets", "total_liabilities", "stockholders_equity", "minority_interest",
              "accounts_receivable", "inventory", "accounts_payable", "ppe_net",
              "long_term_debt", "short_term_debt", "current_assets",
              "current_liabilities", "cash_and_equivalents"]:
        obs = _select_latest_point_in_time(metrics.get(m, []), as_of_date=as_of_date)
        ttm[m] = obs["val"] if obs else (0.0 if m == "minority_interest" else None)
        if obs and obs.get("tag"):
            ttm_audit_tags[m] = obs["tag"]
        if obs and obs.get("filed"):
            latest_filed_candidates.append(obs["filed"])

    if ttm.get("total_liabilities") is None and ttm.get("total_assets") is not None and ttm.get("stockholders_equity") is not None:
        ttm["total_liabilities"] = ttm["total_assets"] - ttm["stockholders_equity"]

    ltd_val = ttm.get("long_term_debt") or 0.0
    std_val = ttm.get("short_term_debt") or 0.0
    ttm["total_debt"] = (ltd_val + std_val) if (ttm.get("long_term_debt") is not None or ttm.get("short_term_debt") is not None) else None

    # Latest share count + exact share filing date (critical for split adjustment alignment!)
    sh_inst = _select_latest_point_in_time(metrics.get("common_shares_outstanding", []), as_of_date=as_of_date)
    sh_flow = _select_latest_point_in_time(metrics.get("diluted_shares_flow", []), as_of_date=as_of_date)

    chosen_shares = None
    shares_filed_date = None
    shares_end_date = None

    if sh_inst and sh_flow:
        # Prefer whichever is newer by period end (cover-page DEI shares are typically freshest)
        if sh_inst["end"] >= sh_flow["end"]:
            chosen_shares = sh_inst["val"]
            shares_filed_date = sh_inst["filed"]
            shares_end_date = sh_inst["end"]
        else:
            chosen_shares = sh_flow["val"]
            shares_filed_date = sh_flow["filed"]
            shares_end_date = sh_flow["end"]
    elif sh_inst:
        chosen_shares = sh_inst["val"]
        shares_filed_date = sh_inst["filed"]
        shares_end_date = sh_inst["end"]
    elif sh_flow:
        chosen_shares = sh_flow["val"]
        shares_filed_date = sh_flow["filed"]
        shares_end_date = sh_flow["end"]

    ttm["diluted_shares"] = chosen_shares
    ttm["shares_filed_date"] = shares_filed_date
    ttm["shares_end_date"] = shares_end_date
    ttm["audit_tags"] = ttm_audit_tags
    if shares_filed_date:
        latest_filed_candidates.append(shares_filed_date)

    return {
        "is_sec_filer": True,
        "filing_source": "SEC 10-K / 10-Q",
        "currency": "USD",
        "ticker": facts_payload.get("ticker"),
        "cik": facts_payload.get("cik"),
        "entity_name": facts_payload.get("entity_name"),
        "as_of_date": as_of_date,
        "latest_filed_date": max(latest_filed_candidates) if latest_filed_candidates else None,
        "annual": annual_rows,
        "ttm": ttm,
    }
