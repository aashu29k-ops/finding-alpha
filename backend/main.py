"""
Finding Alpha - FastAPI Main Application
"""
import os
import sys
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from routers import market, stocks, screener, watchlist, options, news, sectors
from routers import buffet_screener, sec_fundamentals, backtest, tickers, feedback
from database import init_db

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(
    title="Finding Alpha API",
    description="Professional stock market research platform API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routers
app.include_router(market.router, prefix="/api/market", tags=["market"])
app.include_router(stocks.router, prefix="/api/stock", tags=["stocks"])
app.include_router(screener.router, prefix="/api/screener", tags=["screener"])
app.include_router(watchlist.router, prefix="/api/watchlist", tags=["watchlist"])
app.include_router(options.router, prefix="/api/options", tags=["options"])
app.include_router(news.router, prefix="/api/news", tags=["news"])
app.include_router(sectors.router, prefix="/api/sectors", tags=["sectors"])
app.include_router(buffet_screener.router, prefix="/api/buffet", tags=["buffet_screener"])
app.include_router(sec_fundamentals.router, prefix="/api/sec", tags=["sec_fundamentals"])
app.include_router(backtest.router, prefix="/api/backtest", tags=["backtest"])
app.include_router(tickers.router, prefix="/api/tickers", tags=["tickers"])
app.include_router(feedback.router, prefix="/api/feedback", tags=["feedback"])

@app.get("/health")
def health():
    return {"status": "ok"}

# Serve frontend build if dist folder exists
frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))
if os.path.exists(frontend_dist):
    assets_dir = os.path.join(frontend_dist, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api") or full_path.startswith("docs") or full_path.startswith("openapi.json"):
            raise HTTPException(status_code=404)
        file_path = os.path.join(frontend_dist, full_path)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(frontend_dist, "index.html"))
else:
    @app.get("/")
    def root():
        return {"message": "Finding Alpha API", "version": "1.0.0", "status": "running"}
