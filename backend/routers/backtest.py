"""
Backtesting Agent Router
========================
Runs non-blocking point-in-time, split-aware SEC + Yahoo Finance backtests
using FastAPI BackgroundTasks and SQLite job state tracking.
"""

from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from services.backtest_agent import (
    create_backtest_job,
    get_backtest_job,
    list_backtest_jobs,
    run_backtest_simulation,
)

router = APIRouter()

BACKTEST_PRESETS = {
    "buffett_value_mix": {
        "label": "Buffett Value & GARP Basket (10 Stocks)",
        "tickers": ["META", "GOOGL", "MSFT", "CROX", "QCOM", "CSCO", "CVX", "JNJ", "KO", "BRK-B"],
    },
    "split_stress_test": {
        "label": "Split-Integrity Stress Test (AAPL, NVDA, AMZN, GOOGL, MSFT)",
        "tickers": ["AAPL", "NVDA", "AMZN", "GOOGL", "MSFT"],
    },
    "quality_compounders": {
        "label": "Quality Compounders (12 Stocks)",
        "tickers": ["AAPL", "MSFT", "GOOGL", "NVDA", "COST", "HD", "V", "MA", "DECK", "KLAC", "TXN", "ADI"],
    },
}


class BacktestRunRequest(BaseModel):
    tickers: List[str] = Field(default_factory=lambda: ["META", "GOOGL", "MSFT", "CROX", "QCOM", "CSCO", "AAPL", "NVDA"])
    years: int = Field(8, ge=5, le=10)
    frequency: str = Field("annual", pattern="^(annual|quarterly)$")
    discount_rate: float = Field(0.10, ge=0.05, le=0.25)
    terminal_growth: float = Field(0.03, ge=0.0, le=0.08)
    require_quality_pass: bool = Field(False)
    fcf_basis: str = Field("fcf", pattern="^(fcf|normalized_3y|owner_earnings)$")


@router.get("/presets")
def get_presets():
    return BACKTEST_PRESETS


@router.post("/run")
def start_backtest(req: BacktestRunRequest, background_tasks: BackgroundTasks):
    """Queue a point-in-time historical valuation backtest in the background."""
    tickers = [t.strip().upper() for t in req.tickers if t.strip()]
    if not tickers:
        raise HTTPException(status_code=400, detail="At least one ticker symbol is required.")
    if len(tickers) > 30:
        raise HTTPException(status_code=400, detail="Please select at most 30 tickers per backtest run.")

    params = req.model_dump()
    params["tickers"] = tickers
    job_id = create_backtest_job(params)

    background_tasks.add_task(
        run_backtest_simulation,
        tickers=tickers,
        years=req.years,
        frequency=req.frequency,
        discount_rate=req.discount_rate,
        terminal_growth=req.terminal_growth,
        require_quality_pass=req.require_quality_pass,
        fcf_basis=req.fcf_basis,
        job_id=job_id,
    )

    return {"job_id": job_id, "status": "pending", "params": params}


@router.get("/jobs")
def get_jobs():
    """List recent backtest jobs."""
    return list_backtest_jobs(limit=15)


@router.get("/jobs/{job_id}")
def get_job_status(job_id: str):
    """Fetch progress and completed results for a specific backtest job."""
    job = get_backtest_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Backtest job not found")
    return job
