import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, RefreshCw, Globe, ZoomIn, ZoomOut, Share2, Lock, LogOut } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { getSavedZoom, stepZoom, resetZoom, ZOOM_EVENT_NAME } from '../utils/zoom';
import { ShareModal } from './ShareModal';

interface Props {
  onRefresh?: () => void;
  isRefreshing?: boolean;
}

interface SearchHit {
  symbol: string;
  raw_symbol: string;
  company_name: string;
  market: 'US' | 'IN';
  exchange: string;
  cik_or_isin?: string;
  currency: 'USD' | 'INR';
  sector?: string;
  index_tags?: string[];
}

export const Header: React.FC<Props> = ({ onRefresh, isRefreshing }) => {
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [open, setOpen] = useState(false);
  const [activeIdx, setActiveIdx] = useState(-1);
  const [searching, setSearching] = useState(false);
  const [zoomPct, setZoomPct] = useState<number>(() => getSavedZoom());
  const [shareOpen, setShareOpen] = useState(false);
  const { isPro, isOwner, email, openLoginModal, logout } = useAuth();
  const navigate = useNavigate();
  const boxRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onZoomChange = (ev: Event) => {
      const detail = (ev as CustomEvent<number>).detail;
      if (typeof detail === 'number') setZoomPct(detail);
    };
    window.addEventListener(ZOOM_EVENT_NAME, onZoomChange);
    return () => window.removeEventListener(ZOOM_EVENT_NAME, onZoomChange);
  }, []);

  useEffect(() => {
    const onClickOutside = (ev: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(ev.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onClickOutside);
    return () => document.removeEventListener('mousedown', onClickOutside);
  }, []);

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setHits([]);
      setOpen(false);
      setActiveIdx(-1);
      return;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await api.searchTickers(q, 'ALL', undefined, 14);
        setHits(Array.isArray(res) ? res : []);
        setOpen(true);
        setActiveIdx(-1);
      } catch {
        setHits([]);
      } finally {
        setSearching(false);
      }
    }, 180);
    return () => clearTimeout(timer);
  }, [query]);

  const selectSymbol = (sym: string) => {
    const target = sym.trim().toUpperCase();
    if (!target) return;
    navigate(`/stock/${encodeURIComponent(target)}`);
    setQuery('');
    setHits([]);
    setOpen(false);
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (activeIdx >= 0 && hits[activeIdx]) {
      selectSymbol(hits[activeIdx].symbol);
      return;
    }
    if (!query.trim()) return;
    if (hits.length > 0 && hits[0].symbol.toUpperCase() === query.trim().toUpperCase()) {
      selectSymbol(hits[0].symbol);
      return;
    }
    selectSymbol(query.trim().toUpperCase());
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || hits.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIdx((prev) => Math.min(prev + 1, hits.length - 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIdx((prev) => Math.max(prev - 1, -1));
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  };

  const ZoomControl = (
    <div
      className="flex items-center bg-[#131926] border border-[#243049] rounded-md overflow-hidden shrink-0"
      title="Adjust UI Zoom (75% - 150%)"
    >
      <button
        type="button"
        onClick={() => setZoomPct(stepZoom(-1))}
        disabled={zoomPct <= 75}
        className="px-2 py-1.5 text-slate-300 hover:text-white hover:bg-[#1c263b] disabled:opacity-35 transition-colors"
        aria-label="Zoom out"
        title="Zoom out"
      >
        <ZoomOut className="w-3.5 h-3.5" />
      </button>
      <button
        type="button"
        onClick={() => setZoomPct(resetZoom())}
        className="px-2 py-1 text-[10px] font-mono font-semibold text-slate-200 hover:bg-[#1c263b] border-x border-[#243049] min-w-[42px] text-center"
        title="Reset zoom to 100%"
      >
        {zoomPct}%
      </button>
      <button
        type="button"
        onClick={() => setZoomPct(stepZoom(1))}
        disabled={zoomPct >= 150}
        className="px-2 py-1.5 text-slate-300 hover:text-white hover:bg-[#1c263b] disabled:opacity-35 transition-colors"
        aria-label="Zoom in"
        title="Zoom in"
      >
        <ZoomIn className="w-3.5 h-3.5" />
      </button>
    </div>
  );

  return (
    <header className="border-b border-[#1e2738] bg-[#080b11]/95 backdrop-blur px-3 sm:px-4 py-2 md:py-0 md:h-14 flex flex-col md:flex-row md:items-center md:justify-between gap-2 sticky top-0 z-30 min-w-0">
      {/* Row 1 (Mobile) / Left+Right (Desktop) */}
      <div className="flex items-center justify-between gap-2 md:gap-3 w-full md:w-auto min-w-0">
        <button
          onClick={() => navigate('/')}
          className="flex items-center gap-2 group focus:outline-none shrink-0 min-w-0"
        >
          <div className="w-8 h-8 rounded bg-gradient-to-tr from-amber-500 to-orange-600 flex items-center justify-center font-black text-slate-950 shadow-lg shadow-amber-500/20 group-hover:scale-105 transition-transform shrink-0">
            α
          </div>
          <div className="flex flex-col text-left min-w-0">
            <span className="font-bold tracking-tight text-sm text-slate-100 flex items-center gap-1.5">
              FINDING ALPHA
              {isPro ? (
                <span
                  title={email ? `Signed in as ${email}` : 'Pro Tier Active'}
                  className="text-[9px] font-mono px-1.5 py-0.2 bg-amber-500/20 text-amber-300 rounded border border-amber-500/40"
                >
                  {isOwner ? 'OWNER' : 'PRO'}
                </span>
              ) : (
                <span className="text-[9px] font-mono px-1.5 py-0.2 bg-slate-800 text-slate-300 rounded border border-slate-600">
                  BASE
                </span>
              )}
            </span>
            <span className="text-[9px] sm:text-[10px] text-slate-400 font-mono leading-none truncate">EQUITY RESEARCH TERMINAL</span>
          </div>
        </button>

        {/* Mobile Quick Controls */}
        <div className="flex md:hidden items-center gap-1.5 shrink-0">
          {!isPro ? (
            <button
              type="button"
              onClick={openLoginModal}
              className="inline-flex items-center gap-1 px-2 py-1.5 text-[10px] font-mono font-bold bg-amber-500 hover:bg-amber-400 text-slate-950 rounded-md transition-colors whitespace-nowrap"
              title="Sign in for full access"
            >
              <Lock className="w-3 h-3" />
              Sign in
            </button>
          ) : (
            <button
              type="button"
              onClick={() => logout()}
              className="p-2 text-amber-300 hover:text-white bg-[#131926] border border-[#243049] rounded-md transition-colors"
              title="Sign out of Pro"
              aria-label="Sign out of Pro"
            >
              <LogOut className="w-4 h-4" />
            </button>
          )}
          <button
            type="button"
            onClick={() => setShareOpen(true)}
            className="p-2 text-amber-300 hover:text-white bg-[#131926] border border-[#243049] rounded-md transition-colors"
            title="Share Finding Alpha"
            aria-label="Share Finding Alpha"
          >
            <Share2 className="w-4 h-4" />
          </button>
          {onRefresh && (
            <button
              onClick={onRefresh}
              disabled={isRefreshing}
              className="p-2 text-slate-400 hover:text-slate-100 bg-[#131926] border border-[#243049] rounded-md transition-colors"
              title="Refresh Market Data"
            >
              <RefreshCw className={`w-4 h-4 ${isRefreshing ? 'animate-spin text-blue-400' : ''}`} />
            </button>
          )}
        </div>
      </div>

      {/* Global Multi-Market Search Bar (US SEC + India NSE/BSE) */}
      <div ref={boxRef} className="w-full md:flex-1 md:max-w-lg md:mx-6 relative">
        <form onSubmit={handleSearch}>
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search ticker (AAPL, TCS)..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onFocus={() => hits.length > 0 && setOpen(true)}
              onKeyDown={handleKeyDown}
              className="w-full bg-[#131926] border border-[#243049] rounded-md pl-9 pr-3 sm:pr-14 py-2 md:py-1.5 text-sm md:text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 font-mono transition-colors"
            />
            <kbd className="hidden sm:inline-block absolute right-2.5 top-1/2 -translate-y-1/2 text-[10px] font-mono bg-[#1c2436] px-1.5 py-0.5 rounded text-slate-400 border border-[#2c3954]">
              {searching ? '...' : 'ENTER'}
            </kbd>
          </div>
        </form>

        {open && hits.length > 0 && (
          <div className="absolute left-0 right-0 mt-1.5 bg-[#0e1422] border border-[#26344f] rounded-lg shadow-2xl shadow-black/70 overflow-hidden z-50 max-h-80 overflow-y-auto divide-y divide-[#1a2234]">
            {hits.map((item, idx) => (
              <button
                key={`${item.market}-${item.symbol}`}
                type="button"
                onClick={() => selectSymbol(item.symbol)}
                className={`w-full px-3 py-2.5 md:py-2 text-left flex items-center justify-between gap-2 transition-colors ${
                  idx === activeIdx ? 'bg-[#1a253b]' : 'hover:bg-[#141d2f]'
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-xs text-slate-100">{item.symbol}</span>
                    <span className={`text-[9px] font-mono px-1.5 py-0.2 rounded border ${
                      item.market === 'IN'
                        ? 'bg-orange-500/10 text-orange-300 border-orange-500/30'
                        : 'bg-blue-500/10 text-blue-300 border-blue-500/30'
                    }`}>
                      {item.exchange || item.market} · {item.currency}
                    </span>
                    {item.index_tags && item.index_tags.slice(0, 2).map((t) => (
                      <span key={t} className="hidden md:inline-block text-[9px] font-mono px-1 rounded bg-[#1a2233] text-slate-400">
                        {t}
                      </span>
                    ))}
                  </div>
                  <div className="text-[11px] text-slate-400 truncate" title={item.company_name}>{item.company_name}</div>
                </div>
                <div className="text-right shrink-0 font-mono text-[10px] text-slate-500">
                  <div>{item.cik_or_isin || item.sector || ''}</div>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Desktop Quick Actions */}
      <div className="hidden md:flex items-center gap-2 shrink-0">
        {!isPro ? (
          <button
            type="button"
            onClick={openLoginModal}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-mono font-bold text-slate-950 bg-amber-500 hover:bg-amber-400 rounded-md transition-colors whitespace-nowrap"
            title="Sign in as Pro owner for full screeners & DCF access"
          >
            <Lock className="w-3 h-3" />
            <span>Sign in for full access</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={() => logout()}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-mono text-amber-300 hover:text-white bg-[#131926] hover:bg-[#1c263b] border border-amber-500/35 rounded-md transition-colors whitespace-nowrap"
            title={email ? `Signed in as ${email} — click to sign out` : 'Sign out'}
          >
            <LogOut className="w-3 h-3" />
            <span>Sign out</span>
          </button>
        )}
        {ZoomControl}
        <button
          type="button"
          onClick={() => setShareOpen(true)}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-mono text-blue-300 hover:text-white bg-[#131926] hover:bg-[#1c263b] border border-[#243049] rounded-md transition-colors"
          title="Share Finding Alpha"
        >
          <Share2 className="w-3.5 h-3.5" />
          <span>Share</span>
        </button>
        {onRefresh && (
          <button
            onClick={onRefresh}
            disabled={isRefreshing}
            className="p-1.5 text-slate-400 hover:text-slate-100 hover:bg-[#161f30] rounded transition-colors"
            title="Refresh Market Data"
          >
            <RefreshCw className={`w-4 h-4 ${isRefreshing ? 'animate-spin text-blue-400' : ''}`} />
          </button>
        )}
        <div className="flex items-center gap-1.5 text-[11px] font-mono text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2 py-1 rounded">
          <Globe className="w-3 h-3" />
          <span>US + INDIA LIVE</span>
        </div>
      </div>

      <ShareModal isOpen={shareOpen} onClose={() => setShareOpen(false)} />
    </header>
  );
};
