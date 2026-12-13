"""
Strict Financial Provenance Helper (Finding Alpha - Phase 1)
============================================================
Every financial figure displayed on the Buffett & Valuation screens carries:
  - source
  - reporting_period (FY, TTM, or quarter)
  - filing_date
  - accession_number
  - currency & units
  - type_tag: REPORTED | CALCULATED | ESTIMATE | ASSUMPTION
  - adjustments: explicit note on any adjustments applied to reported figures
"""
from __future__ import annotations

from typing import Any, Dict, Optional

VALID_TYPE_TAGS = {"REPORTED", "CALCULATED", "ESTIMATE", "ASSUMPTION"}


def make_provenance(
    value: Any,
    display: str,
    source: str,
    reporting_period: str,
    filing_date: Optional[str],
    accession_number: Optional[str],
    currency: Optional[str],
    units: str,
    type_tag: str,
    xbrl_tag: Optional[str] = None,
    cik: Optional[str] = None,
    adjustments: Optional[str] = None,
    analyst_count: Optional[int] = None,
    as_of: Optional[str] = None,
) -> Dict[str, Any]:
    tag_norm = (type_tag or "CALCULATED").upper().strip()
    if tag_norm not in VALID_TYPE_TAGS:
        tag_norm = "CALCULATED"

    return {
        "value": value,
        "display": display,
        "source": source,
        "reporting_period": reporting_period or "Not Available",
        "filing_date": filing_date or "N/A",
        "accession_number": accession_number or "N/A",
        "cik": f"CIK {cik}" if cik and not str(cik).upper().startswith("CIK") else cik,
        "xbrl_tag": xbrl_tag or "N/A",
        "currency": currency or "USD",
        "units": units,
        "type_tag": tag_norm,
        "adjustments": adjustments or "None",
        "analyst_count": analyst_count,
        "as_of": as_of,
    }
