"""
User Suggestions & Feedback Router (SQLite + CSV Export)
"""

from __future__ import annotations

import csv
import io
import os
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from database import SessionLocal, UserFeedback

router = APIRouter()

_DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
os.makedirs(_DATA_DIR, exist_ok=True)
_CSV_PATH = os.path.join(_DATA_DIR, "user_feedback.csv")


class FeedbackCreate(BaseModel):
    name: Optional[str] = Field(default="Anonymous", max_length=120)
    email: Optional[str] = Field(default=None, max_length=160)
    category: str = Field(default="Feature Request", max_length=60)
    title: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=4, max_length=4000)
    page_context: Optional[str] = Field(default="/feedback", max_length=120)


def _serialize(row: UserFeedback) -> dict:
    return {
        "id": row.id,
        "name": row.name or "Anonymous",
        "email": row.email,
        "category": row.category,
        "title": row.title,
        "message": row.message,
        "page_context": row.page_context,
        "status": row.status,
        "upvotes": row.upvotes or 0,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _append_csv(item: dict) -> None:
    file_exists = os.path.exists(_CSV_PATH)
    try:
        with open(_CSV_PATH, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(["id", "created_at", "category", "title", "message", "name", "email", "page_context", "status", "upvotes"])
            writer.writerow([
                item["id"],
                item["created_at"],
                item["category"],
                item["title"],
                item["message"],
                item["name"],
                item.get("email") or "",
                item.get("page_context") or "",
                item["status"],
                item["upvotes"],
            ])
    except Exception:
        pass


@router.get("/")
def list_feedback(category: Optional[str] = Query(None), limit: int = Query(100, ge=1, le=500)):
    """List submitted user suggestions and bug reports newest first."""
    db = SessionLocal()
    try:
        q = db.query(UserFeedback)
        if category and category != "ALL":
            q = q.filter(UserFeedback.category == category)
        rows = q.order_by(UserFeedback.created_at.desc()).limit(limit).all()
        return [_serialize(r) for r in rows]
    finally:
        db.close()


@router.post("/")
def submit_feedback(payload: FeedbackCreate):
    """Persist new user suggestion/feedback in SQLite and append to CSV log."""
    title = payload.title.strip()
    message = payload.message.strip()
    if not title or not message:
        raise HTTPException(status_code=400, detail="Title and message are required.")

    db = SessionLocal()
    try:
        row = UserFeedback(
            name=(payload.name or "Anonymous").strip() or "Anonymous",
            email=payload.email.strip() if payload.email and payload.email.strip() else None,
            category=(payload.category or "Feature Request").strip(),
            title=title,
            message=message,
            page_context=payload.page_context or "/feedback",
            status="Open",
            upvotes=0,
            created_at=datetime.utcnow(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        data = _serialize(row)
        _append_csv(data)
        return data
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Could not save feedback: {exc}")
    finally:
        db.close()


@router.post("/{feedback_id}/upvote")
def upvote_feedback(feedback_id: int):
    """Upvote a community suggestion."""
    db = SessionLocal()
    try:
        row = db.query(UserFeedback).filter(UserFeedback.id == feedback_id).first()
        if not row:
            raise HTTPException(status_code=404, detail="Feedback item not found")
        row.upvotes = (row.upvotes or 0) + 1
        db.commit()
        db.refresh(row)
        return _serialize(row)
    finally:
        db.close()


@router.get("/export.csv")
def export_feedback_csv():
    """Download all feedback entries as CSV."""
    db = SessionLocal()
    try:
        rows = db.query(UserFeedback).order_by(UserFeedback.created_at.desc()).all()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "created_at", "category", "title", "message", "name", "email", "page_context", "status", "upvotes"])
        for r in rows:
            s = _serialize(r)
            writer.writerow([
                s["id"], s["created_at"], s["category"], s["title"], s["message"],
                s["name"], s.get("email") or "", s.get("page_context") or "", s["status"], s["upvotes"],
            ])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=finding_alpha_feedback.csv"},
        )
    finally:
        db.close()
