"""Market overview router"""
from fastapi import APIRouter
from providers import get_market_overview, get_sector_performance

router = APIRouter()

@router.get("/overview")
def market_overview():
    return get_market_overview()

@router.get("/sectors")
def sector_perf():
    return get_sector_performance()
