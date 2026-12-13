"""
Server-Side Tier Enforcement Middleware (Base vs Pro)

Inspects every /api/* request:
- Checks httpOnly Pro session cookie via verify_session_token()
- Default-denies all non-Base endpoints with HTTP 401 when unauthenticated
- Strips Base endpoint responses down to strictly approved public fields so Pro metrics
  (DCF, intrinsic values, moat scores, ratios, rankings, watchlist alerts) NEVER leave
  the server in a Base response.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from services.auth import (
    SESSION_COOKIE_NAME,
    record_access_event,
    touch_member_seen,
    verify_session_token,
)

# Exact allowlist of Base endpoints accessible without signing in:
# Tuple of (allowed_methods, compiled_regex, sanitizer_name_or_none)
BASE_ALLOWLIST: List[Tuple[set, re.Pattern, Optional[str]]] = [
    ({"GET"}, re.compile(r"^/api/auth/me/?$"), None),
    ({"POST"}, re.compile(r"^/api/auth/login/?$"), None),
    ({"POST"}, re.compile(r"^/api/auth/logout/?$"), None),
    ({"POST"}, re.compile(r"^/api/auth/track/?$"), None),
    ({"GET"}, re.compile(r"^/api/base/preview/?$"), "base_preview"),
    ({"GET"}, re.compile(r"^/api/market/overview/?$"), None),
    ({"GET"}, re.compile(r"^/api/market/sectors/?$"), None),
    ({"GET"}, re.compile(r"^/api/tickers/search/?$"), "ticker_search"),
    ({"GET"}, re.compile(r"^/api/stock/[^/]+/quote/?$"), "stock_quote"),
    ({"GET"}, re.compile(r"^/api/stock/[^/]+/history/?$"), None),
    ({"GET"}, re.compile(r"^/api/news/?$"), "public_news"),
    ({"GET"}, re.compile(r"^/api/news/brief/?$"), "public_news_brief"),
    ({"GET", "POST"}, re.compile(r"^/api/watchlist/?$"), None),
    ({"PUT", "DELETE"}, re.compile(r"^/api/watchlist/\d+/?$"), None),
    ({"GET", "POST"}, re.compile(r"^/api/watchlist/\d+/items/?$"), None),
    ({"DELETE"}, re.compile(r"^/api/watchlist/\d+/items/[^/]+/?$"), None),
    ({"GET", "POST"}, re.compile(r"^/api/feedback/?$"), None),
    ({"POST"}, re.compile(r"^/api/feedback/\d+/upvote/?$"), None),
]

_STOCK_QUOTE_BASE_KEYS = {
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

_PREVIEW_TICKER_BASE_KEYS = {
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

_SEARCH_BASE_KEYS = {
    "symbol",
    "raw_symbol",
    "company_name",
    "market",
    "exchange",
    "currency",
}

_NEWS_BASE_KEYS = {
    "title",
    "source",
    "url",
    "published",
    "relative_time",
    "category",
    "category_theme",
    "summary",
    "ticker_tags",
    "relevance",
    "news_sentiment",
    "fundamental_impact",
    "market_reaction",
}


def _match_base_rule(method: str, path: str) -> Optional[Tuple[bool, Optional[str]]]:
    m = method.upper()
    for methods, pattern, sanitizer in BASE_ALLOWLIST:
        if m in methods and pattern.match(path):
            return True, sanitizer
    return None


def _pick_keys(obj: Any, allowed: Iterable[str]) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        return {}
    return {k: obj[k] for k in allowed if k in obj}


def _sanitize_base_payload(sanitizer: str, data: Any) -> Any:
    if sanitizer == "base_preview" and isinstance(data, dict):
        tickers = [
            _pick_keys(t, _PREVIEW_TICKER_BASE_KEYS)
            for t in (data.get("tickers") or [])[:5]
            if isinstance(t, dict)
        ]
        return {
            "tier": "base",
            "sample_limit": 5,
            "notice": data.get("notice"),
            "last_updated": data.get("last_updated"),
            "tickers": tickers,
        }

    if sanitizer == "stock_quote" and isinstance(data, dict):
        clean = _pick_keys(data, _STOCK_QUOTE_BASE_KEYS)
        if "company" not in clean and data.get("company_name"):
            clean["company"] = data.get("company_name")
        if clean.get("change") is None and data.get("price") is not None and data.get("prev_close"):
            try:
                clean["change"] = round(float(data["price"]) - float(data["prev_close"]), 2)
            except Exception:
                pass
        clean["tier"] = "base"
        return clean

    if sanitizer == "ticker_search" and isinstance(data, list):
        return [_pick_keys(item, _SEARCH_BASE_KEYS) for item in data if isinstance(item, dict)]

    if sanitizer == "public_news" and isinstance(data, list):
        return [_pick_keys(item, _NEWS_BASE_KEYS) for item in data if isinstance(item, dict)]

    if sanitizer == "public_news_brief" and isinstance(data, dict):
        clean_brief = dict(data)
        exec_sum = dict(clean_brief.get("executive_summary") or {})
        exec_sum["watchlist_alerts"] = []
        clean_brief["executive_summary"] = exec_sum
        clean_brief["headlines"] = [
            _pick_keys(item, _NEWS_BASE_KEYS)
            for item in (clean_brief.get("headlines") or [])
            if isinstance(item, dict)
        ]
        return clean_brief

    return data


async def _read_response_body(response: Response) -> bytes:
    chunks: List[bytes] = []
    async for chunk in response.body_iterator:
        chunks.append(chunk)
    return b"".join(chunks)


class TierAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path

        # Let CORS preflight & non-API routes (health, SPA, robots.txt, sitemap.xml) pass through
        if request.method == "OPTIONS" or not path.startswith("/api/"):
            return await call_next(request)

        token = request.cookies.get(SESSION_COOKIE_NAME)
        session_payload = verify_session_token(token)
        tier = "pro" if session_payload else "base"
        role = session_payload.get("role", "owner") if session_payload else "base"
        user_email = session_payload.get("email") if session_payload else None
        request.state.tier = tier
        request.state.role = role
        request.state.user_email = user_email

        fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        client_ip = fwd or (request.client.host if request.client else "unknown")
        user_agent = request.headers.get("user-agent", "")

        if path.startswith("/api/admin"):
            if tier != "pro":
                resp = JSONResponse(
                    status_code=401,
                    content={"detail": "Authentication required", "tier": "base", "tier_required": "pro"},
                )
                resp.headers["X-Finding-Alpha-Tier"] = "base"
                resp.headers["X-Robots-Tag"] = "noindex, nofollow"
                return resp
            if role != "owner":
                resp = JSONResponse(
                    status_code=403,
                    content={"detail": "Owner privileges required"},
                )
                resp.headers["X-Finding-Alpha-Tier"] = tier
                resp.headers["X-Robots-Tag"] = "noindex, nofollow"
                return resp

        base_match = _match_base_rule(request.method, path)
        if tier != "pro" and not base_match:
            record_access_event(
                event_type="api_access",
                email="anonymous",
                role="base",
                tier="base",
                ip_address=client_ip,
                user_agent=user_agent,
                method=request.method,
                path=path,
                status_code=401,
                detail="Blocked unauthenticated Pro API request",
                throttle_seconds=30,
            )
            resp = JSONResponse(
                status_code=401,
                content={
                    "detail": "Authentication required for Pro tier access.",
                    "tier": "base",
                    "tier_required": "pro",
                },
            )
            resp.headers["X-Finding-Alpha-Tier"] = "base"
            resp.headers["X-Robots-Tag"] = "noindex, nofollow"
            return resp

        response = await call_next(request)

        if role == "member" and user_email:
            touch_member_seen(user_email, client_ip)

        if not (
            path.startswith("/api/auth/")
            or path.startswith("/api/admin/")
        ):
            record_access_event(
                event_type="api_access",
                email=user_email or "anonymous",
                role=role,
                tier=tier,
                ip_address=client_ip,
                user_agent=user_agent,
                method=request.method,
                path=path,
                status_code=response.status_code,
                detail=f"{request.method} {path}",
                throttle_seconds=60,
            )

        sanitizer = base_match[1] if base_match else None
        if tier == "base" and sanitizer and response.status_code == 200:
            content_type = (response.headers.get("content-type") or "").lower()
            if "application/json" in content_type:
                raw_body = await _read_response_body(response)
                try:
                    parsed = json.loads(raw_body.decode("utf-8"))
                    sanitized = _sanitize_base_payload(sanitizer, parsed)
                    clean_resp = JSONResponse(
                        status_code=response.status_code,
                        content=sanitized,
                    )
                    for hk, hv in response.headers.items():
                        if hk.lower() not in ("content-length", "content-type"):
                            clean_resp.headers[hk] = hv
                    clean_resp.headers["X-Finding-Alpha-Tier"] = "base"
                    clean_resp.headers["X-Robots-Tag"] = "noindex, nofollow"
                    return clean_resp
                except Exception:
                    return JSONResponse(
                        status_code=500,
                        content={"detail": "Response sanitization error"},
                    )

        response.headers["X-Finding-Alpha-Tier"] = tier
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        if tier == "pro":
            response.headers["Cache-Control"] = "private, no-store"
        return response
