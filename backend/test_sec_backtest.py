"""
Integration & Verification Suite for Finding Alpha SEC EDGAR & Backtesting Agent
Run with: python.exe test_sec_backtest.py
"""
import os
import sys
import time
import unittest
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import init_db
from services.sec_edgar import resolve_cik, get_sec_company_facts, build_point_in_time_financials
from services.valuation import get_sec_stock_analysis, get_macro_buffett_indicator
from services.backtest_agent import run_backtest_simulation

API_BASE = os.getenv("TEST_API_BASE", "http://127.0.0.1:8000")


class TestFindingAlphaSecAndBacktest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def test_01_cik_mapping_and_non_us_fallback(self):
        aapl = resolve_cik("AAPL")
        self.assertIsNotNone(aapl)
        self.assertEqual(aapl["cik"], "0000320193")

        brk = resolve_cik("BRK-B")
        self.assertIsNotNone(brk)
        self.assertEqual(brk["cik"], "0001067983")

        non_us = get_sec_stock_analysis("TCS.NS")
        self.assertFalse(non_us["is_sec_filer"])
        self.assertEqual(non_us["sec_status"], "Non-SEC Filer")

    def test_02_point_in_time_and_split_integrity(self):
        facts = get_sec_company_facts("AAPL")
        self.assertTrue(facts["is_sec_filer"])

        # Before 2020-08-31 4:1 split -> ~4.33B shares
        pit_pre = build_point_in_time_financials(facts, as_of_date="2020-06-01")
        self.assertLess(pit_pre["latest_filed_date"], "2020-06-02")
        self.assertLess(pit_pre["ttm"]["diluted_shares"], 6_000_000_000)

        # After 2020-10-30 10-K -> ~17.0B post-split shares
        pit_post = build_point_in_time_financials(facts, as_of_date="2020-11-15")
        self.assertLess(pit_post["latest_filed_date"], "2020-11-16")
        self.assertGreater(pit_post["ttm"]["diluted_shares"], 15_000_000_000)

    def test_03_valuation_and_macro_buffett_indicator(self):
        bi_official = get_macro_buffett_indicator()
        self.assertGreater(bi_official["ratio_pct"], 50)
        self.assertGreater(bi_official["wilshire_5000_billions"], 10000)
        self.assertGreater(bi_official["us_gdp_billions"], 10000)
        self.assertEqual(bi_official["type_tag"], "CALCULATED")

        bi_override = get_macro_buffett_indicator(gdp_trillion_input=29.0)
        self.assertIsNotNone(bi_override["ratio_pct"])
        self.assertGreater(bi_override["wilshire_5000_billions"], 10000)
        self.assertEqual(bi_override["us_gdp_billions"], 29000.0)
        self.assertEqual(bi_override["type_tag"], "ASSUMPTION")

        aapl = get_sec_stock_analysis("AAPL")
        self.assertTrue(aapl["is_sec_filer"])
        self.assertGreater(aapl["buffett_valuation"]["owner_earnings_ttm"], 0)
        self.assertIsNotNone(aapl["buffett_valuation"]["intrinsic_value_per_share"])
        self.assertEqual(len(aapl["quality_screen"]["criteria"]), 5)

    def test_04_backtest_engine_split_alignment_and_non_sec(self):
        res = run_backtest_simulation(
            tickers=["NVDA", "META", "CROX", "TCS.NS"],
            years=6,
            frequency="annual",
        )
        self.assertIn("summary", res)
        self.assertGreater(res["summary"]["total_observations"], 0)
        self.assertEqual(len(res["buckets"]), 3)
        self.assertTrue(any(s["ticker"] == "TCS.NS" for s in res["skipped_tickers"]))

        # Verify zero look-ahead bias on every observation
        for obs in res["observations"]:
            self.assertLessEqual(obs["filed_date"], obs["trade_date"])

    def test_05_live_rest_api_endpoints(self):
        r_health = requests.get(f"{API_BASE}/health", timeout=10)
        self.assertEqual(r_health.status_code, 200)

        r_macro = requests.get(f"{API_BASE}/api/sec/macro/buffett-indicator", timeout=15)
        self.assertEqual(r_macro.status_code, 200)
        self.assertIsNotNone(r_macro.json().get("ratio_pct"))
        self.assertEqual(r_macro.json().get("type_tag"), "CALCULATED")

        r_macro_user = requests.get(f"{API_BASE}/api/sec/macro/buffett-indicator?gdp_trillion=29.0", timeout=15)
        self.assertEqual(r_macro_user.status_code, 200)
        self.assertIsNotNone(r_macro_user.json().get("ratio_pct"))
        self.assertEqual(r_macro_user.json().get("type_tag"), "ASSUMPTION")

        r_sec = requests.get(f"{API_BASE}/api/sec/AAPL/analysis", timeout=15)
        self.assertEqual(r_sec.status_code, 200)
        self.assertTrue(r_sec.json()["is_sec_filer"])

        r_non_us = requests.get(f"{API_BASE}/api/sec/INFY.NS/analysis", timeout=15)
        self.assertEqual(r_non_us.status_code, 200)
        self.assertEqual(r_non_us.json()["sec_status"], "Non-SEC Filer")

        r_bt = requests.post(
            f"{API_BASE}/api/backtest/run",
            json={"tickers": ["AAPL", "CROX"], "years": 5, "frequency": "annual"},
            timeout=15,
        )
        self.assertEqual(r_bt.status_code, 200)
        job_id = r_bt.json()["job_id"]

        # Poll background job until completed (up to 30s)
        final_status = None
        for _ in range(30):
            r_job = requests.get(f"{API_BASE}/api/backtest/jobs/{job_id}", timeout=10)
            self.assertEqual(r_job.status_code, 200)
            final_status = r_job.json()["status"]
            if final_status in ("completed", "failed"):
                break
            time.sleep(1)

        self.assertEqual(final_status, "completed")
        self.assertGreater(r_job.json()["result"]["summary"]["total_observations"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
