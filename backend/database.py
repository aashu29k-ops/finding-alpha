"""
Finding Alpha - Database Models
SQLite/SQLAlchemy ORM models
"""
from sqlalchemy import create_engine, Column, String, Integer, Float, DateTime, Boolean, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./finding_alpha.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Watchlist(Base):
    __tablename__ = "watchlists"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    id = Column(Integer, primary_key=True, index=True)
    watchlist_id = Column(Integer, nullable=False, index=True)
    ticker = Column(String, nullable=False)
    added_at = Column(DateTime, default=datetime.utcnow)
    sort_order = Column(Integer, default=0)


class SavedScreen(Base):
    __tablename__ = "saved_screens"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    filters = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)


class SecCikMapping(Base):
    __tablename__ = "sec_cik_map"
    ticker = Column(String, primary_key=True, index=True)
    cik = Column(String, nullable=False, index=True)
    company_name = Column(String, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow)


class SecFactsCache(Base):
    __tablename__ = "sec_company_facts_cache"
    cik = Column(String, primary_key=True, index=True)
    ticker = Column(String, nullable=True, index=True)
    entity_name = Column(String, nullable=True)
    normalized_json = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)


class MacroSeriesCache(Base):
    __tablename__ = "sec_macro_cache"
    series_id = Column(String, primary_key=True, index=True)
    data_json = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)


class BacktestJob(Base):
    __tablename__ = "backtest_jobs"
    job_id = Column(String, primary_key=True, index=True)
    status = Column(String, nullable=False, default="pending")
    progress = Column(Float, default=0.0)
    current_step = Column(String, default="Queued")
    params_json = Column(JSON, nullable=True)
    result_json = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TickerMaster(Base):
    """Unified multi-market searchable ticker master (US SEC/Nasdaq/NYSE/AMEX + India NSE/BSE)."""
    __tablename__ = "ticker_master"
    symbol = Column(String, primary_key=True, index=True)
    raw_symbol = Column(String, nullable=False, index=True)
    company_name = Column(String, nullable=False, index=True)
    market = Column(String, nullable=False, index=True)       # "US" | "IN"
    exchange = Column(String, nullable=False, index=True)     # "NASDAQ", "NYSE", "AMEX", "NSE", "BSE"
    cik_or_isin = Column(String, nullable=True, index=True)   # 10-digit CIK (US) or ISIN (IN)
    currency = Column(String, nullable=False)                 # "USD" | "INR"
    sector = Column(String, nullable=True, index=True)
    index_tags = Column(String, nullable=True)                # comma-separated: "S&P 500,Nasdaq,Dow Jones,Russell 2000"
    alt_symbol = Column(String, nullable=True)                # fallback ".BO" symbol for dual-listed Indian stocks
    updated_at = Column(DateTime, default=datetime.utcnow)


class IndiaFinancialsCache(Base):
    """Cached Ind-AS standardized financial statements for Indian listed stocks."""
    __tablename__ = "india_financials_cache"
    symbol = Column(String, primary_key=True, index=True)
    isin = Column(String, nullable=True)
    company_name = Column(String, nullable=True)
    normalized_json = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)


class DcfValuationCache(Base):
    """Cached 3-Statement DCF + Buffet Screener scorecard per ticker."""
    __tablename__ = "dcf_valuation_cache"
    symbol = Column(String, primary_key=True, index=True)
    market = Column(String, nullable=False, index=True)       # "US" | "IN"
    exchange = Column(String, nullable=True)
    index_tags = Column(String, nullable=True)
    company_name = Column(String, nullable=True)
    sector = Column(String, nullable=True)
    currency = Column(String, nullable=False)
    price = Column(Float, nullable=True)
    market_cap = Column(Float, nullable=True)
    intrinsic_value = Column(Float, nullable=True)
    margin_of_safety_pct = Column(Float, nullable=True)
    wacc_pct = Column(Float, nullable=True)
    moat_score = Column(Integer, nullable=True)
    quality_score = Column(Integer, nullable=True)
    buffet_pass = Column(Boolean, default=False, index=True)
    verification_status = Column(String, nullable=True)       # "VERIFIED" | "WARNING" | "UNAVAILABLE"
    filing_source = Column(String, nullable=True)             # "SEC 10-K" | "Ind-AS (NSE/BSE)"
    summary_json = Column(JSON, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow)


class DcfBatchJob(Base):
    """Background batch processing progress for 3-Statement DCF screener sync."""
    __tablename__ = "dcf_batch_jobs"
    job_id = Column(String, primary_key=True, index=True)
    market = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending")
    progress = Column(Float, default=0.0)
    processed = Column(Integer, default=0)
    total = Column(Integer, default=0)
    current_symbol = Column(String, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class UserFeedback(Base):
    """Community suggestions, feature requests & bug reports."""
    __tablename__ = "user_feedback"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=True, default="Anonymous")
    email = Column(String, nullable=True)
    category = Column(String, nullable=False, default="Feature Request")
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    page_context = Column(String, nullable=True)
    status = Column(String, nullable=False, default="Open")
    upvotes = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Watchlist).count() == 0:
            default_lists = [
                Watchlist(name="My Stocks"),
                Watchlist(name="High Growth"),
                Watchlist(name="Dividends"),
                Watchlist(name="Watchlist"),
            ]
            db.add_all(default_lists)
            db.commit()
            wl = db.query(Watchlist).filter(Watchlist.name == "My Stocks").first()
            if wl:
                items = [
                    WatchlistItem(watchlist_id=wl.id, ticker="AAPL", sort_order=0),
                    WatchlistItem(watchlist_id=wl.id, ticker="MSFT", sort_order=1),
                    WatchlistItem(watchlist_id=wl.id, ticker="NVDA", sort_order=2),
                    WatchlistItem(watchlist_id=wl.id, ticker="GOOGL", sort_order=3),
                    WatchlistItem(watchlist_id=wl.id, ticker="AMZN", sort_order=4),
                ]
                db.add_all(items)
                db.commit()
    finally:
        db.close()
