"""
Owner Admin Router: Invited User Management & Dashboard Access Activity Monitor
Protected server-side: requires Pro session with role == 'owner' (401 unauth / 403 member).
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
import io
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import AccessLog, AuthorizedUser, get_db
from services.auth import (
    get_owner_email,
    hash_password,
    record_access_event,
)

router = APIRouter()

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _require_owner(request: Request) -> str:
    tier = getattr(request.state, "tier", "base")
    role = getattr(request.state, "role", "base")
    email = getattr(request.state, "user_email", None)
    if tier != "pro":
        raise HTTPException(status_code=401, detail="Authentication required")
    if role != "owner":
        raise HTTPException(status_code=403, detail="Owner privileges required")
    return email or get_owner_email()


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if fwd:
        return fwd
    return request.client.host if request.client else "unknown"


class CreateUserPayload(BaseModel):
    email: str
    name: Optional[str] = None
    password: str
    expires_in_days: Optional[int] = None
    notes: Optional[str] = None


class UpdateUserPayload(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None
    expires_in_days: Optional[int] = None
    clear_expiry: Optional[bool] = None
    new_password: Optional[str] = None


def _serialize_user(u: AuthorizedUser) -> Dict[str, Any]:
    now = datetime.utcnow()
    is_expired = bool(u.expires_at and u.expires_at <= now)
    status = "REVOKED" if not u.is_active else ("EXPIRED" if is_expired else "ACTIVE")
    return {
        "id": u.id,
        "email": u.email,
        "name": u.name,
        "role": u.role,
        "is_active": bool(u.is_active),
        "is_expired": is_expired,
        "status": status,
        "expires_at": u.expires_at.isoformat() + "Z" if u.expires_at else None,
        "notes": u.notes,
        "created_by": u.created_by,
        "created_at": u.created_at.isoformat() + "Z" if u.created_at else None,
        "last_login_at": u.last_login_at.isoformat() + "Z" if u.last_login_at else None,
        "last_seen_at": u.last_seen_at.isoformat() + "Z" if u.last_seen_at else None,
        "last_ip": u.last_ip,
        "login_count": int(u.login_count or 0),
    }


def _serialize_log(row: AccessLog) -> Dict[str, Any]:
    return {
        "id": row.id,
        "timestamp": row.timestamp.isoformat() + "Z" if row.timestamp else None,
        "event_type": row.event_type,
        "email": row.email or "anonymous",
        "role": row.role or "base",
        "tier": row.tier or "base",
        "ip_address": row.ip_address or "--",
        "device_label": row.device_label or "Unknown",
        "user_agent": row.user_agent or "",
        "method": row.method or "",
        "path": row.path or "",
        "status_code": row.status_code,
        "detail": row.detail or "",
    }


@router.get("/users")
def list_authorized_users(request: Request, db: Session = Depends(get_db)):
    owner_email = _require_owner(request)
    users = db.query(AuthorizedUser).order_by(AuthorizedUser.created_at.desc()).all()
    return {
        "owner": {
            "email": owner_email,
            "role": "owner",
            "status": "ACTIVE",
        },
        "users": [_serialize_user(u) for u in users],
    }


@router.post("/users")
def create_authorized_user(
    payload: CreateUserPayload,
    request: Request,
    db: Session = Depends(get_db),
):
    owner_email = _require_owner(request)
    email = (payload.email or "").strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    if email == owner_email.lower():
        raise HTTPException(status_code=400, detail="This email is already the primary owner account.")
    if not payload.password or len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")

    existing = db.query(AuthorizedUser).filter(AuthorizedUser.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"{email} already exists. Edit or reactivate it below.")

    expires_at = None
    if payload.expires_in_days is not None and payload.expires_in_days > 0:
        expires_at = datetime.utcnow() + timedelta(days=int(payload.expires_in_days))

    user = AuthorizedUser(
        email=email,
        name=(payload.name or "").strip() or None,
        password_hash=hash_password(payload.password),
        role="member",
        is_active=True,
        token_version=1,
        expires_at=expires_at,
        notes=(payload.notes or "").strip() or None,
        created_by=owner_email,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    record_access_event(
        event_type="admin_action",
        email=owner_email,
        role="owner",
        tier="pro",
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        method="POST",
        path="/api/admin/users",
        status_code=200,
        detail=f"Granted Pro access to {email}",
    )
    return _serialize_user(user)


@router.patch("/users/{user_id}")
def update_authorized_user(
    user_id: int,
    payload: UpdateUserPayload,
    request: Request,
    db: Session = Depends(get_db),
):
    owner_email = _require_owner(request)
    user = db.query(AuthorizedUser).filter(AuthorizedUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    actions: List[str] = []

    if payload.name is not None:
        user.name = payload.name.strip() or None
    if payload.notes is not None:
        user.notes = payload.notes.strip() or None
    if payload.clear_expiry:
        user.expires_at = None
        actions.append("cleared expiry")
    elif payload.expires_in_days is not None and payload.expires_in_days > 0:
        user.expires_at = datetime.utcnow() + timedelta(days=int(payload.expires_in_days))
        actions.append(f"set expiry {payload.expires_in_days}d")

    if payload.is_active is not None and payload.is_active != user.is_active:
        user.is_active = bool(payload.is_active)
        if not user.is_active:
            user.token_version = int(user.token_version or 1) + 1
            actions.append("revoked access & invalidated sessions")
        else:
            actions.append("reactivated access")

    if payload.new_password:
        if len(payload.new_password) < 6:
            raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")
        user.password_hash = hash_password(payload.new_password)
        user.token_version = int(user.token_version or 1) + 1
        actions.append("reset password & invalidated sessions")

    db.commit()
    db.refresh(user)

    record_access_event(
        event_type="admin_action",
        email=owner_email,
        role="owner",
        tier="pro",
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        method="PATCH",
        path=f"/api/admin/users/{user_id}",
        status_code=200,
        detail=f"Updated {user.email}: {', '.join(actions) if actions else 'metadata'}",
    )
    return _serialize_user(user)


@router.delete("/users/{user_id}")
def delete_authorized_user(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    owner_email = _require_owner(request)
    user = db.query(AuthorizedUser).filter(AuthorizedUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    target_email = user.email
    db.delete(user)
    db.commit()

    record_access_event(
        event_type="admin_action",
        email=owner_email,
        role="owner",
        tier="pro",
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        method="DELETE",
        path=f"/api/admin/users/{user_id}",
        status_code=200,
        detail=f"Removed invited user {target_email}",
    )
    return {"deleted": True, "email": target_email}


@router.get("/activity")
def get_access_activity(
    request: Request,
    event_type: str = Query("ALL"),
    actor: str = Query("ALL"),
    search: str = Query(""),
    limit: int = Query(150, ge=10, le=500),
    db: Session = Depends(get_db),
):
    _require_owner(request)
    now = datetime.utcnow()
    since_24h = now - timedelta(hours=24)
    since_15m = now - timedelta(minutes=15)

    recent_24h_rows = (
        db.query(AccessLog)
        .filter(AccessLog.timestamp >= since_24h)
        .order_by(AccessLog.timestamp.desc())
        .all()
    )

    active_15m_keys = set()
    signed_in_emails_24h = set()
    unique_ips_24h = set()
    failed_logins_24h = 0

    actor_map: Dict[tuple, Dict[str, Any]] = {}
    for row in recent_24h_rows:
        em = (row.email or "anonymous").lower()
        ip = row.ip_address or "--"
        if ip and ip != "--":
            unique_ips_24h.add(ip)
        if row.timestamp and row.timestamp >= since_15m:
            active_15m_keys.add(em if em != "anonymous" else ip)
        if em != "anonymous" and row.role in ("owner", "member"):
            signed_in_emails_24h.add(em)
        if row.event_type == "login_failed":
            failed_logins_24h += 1

        k = (em, ip)
        if k not in actor_map:
            actor_map[k] = {
                "email": em,
                "role": row.role or "base",
                "tier": row.tier or "base",
                "ip_address": ip,
                "device_label": row.device_label or "Unknown",
                "last_seen": row.timestamp.isoformat() + "Z" if row.timestamp else None,
                "last_path": row.path or "/",
                "last_event_type": row.event_type,
                "events_24h": 1,
            }
        else:
            actor_map[k]["events_24h"] += 1

    active_members_count = (
        db.query(AuthorizedUser).filter(AuthorizedUser.is_active.is_(True)).count()
    )

    q = db.query(AccessLog)
    if event_type and event_type != "ALL":
        q = q.filter(AccessLog.event_type == event_type)
    if actor == "signed_in":
        q = q.filter(AccessLog.email != "anonymous", AccessLog.email.isnot(None))
    elif actor == "anonymous":
        q = q.filter((AccessLog.email == "anonymous") | (AccessLog.email.is_(None)))
    if search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            (AccessLog.email.ilike(pat))
            | (AccessLog.ip_address.ilike(pat))
            | (AccessLog.path.ilike(pat))
            | (AccessLog.detail.ilike(pat))
            | (AccessLog.device_label.ilike(pat))
        )

    events = q.order_by(AccessLog.timestamp.desc()).limit(limit).all()

    return {
        "summary": {
            "active_now_15m": len(active_15m_keys),
            "signed_in_24h": len(signed_in_emails_24h),
            "unique_ips_24h": len(unique_ips_24h),
            "total_events_24h": len(recent_24h_rows),
            "failed_logins_24h": failed_logins_24h,
            "active_members_count": active_members_count,
        },
        "recent_actors": list(actor_map.values())[:60],
        "events": [_serialize_log(r) for r in events],
        "generated_at": now.isoformat() + "Z",
    }


@router.get("/activity/export.csv")
def export_activity_csv(request: Request, db: Session = Depends(get_db)):
    _require_owner(request)
    rows = db.query(AccessLog).order_by(AccessLog.timestamp.desc()).limit(1000).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Timestamp (UTC)", "Event", "Email", "Role", "Tier", "IP", "Device", "Method", "Path", "Status", "Detail"])
    for r in rows:
        writer.writerow([
            r.timestamp.isoformat() + "Z" if r.timestamp else "",
            r.event_type,
            r.email or "anonymous",
            r.role or "base",
            r.tier or "base",
            r.ip_address or "",
            r.device_label or "",
            r.method or "",
            r.path or "",
            r.status_code or "",
            r.detail or "",
        ])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=finding_alpha_access_logs.csv"},
    )
