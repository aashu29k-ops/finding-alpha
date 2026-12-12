import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, RefreshCw, Globe } from 'lucide-react';
import { api } from '../services/api';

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
  const navigate = useNavigate();
  const boxRef = useRef<HTMLDivElement | null>(null);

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

  return (
    <header className="h-14 border-b border-[#1f293d] bg-[#0c101a] px-4 flex items-center justify-between sticky top-0 z-30">
      <div className="flex items-center gap-3">
        <button
          onClick={() => navigate('/')}
          className="flex items-center gap-2 group focus:outline-none"
        >
          <div className="w-8 h-8 rounded bg-gradient-to-tr from-blue-700 to-indigo-500 flex items-center justify-center font-bold text-white shadow-lg shadow-blue-500/20 group-hover:scale-105 transition-transform">
            α
          </div>
          <div className="flex flex-col text-left">
            <span className="font-bold tracking-tight text-sm text-slate-100 flex items-center gap-1.5">
              FINDING ALPHA
              <span className="text-[9px] font-mono px-1.5 py-0.2 bg-blue-500/20 text-blue-400 rounded border border-blue-500/30">PRO</span>
            </span>
            <span className="text-[10px] text-slate-400 font-mono leading-none">EQUITY RESEARCH TERMINAL</span>
          </div>
        </button>
      </div>

      {/* Global Multi-Market Search Bar (US SEC + India NSE/BSE) */}
      <div ref={boxRef} className="flex-1 max-w-lg mx-4 sm:mx-6 relative">
        <form onSubmit={handleSearch}>
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search US or India stocks (AAPL, MSFT, RELIANCE.NS, TCS, CIK)..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onFocus={() => hits.length > 0 && setOpen(true)}
              onKeyDown={handleKeyDown}
              className="w-full bg-[#131926] border border-[#243049] rounded-md pl-9 pr-14 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 font-mono transition-colors"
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
                className={`w-full px-3 py-2 text-left flex items-center justify-between gap-2 transition-colors ${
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
                  <div className="text-[11px] text-slate-400 truncate">{item.company_name}</div>
                </div>
                <div className="text-right shrink-0 font-mono text-[10px] text-slate-500">
                  <div>{item.cik_or_isin || item.sector || ''}</div>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Quick Actions */}
      <div className="flex items-center gap-2">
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
        <div className="hidden md:flex items-center gap-1.5 text-[11px] font-mono text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2 py-1 rounded">
          <Globe className="w-3 h-3" />
          <span>US + INDIA LIVE</span>
        </div>
      </div>
    </header>
  );
};
