"""
Finding Alpha - FastAPI Main Application
"""
import os
import sys
from contextlib import asynccontextmanager
from dotenv import load_dotenv

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_BACKEND_DIR, ".env"))
load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from routers import market, stocks, screener, watchlist, options, news, sectors
from routers import buffet_screener, sec_fundamentals, backtest, tickers, feedback
from routers import auth, base_tier, admin
from middleware.tier_auth import TierAuthMiddleware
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

# Explicit origins required when allow_credentials=True for httpOnly session cookies
_default_origins = [
    "https://finding-alpha.onrender.com",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "https://localhost",
    "capacitor://localhost",
]
_extra_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()
]
_allowed_origins = list(dict.fromkeys(_default_origins + _extra_origins))

# Register TierAuthMiddleware first so CORSMiddleware wraps it and adds CORS headers even on 401
app.add_middleware(TierAuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routers
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])
app.include_router(base_tier.router, prefix="/api/base", tags=["base_tier"])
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
            resp = FileResponse(file_path)
            if full_path.endswith(".html"):
                resp.headers["X-Robots-Tag"] = "noindex, nofollow"
            return resp
        resp = FileResponse(os.path.join(frontend_dist, "index.html"))
        resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        return resp
else:
    @app.get("/")
    def root():
        return {"message": "Finding Alpha API", "version": "1.0.0", "status": "running"}
