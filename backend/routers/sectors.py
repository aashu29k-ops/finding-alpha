"""Sectors router"""
from fastapi import APIRouter
from providers import get_sector_performance

router = APIRouter()

SECTOR_STOCKS = {
    "Technology": ["AAPL","MSFT","NVDA","AMD","INTC","QCOM","AVGO","ORCL","CRM","ADBE","NOW","MU","KLAC","LRCX","AMAT","PLTR","PANW","SNPS","CDNS","MRVL"],
    "Health Care": ["UNH","LLY","JNJ","ABBV","MRK","PFE","AMGN","GILD","TMO","MDT","SYK","REGN","ZTS","ISRG","DHR"],
    "Financials": ["JPM","BAC","GS","MS","WFC","C","BLK","SPGI","AXP","V","MA","CB","MMC"],
    "Consumer Disc.": ["AMZN","TSLA","HD","MCD","NKE","SBUX","TJX","LOW","BKNG","ABNB","CMG","LULU"],
    "Communication": ["META","GOOGL","NFLX","DIS","CMCSA","TMUS","T","VZ","SNAP","PINS","EA"],
    "Industrials": ["GE","CAT","RTX","UNP","HON","BA","LMT","DE","MMM","CSX","ETN","PH"],
    "Consumer Staples": ["WMT","PG","KO","PEP","COST","PM","MO","CL","KMB","GIS","K"],
    "Energy": ["XOM","CVX","COP","SLB","EOG","MPC","PSX","VLO","OXY","HAL","BKR"],
    "Utilities": ["NEE","DUK","SO","D","AEP","SRE","PCG","EXC","ED","XEL"],
    "Real Estate": ["PLD","AMT","EQIX","CCI","O","WELL","DLR","PSA","EQR","SPG"],
    "Materials": ["LIN","APD","SHW","ECL","NEM","FCX","NUE","MOS","ALB","CF"],
}


@router.get("/")
def get_sectors():
    return get_sector_performance()


@router.get("/{sector}/stocks")
def get_sector_stocks(sector: str):
    # Find case-insensitive match
    match = None
    for s in SECTOR_STOCKS:
        if s.lower().replace(" ","") == sector.lower().replace(" ",""):
            match = s
            break
    if not match:
        return {"error": f"Sector '{sector}' not found", "available": list(SECTOR_STOCKS.keys())}
    return {"sector": match, "tickers": SECTOR_STOCKS[match]}
