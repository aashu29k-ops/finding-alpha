"""
Authentication & Page Visit Tracking Router for Finding Alpha
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from services.auth import (
    SESSION_COOKIE_NAME,
    authenticate_credentials,
    clear_failed_logins,
    create_session_token,
    get_cookie_settings,
    is_auth_configured,
    is_login_rate_limited,
    record_access_event,
    record_failed_login,
    touch_member_seen,
    verify_session_token,
)

router = APIRouter()


class LoginPayload(BaseModel):
    email: str
    password: str


class TrackPagePayload(BaseModel):
    path: str


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if fwd:
        return fwd
    return request.client.host if request.client else "unknown"


@router.get("/me")
def get_auth_status(request: Request):
    """Return current session tier ('base' or 'pro') and role ('owner' or 'member')."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    payload = verify_session_token(token)
    if payload:
        if payload.get("role") == "member":
            touch_member_seen(payload.get("email"), _client_ip(request))
        return {
            "authenticated": True,
            "tier": "pro",
            "role": payload.get("role", "owner"),
            "email": payload.get("email"),
            "name": payload.get("name"),
            "auth_configured": True,
        }
    return {
        "authenticated": False,
        "tier": "base",
        "role": None,
        "email": None,
        "name": None,
        "auth_configured": is_auth_configured(),
    }


@router.post("/login")
def login(payload: LoginPayload, request: Request, response: Response):
    """Authenticate either the primary owner or an invited Pro member."""
    if not is_auth_configured():
        raise HTTPException(
            status_code=503,
            detail="Pro authentication is not configured on server (set PRO_OWNER_EMAIL and PRO_PASSWORD_HASH).",
        )

    ip = _client_ip(request)
    ua = request.headers.get("user-agent", "")
    submitted_email = (payload.email or "").strip().lower()

    if is_login_rate_limited(ip):
        record_access_event(
            event_type="login_failed",
            email=submitted_email or "anonymous",
            role="base",
            tier="base",
            ip_address=ip,
            user_agent=ua,
            method="POST",
            path="/api/auth/login",
            status_code=429,
            detail="Rate limited after too many failed attempts",
        )
        raise HTTPException(
            status_code=429,
            detail="Too many failed sign-in attempts. Wait 15 minutes and try again.",
        )

    auth_user = authenticate_credentials(submitted_email, payload.password or "", client_ip=ip)
    if not auth_user:
        record_failed_login(ip)
        record_access_event(
            event_type="login_failed",
            email=submitted_email or "anonymous",
            role="base",
            tier="base",
            ip_address=ip,
            user_agent=ua,
            method="POST",
            path="/api/auth/login",
            status_code=401,
            detail="Invalid credentials, inactive, or expired account",
        )
        raise HTTPException(status_code=401, detail="Invalid email or password")

    clear_failed_logins(ip)
    token = create_session_token(
        email=auth_user["email"],
        role=auth_user["role"],
        token_version=int(auth_user.get("token_version", 1)),
    )
    cookie_cfg = get_cookie_settings()
    response.set_cookie(
        key=cookie_cfg["key"],
        value=token,
        httponly=cookie_cfg["httponly"],
        secure=cookie_cfg["secure"],
        samesite=cookie_cfg["samesite"],
        max_age=cookie_cfg["max_age"],
        path=cookie_cfg["path"],
    )

    record_access_event(
        event_type="login_success",
        email=auth_user["email"],
        role=auth_user["role"],
        tier="pro",
        ip_address=ip,
        user_agent=ua,
        method="POST",
        path="/api/auth/login",
        status_code=200,
        detail=f"Signed in as {auth_user['role']}",
    )

    return {
        "authenticated": True,
        "tier": "pro",
        "role": auth_user["role"],
        "email": auth_user["email"],
        "name": auth_user.get("name"),
    }


@router.post("/logout")
def logout(request: Request, response: Response):
    """Clear the httpOnly Pro session cookie and log sign-out."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    payload = verify_session_token(token)
    if payload:
        record_access_event(
            event_type="logout",
            email=payload.get("email"),
            role=payload.get("role", "member"),
            tier="pro",
            ip_address=_client_ip(request),
            user_agent=request.headers.get("user-agent", ""),
            method="POST",
            path="/api/auth/logout",
            status_code=200,
            detail="Signed out",
        )

    cookie_cfg = get_cookie_settings()
    response.delete_cookie(
        key=cookie_cfg["key"],
        path=cookie_cfg["path"],
        httponly=cookie_cfg["httponly"],
        secure=cookie_cfg["secure"],
        samesite=cookie_cfg["samesite"],
    )
    return {
        "authenticated": False,
        "tier": "base",
        "role": None,
        "email": None,
        "name": None,
    }


@router.post("/track")
def track_page_view(payload: TrackPagePayload, request: Request):
    """Record a throttled route visit for owner visibility (both Base & Pro)."""
    clean_path = (payload.path or "/").strip()[:160]
    if not clean_path.startswith("/"):
        clean_path = "/" + clean_path

    tier = getattr(request.state, "tier", "base")
    role = getattr(request.state, "role", "base")
    email = getattr(request.state, "user_email", None)
    ip = _client_ip(request)
    ua = request.headers.get("user-agent", "")

    if role == "member" and email:
        touch_member_seen(email, ip)

    record_access_event(
        event_type="page_view",
        email=email or "anonymous",
        role=role,
        tier=tier,
        ip_address=ip,
        user_agent=ua,
        method="VIEW",
        path=clean_path,
        status_code=200,
        detail=f"Visited {clean_path}",
        throttle_seconds=30,
    )
    return {"ok": True}
