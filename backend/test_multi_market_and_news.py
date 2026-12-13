"""
End-to-End Integration Suite for Multi-Market Universe, 3-Statement DCF Audit Gate,
Buffet Screener (US & India), and In-a-Nutshell Market Brief.
Run with: pyenv\python.exe test_multi_market_and_news.py
"""

import os
import sys
import time
import unittest
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import init_db
from services.ticker_master import ensure_ticker_master_synced, get_universe_stats, search_tickers
from services.three_statement_dcf import build_three_statement_dcf_model
from services.news_summary import get_market_news_brief

API_BASE = os.getenv("TEST_API_BASE", "http://127.0.0.1:8000")


class TestMultiMarketDcfAndNews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        ensure_ticker_master_synced(force=False)

    def test_01_us_and_india_universe_master(self):
        stats = get_universe_stats()
        self.assertGreater(stats["us"]["total"], 5000)
        self.assertGreater(stats["us"]["nasdaq"], 2000)
        self.assertGreater(stats["us"]["sp500"], 450)
        self.assertGreater(stats["us"]["dow"], 25)
        self.assertGreater(stats["us"]["russell2000"], 1500)
        self.assertGreater(stats["india"]["total"], 2000)

        # Dual-market global search check
        us_hits = search_tickers("AAPL", market="ALL", limit=5)
        self.assertTrue(any(h["symbol"] == "AAPL" and h["currency"] == "USD" for h in us_hits))

        in_hits = search_tickers("TCS", market="IN", limit=10)
        self.assertTrue(any(h["symbol"] == "TCS.NS" and h["currency"] == "INR" for h in in_hits))

    def test_02_us_and_india_3statement_dcf_and_audit_gate(self):
        googl = build_three_statement_dcf_model("GOOGL")
        self.assertTrue(googl["available"])
        self.assertEqual(googl["currency"], "USD")
        self.assertIn(googl["verification_badge"]["status"], ("CHECKS_PASSED", "PARTIAL_CHECKS"))
        self.assertEqual(len(googl["forecast_3statement"]), 5)
        self.assertIsNotNone(googl["dcf_valuation"]["intrinsic_value_perpetuity"])
        self.assertIsNotNone(googl["dcf_valuation"]["intrinsic_value_exit_multiple"])
        self.assertIsNotNone(googl["wacc_breakdown"]["wacc_pct"])

        tcs = build_three_statement_dcf_model("TCS.NS")
        self.assertTrue(tcs["available"])
        self.assertEqual(tcs["currency"], "INR")
        self.assertEqual(tcs["verification_badge"]["status"], "CHECKS_PASSED")
        self.assertEqual(len(tcs["forecast_3statement"]), 5)
        rf_src = tcs["wacc_breakdown"]["risk_free_source"]
        self.assertTrue("ASSUMPTION" in rf_src or "G-Sec" in rf_src or "User Input" in rf_src, f"Unexpected source: {rf_src}")

        # Verify Buffet Layer 1/2/3 signals, Market Cap Segment & Valuation Verdict
        for sym, m in (("GOOGL", googl), ("TCS.NS", tcs)):
            layers = m.get("buffet_layers")
            self.assertIsNotNone(layers, f"Missing buffet_layers on {sym}")
            self.assertIn(layers["market_cap_segment"]["segment"], ("Mega Cap", "Large Cap", "Mid Cap", "Small Cap", "Micro Cap"))
            self.assertIn(layers["valuation"]["verdict"], ("UNDERVALUED", "FAIRLY VALUED", "OVERVALUED", "N/A"))
            self.assertIn(layers["pipeline_stage"], (0, 1, 2, 3))
            for lk in ("layer1", "layer2", "layer3"):
                self.assertIn(layers[lk]["status"], ("PASS", "FAIL", "INCOMPLETE"))
                self.assertTrue(len(layers[lk]["checks"]) > 0)
            for chk in layers["layer1"]["checks"]:
                self.assertTrue(bool(chk.get("label")), f"Blank label on {sym} L1 {chk}")
                self.assertTrue(bool(chk.get("display")), f"Blank display on {sym} L1 {chk}")
                self.assertTrue(bool(chk.get("threshold")), f"Blank threshold on {sym} L1 {chk}")
                self.assertIn(chk["status"], ("PASS", "FAIL", "NA"))

            # Verify Valuation Calculation Assumptions, Data Sources & 5-Step Walk
            vm = m.get("valuation_methodology")
            self.assertIsNotNone(vm, f"Missing valuation_methodology on {sym}")
            self.assertTrue(len(vm.get("summary_narrative") or "") > 30)
            self.assertGreaterEqual(len(vm.get("assumptions") or []), 6)
            for a in vm["assumptions"]:
                self.assertTrue(bool(a.get("data_source")), f"Missing data_source on assumption {a}")
            self.assertGreaterEqual(len(vm.get("data_sources") or []), 6)
            for ds in vm["data_sources"]:
                self.assertTrue(bool(ds.get("source")) and bool(ds.get("tag_or_series")), f"Incomplete data_source {ds}")
            self.assertEqual(len(vm.get("steps") or []), 5)
            for st in vm["steps"]:
                self.assertTrue(bool(st.get("sources")), f"Missing sources on step {st}")

    def test_03_in_a_nutshell_news_brief_daily_and_weekly(self):
        now_ts = datetime.now(timezone.utc).timestamp()

        daily = get_market_news_brief("daily", force_refresh=False)
        self.assertEqual(daily["timeframe"], "daily")
        self.assertEqual(daily["cache_ttl_hours"], 2)
        exec_sum = daily["executive_summary"]
        self.assertIn(exec_sum["sentiment"], ("Positive Tone", "Negative Tone", "Neutral / Mixed Tone"))
        self.assertFalse(exec_sum["news_sentiment"]["is_investment_signal"])
        self.assertIn(exec_sum["fundamental_impact"]["label"], ("Direct Disclosures Active", "Macro-Driven Factors", "Mostly Commentary / Recaps"))
        self.assertIn(exec_sum["market_reaction"]["label"], ("Equities Higher", "Equities Lower", "Mixed Index Dispersion", "Unavailable"))
        self.assertTrue(len(exec_sum["market_pulse"]) > 15)
        self.assertGreaterEqual(len(exec_sum["catalysts"]), 1)
        from services.news_summary import headline_mentions_ticker, _get_ticker_company_map
        all_tags = list({tk for h in daily["headlines"] for tk in (h.get("ticker_tags") or [])})
        cmap = _get_ticker_company_map(all_tags)
        for h in daily["headlines"]:
            self.assertGreaterEqual(h["published_ts"], now_ts - 86400 - 300)
            for tk in (h.get("ticker_tags") or []):
                self.assertTrue(
                    headline_mentions_ticker(h["title"], tk, cmap.get(tk)),
                    f"Headline tagged {tk} without mentioning ticker/company: {h['title']}",
                )

        weekly = get_market_news_brief("weekly", force_refresh=False)
        self.assertEqual(weekly["timeframe"], "weekly")
        self.assertEqual(weekly["cache_ttl_hours"], 12)
        self.assertGreaterEqual(weekly["article_count"], daily["article_count"])

    def test_04_live_rest_api_endpoints(self):
        r_health = requests.get(f"{API_BASE}/health", timeout=10)
        self.assertEqual(r_health.status_code, 200)

        r_stats = requests.get(f"{API_BASE}/api/tickers/stats", timeout=15)
        self.assertEqual(r_stats.status_code, 200)
        self.assertGreater(r_stats.json()["us"]["russell2000"], 1500)

        r_search = requests.get(f"{API_BASE}/api/tickers/search?q=INFY", timeout=15)
        self.assertEqual(r_search.status_code, 200)
        self.assertTrue(any(x["symbol"] == "INFY.NS" for x in r_search.json()))

        r_us = requests.get(f"{API_BASE}/api/buffet/screener/us?index=Russell%202000&evaluated_only=false&page=1&page_size=20", timeout=20)
        self.assertEqual(r_us.status_code, 200)
        self.assertEqual(r_us.json()["currency"], "USD")
        self.assertGreater(r_us.json()["total_universe_matching"], 1500)

        r_us_eval = requests.get(f"{API_BASE}/api/buffet/screener/us?evaluated_only=true&segment=Mega%20Cap&page=1&page_size=20", timeout=20)
        self.assertEqual(r_us_eval.status_code, 200)
        us_body = r_us_eval.json()
        self.assertIn("stage_counts", us_body)
        if us_body["stocks"]:
            s0 = us_body["stocks"][0]
            self.assertEqual(s0.get("market_cap_segment"), "Mega Cap")
            self.assertIn(s0.get("valuation_verdict"), ("UNDERVALUED", "FAIRLY VALUED", "OVERVALUED", "N/A"))
            self.assertTrue(len(s0.get("layer1_checks") or []) > 0)
            self.assertTrue(len(s0.get("layer2_checks") or []) > 0)
            self.assertTrue(len(s0.get("layer3_checks") or []) > 0)
            self.assertIsNotNone(s0.get("valuation_methodology"))
            self.assertEqual(len(s0["valuation_methodology"].get("steps") or []), 5)

        r_us_val = requests.get(f"{API_BASE}/api/buffet/screener/us?evaluated_only=true&valuation=OVERVALUED&min_layer=0", timeout=20)
        self.assertEqual(r_us_val.status_code, 200)
        for row in r_us_val.json().get("stocks", []):
            self.assertEqual(row.get("valuation_verdict"), "OVERVALUED")

        r_in = requests.get(f"{API_BASE}/api/buffet/screener/india?index=NSE&evaluated_only=false&page=1&page_size=20", timeout=20)
        self.assertEqual(r_in.status_code, 200)
        self.assertEqual(r_in.json()["currency"], "INR")
        self.assertGreater(r_in.json()["total_universe_matching"], 2000)

        r_in_eval = requests.get(f"{API_BASE}/api/buffet/screener/india?evaluated_only=true&segment=Large%20Cap&page=1&page_size=20", timeout=20)
        self.assertEqual(r_in_eval.status_code, 200)
        in_body = r_in_eval.json()
        self.assertIn("stage_counts", in_body)
        if in_body["stocks"]:
            s0 = in_body["stocks"][0]
            self.assertEqual(s0.get("market_cap_segment"), "Large Cap")
            self.assertIn(s0.get("valuation_verdict"), ("UNDERVALUED", "FAIRLY VALUED", "OVERVALUED", "N/A"))
            self.assertTrue(len(s0.get("layer1_checks") or []) > 0)

        r_val_tcs = requests.get(f"{API_BASE}/api/buffet/valuation/TCS.NS", timeout=20)
        self.assertEqual(r_val_tcs.status_code, 200)
        tcs_json = r_val_tcs.json()
        self.assertEqual(tcs_json["currency"], "INR")
        self.assertIsNotNone(tcs_json.get("valuation_methodology"))
        self.assertEqual(len(tcs_json["valuation_methodology"].get("steps") or []), 5)
        self.assertGreaterEqual(len(tcs_json["valuation_methodology"].get("data_sources") or []), 6)

        r_resync = requests.post(f"{API_BASE}/api/buffet/resync/AAPL", timeout=25)
        self.assertEqual(r_resync.status_code, 200)
        self.assertEqual(r_resync.json()["currency"], "USD")

        r_brief = requests.get(f"{API_BASE}/api/news/brief?timeframe=daily", timeout=25)
        self.assertEqual(r_brief.status_code, 200)
        self.assertIn("executive_summary", r_brief.json())

        # India Buffett Indicator endpoint (official NSE + World Bank/FRED + optional ASSUMPTION override)
        r_ind_bi = requests.get(f"{API_BASE}/api/buffet/buffett-indicator?market=india", timeout=20)
        self.assertEqual(r_ind_bi.status_code, 200)
        ind_bi = r_ind_bi.json()
        self.assertEqual(ind_bi.get("market"), "IN")
        self.assertGreater(ind_bi.get("ratio_pct") or 0, 50)
        self.assertGreater(ind_bi.get("market_cap_trillion_usd") or 0, 1.0)
        self.assertGreater(ind_bi.get("gdp_trillion_usd") or 0, 1.0)
        self.assertEqual(ind_bi.get("type_tag"), "CALCULATED")
        self.assertIn("India Buffett Indicator =", ind_bi.get("formula") or "")

        r_ind_bi_user = requests.get(
            f"{API_BASE}/api/buffet/buffett-indicator?market=india&mcap_trillion=5.2&gdp_trillion=3.9",
            timeout=20,
        )
        self.assertEqual(r_ind_bi_user.status_code, 200)
        ind_user = r_ind_bi_user.json()
        self.assertGreater(ind_user.get("ratio_pct") or 0, 50)
        self.assertEqual(ind_user.get("type_tag"), "ASSUMPTION")

        # Indian stock full views (Quote/Fundamentals, History Chart, News)
        r_in_q = requests.get(f"{API_BASE}/api/stock/TCS.NS/quote", timeout=20)
        self.assertEqual(r_in_q.status_code, 200)
        in_q = r_in_q.json()
        self.assertIsNotNone(in_q.get("price"))
        self.assertIsNotNone(in_q.get("market_cap"))
        self.assertTrue(bool(in_q.get("sector")))

        r_in_hist = requests.get(f"{API_BASE}/api/stock/TCS.NS/history?period=1y&interval=1d", timeout=20)
        self.assertEqual(r_in_hist.status_code, 200)
        self.assertGreater(len(r_in_hist.json()), 30)

        r_in_news = requests.get(f"{API_BASE}/api/stock/TCS.NS/news", timeout=20)
        self.assertEqual(r_in_news.status_code, 200)
        self.assertIsInstance(r_in_news.json(), list)
        for item in r_in_news.json():
            self.assertIn("news_sentiment", item)
            self.assertIn("fundamental_impact", item)
            self.assertIn("market_reaction", item)

        # User Feedback API round-trip (and clean up synthetic test row)
        r_fb_post = requests.post(
            f"{API_BASE}/api/feedback/",
            json={"name": "QA Bot", "category": "Feature Request", "title": "__qa_test_item__", "message": "Integration verification test"},
            timeout=10,
        )
        self.assertEqual(r_fb_post.status_code, 200)
        fb_id = r_fb_post.json()["id"]

        r_fb_up = requests.post(f"{API_BASE}/api/feedback/{fb_id}/upvote", timeout=10)
        self.assertEqual(r_fb_up.status_code, 200)
        self.assertEqual(r_fb_up.json()["upvotes"], 1)

        r_fb_list = requests.get(f"{API_BASE}/api/feedback/", timeout=10)
        self.assertEqual(r_fb_list.status_code, 200)
        self.assertTrue(any(x["id"] == fb_id for x in r_fb_list.json()))

        from database import SessionLocal, UserFeedback
        db = SessionLocal()
        try:
            row = db.query(UserFeedback).filter(UserFeedback.id == fb_id).first()
            if row:
                db.delete(row)
                db.commit()
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
