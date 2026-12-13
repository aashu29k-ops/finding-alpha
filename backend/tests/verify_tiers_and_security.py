"""
Verification Suite for Finding Alpha Access Tiers, Security & SEO Compliance.

Runs a live local Uvicorn server on an ephemeral port and verifies via real HTTP requests
(`requests.Session` with real cookies):
1. All Pro endpoints return HTTP 401 when logged out.
2. All Base endpoints return HTTP 200 with ZERO Pro fields leaked (recursive key check)
   and /api/base/preview strictly caps at 5 sample tickers.
3. Invalid login fails with 401; valid owner login sets httpOnly, SameSite session cookie.
4. Logged-in Pro session accesses Pro endpoints cleanly (200) with full fields.
5. Logout clears cookie and revokes Pro access back to 401.
6. CORS credentials + X-Robots-Tag noindex + robots.txt + sitemap.xml + zero query-string API keys.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
from typing import Any, List, Set

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, BACKEND_DIR)

TEST_EMAIL = "owner@findingalpha.test"
TEST_PASSWORD = "Verify-Strong-Password-2026!"

from services.auth import hash_password

os.environ["PRO_OWNER_EMAIL"] = TEST_EMAIL
os.environ["PRO_PASSWORD_HASH"] = hash_password(TEST_PASSWORD)
os.environ["SESSION_SECRET"] = "test-session-secret-0123456789abcdef0123456789abcdef"
os.environ["COOKIE_SECURE"] = "false"
os.environ["COOKIE_SAMESITE"] = "lax"

import requests
import uvicorn
from main import app

FORBIDDEN_PRO_KEYS: Set[str] = {
    "intrinsic_value",
    "intrinsic_value_per_share",
    "intrinsic_value_perpetuity",
    "intrinsic_value_exit_multiple",
    "margin_of_safety_pct",
    "moat_score",
    "moat_assessment",
    "moat_source",
    "moat_source_reason",
    "buffet_pass",
    "layer1_status",
    "layer2_status",
    "layer3_status",
    "layer1_checks",
    "layer2_checks",
    "layer3_checks",
    "wacc_pct",
    "valuation_verdict",
    "valuation_label",
    "valuation_range",
    "dcf_valuation",
    "dcf_computed",
    "research_quality_score",
    "reconciliation_checks",
    "pipeline_stage",
    "ranking",
    "rank",
    "score",
    "pe",
    "forward_pe",
    "peg",
    "roe",
    "roic",
    "roce_5y_avg",
    "de_ratio",
    "is_watchlist_hit",
    "screen_badges",
    "news_sentiment",
    "fundamental_impact",
    "market_reaction",
}


def find_forbidden_keys(obj: Any, path: str = "") -> List[str]:
    hits: List[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            cur = f"{path}.{k}" if path else str(k)
            if str(k) in FORBIDDEN_PRO_KEYS:
                hits.append(cur)
            hits.extend(find_forbidden_keys(v, cur))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(find_forbidden_keys(item, f"{path}[{idx}]"))
    return hits


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def run_all_checks() -> None:
    # Verify no API key is placed in Gemini query URL in news_summary.py
    ns_path = os.path.join(BACKEND_DIR, "services", "news_summary.py")
    with open(ns_path, "r", encoding="utf-8") as f:
        ns_src = f.read()
    assert "?key={gemini_key}" not in ns_src, "Gemini key must be in header, not query URL"
    assert '"x-goog-api-key": gemini_key' in ns_src
    print("[PASS] 0. news_summary.py sends GEMINI_API_KEY via x-goog-api-key header (not URL query string)")

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()

    base = f"http://127.0.0.1:{port}"
    for _ in range(40):
        try:
            r = requests.get(f"{base}/health", timeout=1)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.25)
    else:
        server.should_exit = True
        raise RuntimeError("Local verification uvicorn server failed to start")

    try:
        sess = requests.Session()

        # 1. Confirm /api/auth/me starts in Base tier
        me = sess.get(f"{base}/api/auth/me", timeout=5)
        assert me.status_code == 200, f"/api/auth/me status={me.status_code}"
        me_json = me.json()
        assert me_json["authenticated"] is False
        assert me_json["tier"] == "base"
        assert me_json["email"] is None
        print("[PASS] 1. Initial /api/auth/me -> base, unauthenticated")

        # 2. Call EVERY Pro endpoint while logged out and confirm HTTP 401
        pro_endpoints = [
            ("GET", "/api/buffet/config"),
            ("PUT", "/api/buffet/config"),
            ("GET", "/api/buffet/universe"),
            ("POST", "/api/buffet/universe/sync"),
            ("GET", "/api/buffet/screener/us"),
            ("GET", "/api/buffet/screener/india"),
            ("GET", "/api/buffet/valuation/NVDA"),
            ("POST", "/api/buffet/resync/NVDA"),
            ("POST", "/api/buffet/batch/sync"),
            ("GET", "/api/buffet/batch/fakejob"),
            ("GET", "/api/buffet/thesis/NVDA"),
            ("GET", "/api/buffet/buffett-indicator"),
            ("GET", "/api/sec/macro/buffett-indicator"),
            ("GET", "/api/sec/screener"),
            ("GET", "/api/sec/NVDA/analysis"),
            ("GET", "/api/sec/NVDA/three-statement"),
            ("POST", "/api/sec/NVDA/resync"),
            ("GET", "/api/screener/presets"),
            ("GET", "/api/screener/results"),
            ("GET", "/api/backtest/presets"),
            ("POST", "/api/backtest/run"),
            ("GET", "/api/backtest/jobs"),
            ("GET", "/api/backtest/jobs/fake"),
            ("GET", "/api/options/AAPL"),
            ("GET", "/api/sectors/"),
            ("GET", "/api/sectors/Technology/stocks"),
            ("GET", "/api/stock/AAPL/fundamentals"),
            ("GET", "/api/stock/AAPL/financials"),
            ("GET", "/api/stock/AAPL/insider"),
            ("GET", "/api/stock/AAPL/news"),
            ("GET", "/api/tickers/stats"),
            ("POST", "/api/tickers/sync"),
            ("GET", "/api/tickers/AAPL"),
            ("GET", "/api/feedback/export.csv"),
            ("GET", "/api/admin/users"),
            ("POST", "/api/admin/users"),
            ("GET", "/api/admin/activity"),
            ("GET", "/api/admin/activity/export.csv"),
        ]
        for method, path in pro_endpoints:
            r = sess.request(method, f"{base}{path}", timeout=5)
            assert r.status_code == 401, f"Expected 401 on {method} {path}, got {r.status_code}"
            assert r.headers.get("X-Robots-Tag") == "noindex, nofollow"
        print(f"[PASS] 2. All {len(pro_endpoints)} Pro endpoints returned HTTP 401 when logged out")

        # 3. Call Base endpoints while logged out and confirm ZERO Pro fields leak
        preview = sess.get(f"{base}/api/base/preview", timeout=15)
        assert preview.status_code == 200, f"/api/base/preview failed: {preview.status_code}"
        p_json = preview.json()
        assert p_json["tier"] == "base"
        assert p_json["sample_limit"] == 5
        assert len(p_json["tickers"]) <= 5
        allowed_preview_keys = {
            "ticker",
            "company_name",
            "price",
            "change",
            "change_pct",
            "exchange",
            "currency",
            "data_freshness",
            "last_updated",
        }
        for row in p_json["tickers"]:
            extra = set(row.keys()) - allowed_preview_keys
            assert not extra, f"/api/base/preview leaked unexpected keys: {extra}"
        leaks = find_forbidden_keys(p_json)
        assert not leaks, f"/api/base/preview leaked Pro keys: {leaks}"
        print(f"[PASS] 3a. /api/base/preview -> 200, {len(p_json['tickers'])} sample tickers, 0 Pro fields")

        quote_r = sess.get(f"{base}/api/stock/AAPL/quote", timeout=15)
        assert quote_r.status_code == 200, f"/api/stock/AAPL/quote failed: {quote_r.status_code}"
        q_json = quote_r.json()
        assert q_json.get("tier") == "base"
        allowed_quote_keys = {
            "tier",
            "ticker",
            "company",
            "price",
            "change",
            "change_pct",
            "exchange",
            "currency",
            "market",
            "data_freshness",
            "last_updated",
        }
        extra_q = set(q_json.keys()) - allowed_quote_keys
        assert not extra_q, f"Base /quote leaked unexpected keys: {extra_q}"
        q_leaks = find_forbidden_keys(q_json)
        assert not q_leaks, f"Base /quote leaked Pro keys: {q_leaks}"
        print("[PASS] 3b. Base /api/stock/AAPL/quote -> 200, stripped strictly to public fields, 0 Pro fields")

        search_r = sess.get(f"{base}/api/tickers/search?q=AAPL", timeout=10)
        assert search_r.status_code == 200
        s_json = search_r.json()
        s_leaks = find_forbidden_keys(s_json)
        assert not s_leaks, f"Base /tickers/search leaked Pro keys: {s_leaks}"
        for item in s_json:
            extra_s = set(item.keys()) - {"symbol", "raw_symbol", "company_name", "market", "exchange", "currency"}
            assert not extra_s, f"Base /tickers/search leaked unexpected keys: {extra_s}"
        print(f"[PASS] 3c. Base /api/tickers/search -> 200, {len(s_json)} hits, 0 Pro fields")

        news_r = sess.get(f"{base}/api/news/?limit=5", timeout=15)
        assert news_r.status_code == 200
        n_json = news_r.json()
        for item in n_json:
            assert "screen_badges" not in item and "is_watchlist_hit" not in item
        print(f"[PASS] 3d. Base /api/news/ -> 200, {len(n_json)} items, no watchlist/screener leaks")

        brief_r = sess.get(f"{base}/api/news/brief?timeframe=daily", timeout=20)
        assert brief_r.status_code == 200, f"Base /api/news/brief failed: {brief_r.status_code}"
        b_json = brief_r.json()
        assert (b_json.get("executive_summary") or {}).get("watchlist_alerts") == []
        print("[PASS] 3d2. Base /api/news/brief -> 200 (Market Wire full access, watchlist alerts stripped)")

        wl_r = sess.get(f"{base}/api/watchlist/", timeout=10)
        assert wl_r.status_code == 200 and len(wl_r.json()) > 0
        wl_id = wl_r.json()[0]["id"]
        wl_items_r = sess.get(f"{base}/api/watchlist/{wl_id}/items", timeout=20)
        assert wl_items_r.status_code == 200
        wl_items = wl_items_r.json()
        assert len(wl_items) > 0 and wl_items[0].get("price") is not None, f"Watchlist missing live price: {wl_items[:1]}"
        assert wl_items[0].get("pe") is not None or wl_items[0].get("roe") is not None or wl_items[0].get("rsi_14") is not None
        # Also test company-name resolution ('TESLA' -> 'TSLA') on a temporary watchlist and clean up
        tmp_wl = sess.post(f"{base}/api/watchlist/", json={"name": "__tmp_verify_wl"}, timeout=5).json()
        add_tsla = sess.post(f"{base}/api/watchlist/{tmp_wl['id']}/items", json={"ticker": "TESLA"}, timeout=15)
        assert add_tsla.status_code == 200 and add_tsla.json()["ticker"] == "TSLA"
        tmp_items = sess.get(f"{base}/api/watchlist/{tmp_wl['id']}/items", timeout=15).json()
        assert len(tmp_items) == 1 and tmp_items[0]["ticker"] == "TSLA" and tmp_items[0]["price"] is not None
        sess.delete(f"{base}/api/watchlist/{tmp_wl['id']}", timeout=5)
        print(f"[PASS] 3d3. Base /api/watchlist/{wl_id}/items -> 200, {len(wl_items)} items with live price, ratios & RSI(14) + company-name resolution")

        mkt_r = sess.get(f"{base}/api/market/overview", timeout=15)
        assert mkt_r.status_code == 200
        assert not find_forbidden_keys(mkt_r.json())
        sec_r = sess.get(f"{base}/api/market/sectors", timeout=15)
        assert sec_r.status_code == 200
        assert not find_forbidden_keys(sec_r.json())
        print("[PASS] 3e. Base /api/market/overview & /sectors -> 200, 0 Pro fields")

        # 4. Invalid login -> 401
        bad_email = sess.post(f"{base}/api/auth/login", json={"email": "wrong@example.com", "password": TEST_PASSWORD}, timeout=5)
        assert bad_email.status_code == 401
        bad_pw = sess.post(f"{base}/api/auth/login", json={"email": TEST_EMAIL, "password": "wrong-password"}, timeout=5)
        assert bad_pw.status_code == 401
        print("[PASS] 4. Invalid email / password both rejected with 401")

        # 5. Valid owner login -> httpOnly cookie set -> Pro endpoints work
        ok_login = sess.post(f"{base}/api/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD}, timeout=5)
        assert ok_login.status_code == 200, f"Valid login failed: {ok_login.text}"
        set_cookie_header = ok_login.headers.get("set-cookie", "")
        assert "fa_session=" in set_cookie_header
        assert "httponly" in set_cookie_header.lower()
        assert "samesite=lax" in set_cookie_header.lower()

        me_pro = sess.get(f"{base}/api/auth/me", timeout=5).json()
        assert me_pro["authenticated"] is True and me_pro["tier"] == "pro"

        pro_check_routes = [
            "/api/buffet/config",
            "/api/buffet/screener/us?page_size=10",
            "/api/buffet/valuation/NVDA",
            "/api/sec/macro/buffett-indicator",
            "/api/screener/presets",
            "/api/backtest/presets",
            "/api/watchlist/",
            "/api/stock/AAPL/fundamentals",
            "/api/tickers/stats",
        ]
        for p_route in pro_check_routes:
            pr = sess.get(f"{base}{p_route}", timeout=20)
            assert pr.status_code == 200, f"Pro route {p_route} failed after login: {pr.status_code} ({pr.text[:160]})"
            assert pr.headers.get("X-Finding-Alpha-Tier") == "pro"

        pro_quote = sess.get(f"{base}/api/stock/AAPL/quote", timeout=15).json()
        assert "tier" not in pro_quote and len(pro_quote.keys()) > len(allowed_quote_keys)

        scr_search = sess.get(f"{base}/api/screener/results?search=AAPL", timeout=20)
        assert scr_search.status_code == 200
        scr_rows = scr_search.json()
        assert any(r.get("ticker") == "AAPL" and r.get("price") is not None for r in scr_rows), f"Screener search AAPL failed: {scr_rows[:2]}"
        print(f"[PASS] 5. Owner login sets httpOnly cookie; all {len(pro_check_routes)} sampled Pro routes + screener search returned 200 + full fields")

        # 6. Verify admin routes return 401 while logged out, and 200 for Owner
        assert sess.get(f"{base}/api/admin/users", timeout=5).status_code == 200
        assert sess.get(f"{base}/api/admin/activity", timeout=5).status_code == 200

        # 6b. Owner grants Pro access to a test member, member logs in, hits Pro, gets 403 on Admin, gets revoked -> 401
        guest_email = "guest_verify@example.com"
        guest_pw = "Guest-Pass-2026!"
        # Clean up any leftover test guest from prior aborted runs
        existing_u = sess.get(f"{base}/api/admin/users", timeout=5).json().get("users", [])
        for u in existing_u:
            if u["email"] == guest_email:
                sess.delete(f"{base}/api/admin/users/{u['id']}", timeout=5)

        created = sess.post(
            f"{base}/api/admin/users",
            json={"email": guest_email, "name": "Guest Verify", "password": guest_pw, "notes": "Automated test"},
            timeout=5,
        )
        assert created.status_code == 200, f"Admin create user failed: {created.text}"
        guest_id = created.json()["id"]

        guest_sess = requests.Session()
        g_login = guest_sess.post(
            f"{base}/api/auth/login",
            json={"email": guest_email, "password": guest_pw},
            timeout=5,
        )
        assert g_login.status_code == 200 and g_login.json()["role"] == "member"
        # Guest can access Pro endpoints
        assert guest_sess.get(f"{base}/api/buffet/config", timeout=5).status_code == 200
        assert guest_sess.get(f"{base}/api/watchlist/", timeout=5).status_code == 200
        # Guest gets 403 Forbidden on Owner admin endpoints!
        assert guest_sess.get(f"{base}/api/admin/users", timeout=5).status_code == 403
        assert guest_sess.get(f"{base}/api/admin/activity", timeout=5).status_code == 403
        # Guest records a page view
        assert guest_sess.post(f"{base}/api/auth/track", json={"path": "/buffet"}, timeout=5).status_code == 200

        # Owner revokes guest -> guest's existing cookie MUST be rejected with 401 immediately
        rev = sess.patch(f"{base}/api/admin/users/{guest_id}", json={"is_active": False}, timeout=5)
        assert rev.status_code == 200 and rev.json()["status"] == "REVOKED"
        assert guest_sess.get(f"{base}/api/buffet/config", timeout=5).status_code == 401
        assert guest_sess.get(f"{base}/api/auth/me", timeout=5).json()["tier"] == "base"

        # Owner checks activity feed sees logins + page_view + admin_action
        act = sess.get(f"{base}/api/admin/activity?limit=50", timeout=5)
        assert act.status_code == 200
        act_json = act.json()
        ev_emails = {e["email"] for e in act_json.get("events", [])}
        assert TEST_EMAIL in ev_emails and guest_email in ev_emails
        assert "anonymous" in ev_emails

        # Clean up temporary guest user
        del_r = sess.delete(f"{base}/api/admin/users/{guest_id}", timeout=5)
        assert del_r.status_code == 200 and del_r.json()["deleted"] is True
        print("[PASS] 5b. Owner granted member access -> Pro 200, Admin 403, Activity tracked, Revoke immediately returns 401")

        # 6c. Logout -> cookie cleared -> Pro & Admin routes 401 again
        out = sess.post(f"{base}/api/auth/logout", timeout=5)
        assert out.status_code == 200
        assert sess.get(f"{base}/api/auth/me", timeout=5).json()["tier"] == "base"
        assert sess.get(f"{base}/api/buffet/screener/us", timeout=5).status_code == 401
        assert sess.get(f"{base}/api/stock/AAPL/fundamentals", timeout=5).status_code == 401
        assert sess.get(f"{base}/api/admin/users", timeout=5).status_code == 401
        assert sess.get(f"{base}/api/admin/activity", timeout=5).status_code == 401
        print("[PASS] 6. Logout clears session; Pro & Admin routes revert to 401")

        # 7. Verify SEO static assets & X-Robots-Tag when serving built dist
        robots = sess.get(f"{base}/robots.txt", timeout=5)
        assert robots.status_code == 200
        txt = robots.text
        assert "Disallow: /buffet" in txt and "Disallow: /api/" in txt
        print("[PASS] 7a. /robots.txt served & excludes /api/ and Pro routes")

        sitemap = sess.get(f"{base}/sitemap.xml", timeout=5)
        assert sitemap.status_code == 200
        xml = sitemap.text
        assert "/buffet" not in xml and "/screener" not in xml and "/options" not in xml
        print("[PASS] 7b. /sitemap.xml served & excludes all Pro routes")

        home = sess.get(f"{base}/", timeout=5)
        assert home.status_code == 200
        assert home.headers.get("X-Robots-Tag") == "noindex, nofollow"
        assert 'name="robots" content="noindex, nofollow"' in home.text
        print("[PASS] 7c. Root HTML carries both meta robots noindex,nofollow and X-Robots-Tag header")

        # 8. Check CORS credentials header for allowed origin
        cors_r = sess.get(
            f"{base}/api/auth/me",
            headers={"Origin": "https://finding-alpha.onrender.com"},
            timeout=5,
        )
        assert cors_r.headers.get("Access-Control-Allow-Origin") == "https://finding-alpha.onrender.com"
        assert cors_r.headers.get("Access-Control-Allow-Credentials") == "true"
        print("[PASS] 8. CORS reflects explicit allowlisted origin with Access-Control-Allow-Credentials: true")
    finally:
        server.should_exit = True
        t.join(timeout=3)


if __name__ == "__main__":
    run_all_checks()
