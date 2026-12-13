"""
Finding Alpha — Owner + Invited Member Authentication & Access Audit Service

Provides:
- Scrypt / PBKDF2-SHA256 password hashing & constant-time verification
- HMAC-SHA256 signed stateless session tokens for httpOnly cookies
- Multi-user authentication:
    1) Primary Owner via PRO_OWNER_EMAIL + PRO_PASSWORD_HASH env vars (role="owner")
    2) Invited Pro Members via SQLite AuthorizedUser table (role="member") with instant revocation
- IP failed-login rate limiting
- Audit logging (login_success, login_failed, logout, page_view, api_access, admin_action)
"""

from __future__ import annotations

import base64
from collections import defaultdict
from datetime import datetime
import hashlib
import hmac
import json
import logging
import os
import secrets
from threading import Lock
import time
from typing import Any, Dict, Optional

from database import AccessLog, AuthorizedUser, SessionLocal

logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "fa_session"

_EPHEMERAL_SECRET: Optional[str] = None
_SECRET_WARNED = False

_FAILED_ATTEMPTS: Dict[str, list] = defaultdict(list)
_RATE_LOCK = Lock()
MAX_LOGIN_ATTEMPTS = 10
RATE_WINDOW_SECONDS = 900  # 15 minutes

_LOG_THROTTLE: Dict[tuple, float] = {}
_LOG_LOCK = Lock()
MAX_ACCESS_LOG_ROWS = 5000


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(val: str) -> bytes:
    pad = "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode((val + pad).encode("ascii"))


def get_owner_email() -> str:
    return os.getenv("PRO_OWNER_EMAIL", "").strip().strip('"').strip("'").lower()


def get_password_hash() -> str:
    return os.getenv("PRO_PASSWORD_HASH", "").strip().strip('"').strip("'")


def is_auth_configured() -> bool:
    return bool(get_owner_email() and get_password_hash())


def get_session_secret() -> bytes:
    global _EPHEMERAL_SECRET, _SECRET_WARNED
    env_secret = os.getenv("SESSION_SECRET", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    if _EPHEMERAL_SECRET is None:
        _EPHEMERAL_SECRET = secrets.token_hex(32)
    if not _SECRET_WARNED:
        _SECRET_WARNED = True
        logger.warning(
            "SESSION_SECRET env var is not set; using ephemeral per-process secret (sessions invalidate on restart)."
        )
    return _EPHEMERAL_SECRET.encode("utf-8")


def hash_password(password: str) -> str:
    """Create a salted scrypt password hash string."""
    if not password:
        raise ValueError("Password cannot be empty")
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored scrypt or pbkdf2_sha256 hash in constant time."""
    if not password or not stored_hash:
        return False
    parts = stored_hash.strip().split("$")
    try:
        scheme = parts[0].lower()
        if scheme == "scrypt" and len(parts) == 6:
            n = int(parts[1])
            r = int(parts[2])
            p = int(parts[3])
            salt = bytes.fromhex(parts[4])
            expected = bytes.fromhex(parts[5])
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=n,
                r=r,
                p=p,
                dklen=len(expected),
            )
            return hmac.compare_digest(derived, expected)
        if scheme == "pbkdf2_sha256" and len(parts) == 4:
            iterations = int(parts[1])
            salt = bytes.fromhex(parts[2])
            expected = bytes.fromhex(parts[3])
            derived = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                salt,
                iterations,
                dklen=len(expected),
            )
            return hmac.compare_digest(derived, expected)
    except Exception:
        return False
    return False


def get_session_ttl_seconds() -> int:
    try:
        val = int(os.getenv("SESSION_TTL_SECONDS", "604800"))
        return max(300, val)
    except ValueError:
        return 604800


def create_session_token(email: str, role: str = "owner", token_version: int = 1) -> str:
    """Create an HMAC-SHA256 signed token containing identity, role, token_version & expiry."""
    now = int(time.time())
    payload = {
        "email": email.strip().lower(),
        "tier": "pro",
        "role": role,
        "tv": int(token_version),
        "iat": now,
        "exp": now + get_session_ttl_seconds(),
        "jti": secrets.token_hex(8),
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = hmac.new(get_session_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def verify_session_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    """
    Validate token signature, expiration, and either:
    - Primary owner against PRO_OWNER_EMAIL
    - Invited member against SQLite AuthorizedUser (active, unexpired, matching token_version)
    """
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(get_session_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if payload.get("tier") != "pro":
            return None
        if int(payload.get("exp", 0)) <= int(time.time()):
            return None

        token_email = str(payload.get("email") or "").strip().lower()
        role = str(payload.get("role") or "owner").strip().lower()

        if role == "owner":
            if not is_auth_configured():
                return None
            owner = get_owner_email()
            if not owner or not hmac.compare_digest(token_email.encode("utf-8"), owner.encode("utf-8")):
                return None
            return {
                "email": owner,
                "tier": "pro",
                "role": "owner",
                "name": "Owner",
            }

        if role == "member":
            tv = int(payload.get("tv", 0))
            db = SessionLocal()
            try:
                user = db.query(AuthorizedUser).filter(AuthorizedUser.email == token_email).first()
                if not user or not user.is_active:
                    return None
                if int(user.token_version or 0) != tv:
                    return None
                if user.expires_at and user.expires_at <= datetime.utcnow():
                    return None
                return {
                    "email": user.email,
                    "tier": "pro",
                    "role": "member",
                    "name": user.name or user.email,
                    "user_id": user.id,
                }
            finally:
                db.close()

        return None
    except Exception:
        return None


def authenticate_credentials(email: str, password: str, client_ip: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Authenticate against Primary Owner env credentials OR active AuthorizedUser in SQLite.
    Returns auth info dict on success, or None on failure / disabled / expired.
    """
    submitted_email = (email or "").strip().lower()
    if not submitted_email or not password:
        return None

    # 1. Check primary Owner env credentials
    if is_auth_configured():
        owner_email = get_owner_email()
        stored_hash = get_password_hash()
        email_ok = hmac.compare_digest(submitted_email.encode("utf-8"), owner_email.encode("utf-8"))
        pw_ok = verify_password(password, stored_hash)
        if email_ok and pw_ok:
            return {
                "email": owner_email,
                "tier": "pro",
                "role": "owner",
                "name": "Owner",
                "token_version": 1,
            }

    # 2. Check invited Pro members in DB
    db = SessionLocal()
    try:
        user = db.query(AuthorizedUser).filter(AuthorizedUser.email == submitted_email).first()
        if not user or not user.is_active:
            return None
        if user.expires_at and user.expires_at <= datetime.utcnow():
            return None
        if not verify_password(password, user.password_hash):
            return None
        now = datetime.utcnow()
        user.last_login_at = now
        user.last_seen_at = now
        user.login_count = int(user.login_count or 0) + 1
        if client_ip:
            user.last_ip = client_ip
        db.commit()
        return {
            "email": user.email,
            "tier": "pro",
            "role": "member",
            "name": user.name or user.email,
            "user_id": user.id,
            "token_version": int(user.token_version or 1),
        }
    except Exception as exc:
        logger.warning(f"Member credential check failed: {exc}")
        db.rollback()
        return None
    finally:
        db.close()


def get_cookie_settings() -> Dict[str, Any]:
    """Return secure cookie parameters driven by environment variables."""
    cookie_secure_env = os.getenv("COOKIE_SECURE", "").strip().lower()
    if cookie_secure_env in ("true", "1", "yes"):
        secure = True
    elif cookie_secure_env in ("false", "0", "no"):
        secure = False
    else:
        secure = bool(os.getenv("RENDER"))

    samesite = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()
    if samesite not in ("lax", "strict", "none"):
        samesite = "lax"
    if samesite == "none":
        secure = True

    return {
        "key": SESSION_COOKIE_NAME,
        "httponly": True,
        "secure": secure,
        "samesite": samesite,
        "max_age": get_session_ttl_seconds(),
        "path": "/",
    }


def is_login_rate_limited(client_ip: str) -> bool:
    now = time.time()
    cutoff = now - RATE_WINDOW_SECONDS
    with _RATE_LOCK:
        recent = [ts for ts in _FAILED_ATTEMPTS[client_ip] if ts >= cutoff]
        _FAILED_ATTEMPTS[client_ip] = recent
        return len(recent) >= MAX_LOGIN_ATTEMPTS


def record_failed_login(client_ip: str) -> None:
    now = time.time()
    with _RATE_LOCK:
        _FAILED_ATTEMPTS[client_ip].append(now)


def clear_failed_logins(client_ip: str) -> None:
    with _RATE_LOCK:
        _FAILED_ATTEMPTS.pop(client_ip, None)


def parse_device_label(user_agent: Optional[str]) -> str:
    """Return concise browser + OS label from User-Agent without external parser."""
    ua = (user_agent or "").strip()
    if not ua:
        return "Unknown Device"
    low = ua.lower()
    if "python-requests" in low or "urllib" in low or "curl/" in low or "httpx" in low:
        return "API / Script Client"

    if "edg/" in low or "edge/" in low:
        browser = "Edge"
    elif "opr/" in low or "opera" in low:
        browser = "Opera"
    elif "chrome/" in low and "safari/" in low:
        browser = "Chrome"
    elif "firefox/" in low:
        browser = "Firefox"
    elif "safari/" in low:
        browser = "Safari"
    else:
        browser = "Browser"

    if "android" in low:
        os_name = "Android"
    elif "iphone" in low:
        os_name = "iPhone"
    elif "ipad" in low:
        os_name = "iPad"
    elif "windows" in low:
        os_name = "Windows"
    elif "mac os x" in low or "macintosh" in low:
        os_name = "macOS"
    elif "linux" in low:
        os_name = "Linux"
    else:
        os_name = "Web"

    return f"{browser} · {os_name}"


def touch_member_seen(email: Optional[str], ip_address: Optional[str] = None) -> None:
    """Update last_seen_at / last_ip on AuthorizedUser (throttled per email)."""
    if not email:
        return
    key = ("touch", email.lower())
    now_ts = time.time()
    with _LOG_LOCK:
        if now_ts - _LOG_THROTTLE.get(key, 0.0) < 60.0:
            return
        _LOG_THROTTLE[key] = now_ts

    db = SessionLocal()
    try:
        user = db.query(AuthorizedUser).filter(AuthorizedUser.email == email.lower()).first()
        if user:
            user.last_seen_at = datetime.utcnow()
            if ip_address:
                user.last_ip = ip_address
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def record_access_event(
    event_type: str,
    email: Optional[str],
    role: Optional[str],
    tier: Optional[str],
    ip_address: Optional[str],
    user_agent: Optional[str],
    method: Optional[str],
    path: Optional[str],
    status_code: Optional[int] = None,
    detail: Optional[str] = None,
    throttle_seconds: int = 0,
) -> None:
    """Persist an audit log row in access_logs with optional per-actor/path deduplication."""
    actor = (email or "").strip().lower() or "anonymous"
    if throttle_seconds > 0:
        key = (actor, ip_address or "", event_type, path or "")
        now_ts = time.time()
        with _LOG_LOCK:
            last_ts = _LOG_THROTTLE.get(key, 0.0)
            if now_ts - last_ts < throttle_seconds:
                return
            _LOG_THROTTLE[key] = now_ts
            if len(_LOG_THROTTLE) > 4000:
                _LOG_THROTTLE.clear()

    db = SessionLocal()
    try:
        row = AccessLog(
            timestamp=datetime.utcnow(),
            event_type=event_type,
            email=actor,
            role=role or "base",
            tier=tier or "base",
            ip_address=ip_address,
            user_agent=(user_agent or "")[:240],
            device_label=parse_device_label(user_agent),
            method=method,
            path=(path or "")[:200],
            status_code=status_code,
            detail=(detail or "")[:400] if detail else None,
        )
        db.add(row)
        db.commit()

        # Keep table compact on free-tier SQLite
        total = db.query(AccessLog).count()
        if total > MAX_ACCESS_LOG_ROWS + 250:
            cutoff_row = (
                db.query(AccessLog.id)
                .order_by(AccessLog.id.desc())
                .offset(MAX_ACCESS_LOG_ROWS)
                .limit(1)
                .first()
            )
            if cutoff_row:
                db.query(AccessLog).filter(AccessLog.id <= cutoff_row[0]).delete(synchronize_session=False)
                db.commit()
    except Exception as exc:
        logger.debug(f"Access log write skipped: {exc}")
        db.rollback()
    finally:
        db.close()
