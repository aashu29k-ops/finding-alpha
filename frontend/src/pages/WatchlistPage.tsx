import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { Watchlist, StockQuote } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { 
  Bookmark, 
  Plus, 
  Trash2, 
  Edit2, 
  Check, 
  ExternalLink, 
  TrendingUp, 
  TrendingDown,
  RefreshCw,
  Search
} from 'lucide-react';

export const WatchlistPage: React.FC = () => {
  const [watchlists, setWatchlists] = useState<Watchlist[]>([]);
  const [activeWlId, setActiveWlId] = useState<number | null>(null);
  const [items, setItems] = useState<StockQuote[]>([]);
  const [loading, setLoading] = useState(false);
  const [newTicker, setNewTicker] = useState('');
  const [searchHits, setSearchHits] = useState<any[]>([]);
  const [searchOpen, setSearchOpen] = useState(false);
  const [newWlName, setNewWlName] = useState('');
  const [isCreatingWl, setIsCreatingWl] = useState(false);
  const [editingWlId, setEditingWlId] = useState<number | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [lastUpdated, setLastUpdated] = useState<string>('');
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const addBoxRef = useRef<HTMLDivElement | null>(null);

  const navigate = useNavigate();

  const loadWatchlists = async () => {
    try {
      const lists = await api.getWatchlists();
      setWatchlists(lists);
      if (lists.length > 0 && !activeWlId) {
        setActiveWlId(lists[0].id);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const loadItems = async (wlId: number) => {
    setLoading(true);
    try {
      const data = await api.getWatchlistItems(wlId);
      setItems(data);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadWatchlists();
  }, []);

  useEffect(() => {
    if (activeWlId) {
      loadItems(activeWlId);
    }
  }, [activeWlId]);

  useEffect(() => {
    const onOutside = (ev: MouseEvent) => {
      if (addBoxRef.current && !addBoxRef.current.contains(ev.target as Node)) {
        setSearchOpen(false);
      }
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, []);

  useEffect(() => {
    const q = newTicker.trim();
    if (!q) {
      setSearchHits([]);
      setSearchOpen(false);
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.searchTickers(q, 'ALL', undefined, 8);
        setSearchHits(Array.isArray(res) ? res : []);
        setSearchOpen(true);
      } catch {
        setSearchHits([]);
      }
    }, 180);
    return () => window.clearTimeout(timer);
  }, [newTicker]);

  const showToast = (msg: string) => {
    setToastMsg(msg);
    window.setTimeout(() => setToastMsg(null), 2800);
  };

  const getCurSym = (stock: StockQuote) => {
    const cur = String(stock.currency || '').toUpperCase();
    const tk = String(stock.ticker || '').toUpperCase();
    return cur === 'INR' || tk.endsWith('.NS') || tk.endsWith('.BO') ? '₹' : '$';
  };

  const fmtRatio = (v: any, decimals = 2, suffix = '') => {
    if (v === null || v === undefined || v === '' || Number.isNaN(Number(v))) return '--';
    return `${Number(v).toFixed(decimals)}${suffix}`;
  };

  const fmtRange = (stock: StockQuote) => {
    const sym = getCurSym(stock);
    const hi = stock.w52_high;
    const lo = (stock as any).w52_low;
    if (lo != null && hi != null && !Number.isNaN(Number(lo)) && !Number.isNaN(Number(hi))) {
      return `${sym}${Number(lo).toFixed(2)} – ${sym}${Number(hi).toFixed(2)}`;
    }
    if (hi != null && !Number.isNaN(Number(hi))) return `H ${sym}${Number(hi).toFixed(2)}`;
    return '--';
  };

  const handleCreateWatchlist = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWlName.trim()) return;
    try {
      const created = await api.createWatchlist(newWlName.trim());
      setWatchlists([...watchlists, created]);
      setActiveWlId(created.id);
      setNewWlName('');
      setIsCreatingWl(false);
    } catch (err) {
      console.error(err);
    }
  };

  const handleDeleteWatchlist = async (id: number) => {
    if (!confirm('Are you sure you want to delete this watchlist?')) return;
    try {
      await api.deleteWatchlist(id);
      const remaining = watchlists.filter((w) => w.id !== id);
      setWatchlists(remaining);
      if (activeWlId === id) {
        setActiveWlId(remaining.length > 0 ? remaining[0].id : null);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleRename = async (id: number) => {
    if (!renameValue.trim()) return;
    try {
      await api.renameWatchlist(id, renameValue.trim());
      setWatchlists(watchlists.map((w) => (w.id === id ? { ...w, name: renameValue.trim() } : w)));
      setEditingWlId(null);
    } catch (err) {
      console.error(err);
    }
  };

  const addSymbolToActive = async (symRaw: string) => {
    const sym = symRaw.trim().toUpperCase();
    if (!sym || !activeWlId) return;
    try {
      const res = await api.addToWatchlist(activeWlId, sym);
      const addedSym = res?.ticker || sym;
      setNewTicker('');
      setSearchHits([]);
      setSearchOpen(false);
      if (res?.status === 'already_exists') {
        showToast(`${addedSym} is already in this watchlist`);
      } else {
        showToast(`Added ${addedSym} — live quote & ratios loaded`);
      }
      await loadItems(activeWlId);
    } catch (err: any) {
      console.error(err);
      showToast(err?.message || `Failed to add ${sym}`);
    }
  };

  const handleAddTicker = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTicker.trim() || !activeWlId) return;
    const exactMatch = searchHits.find((h) => String(h.symbol || '').toUpperCase() === newTicker.trim().toUpperCase());
    await addSymbolToActive(exactMatch ? exactMatch.symbol : newTicker);
  };

  const handleRemoveTicker = async (ticker: string) => {
    if (!activeWlId) return;
    try {
      await api.removeFromWatchlist(activeWlId, ticker);
      setItems(items.filter((i) => i.ticker !== ticker));
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="p-3.5 sm:p-6 space-y-6 max-w-7xl mx-auto overflow-x-clip">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <Bookmark className="w-5 h-5 text-blue-400" />
            Watchlists & Portfolios
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Organize equities into tailored lists and monitor real-time fundamental & technical metrics
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status="DELAYED" timestamp={lastUpdated} />
          {activeWlId && (
            <button
              onClick={() => loadItems(activeWlId)}
              disabled={loading}
              className="flex items-center gap-1.5 text-xs font-mono bg-[#161f30] hover:bg-[#202c44] text-slate-300 px-3 py-1.5 rounded border border-[#263550] transition-colors"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              REFRESH
            </button>
          )}
        </div>
      </div>

      {/* Watchlist Tabs Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#111622] p-3 rounded-lg border border-[#1f293d]">
        <div className="flex flex-wrap items-center gap-2">
          {watchlists.map((wl) => (
            <div key={wl.id} className="flex items-center">
              {editingWlId === wl.id ? (
                <div className="flex items-center gap-1">
                  <input
                    type="text"
                    value={renameValue}
                    onChange={(e) => setRenameValue(e.target.value)}
                    className="bg-[#161f30] border border-blue-500 rounded px-2 py-0.5 text-xs text-white font-mono"
                  />
                  <button
                    onClick={() => handleRename(wl.id)}
                    className="p-1 bg-blue-600 rounded text-white"
                  >
                    <Check className="w-3 h-3" />
                  </button>
                </div>
              ) : (
                <div
                  className={`flex items-center gap-2 px-3 py-1 rounded text-xs font-mono transition-colors border cursor-pointer ${
                    activeWlId === wl.id
                      ? 'bg-blue-600 text-white border-blue-500 font-semibold'
                      : 'bg-[#161f30] text-slate-400 border-[#23314a] hover:bg-[#1c273e]'
                  }`}
                  onClick={() => setActiveWlId(wl.id)}
                >
                  <span>{wl.name}</span>
                  {activeWlId === wl.id && (
                    <div className="flex items-center gap-1 ml-1" onClick={(e) => e.stopPropagation()}>
                      <button
                        onClick={() => {
                          setEditingWlId(wl.id);
                          setRenameValue(wl.name);
                        }}
                        className="hover:text-blue-200"
                        title="Rename"
                      >
                        <Edit2 className="w-3 h-3" />
                      </button>
                      <button
                        onClick={() => handleDeleteWatchlist(wl.id)}
                        className="hover:text-rose-300"
                        title="Delete"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}

          {isCreatingWl ? (
            <form onSubmit={handleCreateWatchlist} className="flex items-center gap-1">
              <input
                type="text"
                placeholder="List name..."
                value={newWlName}
                onChange={(e) => setNewWlName(e.target.value)}
                className="bg-[#161f30] border border-blue-500 rounded px-2 py-0.5 text-xs text-white font-mono focus:outline-none"
              />
              <button type="submit" className="px-2 py-0.5 bg-blue-600 rounded text-xs text-white">
                Add
              </button>
              <button
                type="button"
                onClick={() => setIsCreatingWl(false)}
                className="text-xs text-slate-400 px-1 hover:text-white"
              >
                Cancel
              </button>
            </form>
          ) : (
            <button
              onClick={() => setIsCreatingWl(true)}
              className="flex items-center gap-1 text-xs font-mono text-slate-400 hover:text-white px-2 py-1 rounded border border-dashed border-[#2b3a56] hover:border-blue-500 transition-colors"
            >
              <Plus className="w-3 h-3" />
              New List
            </button>
          )}
        </div>

        {/* Add Ticker input with Search Autocomplete */}
        <div ref={addBoxRef} className="relative w-full sm:w-auto">
          <form onSubmit={handleAddTicker} className="flex items-center gap-1.5">
            <div className="relative flex-1 sm:w-64">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search ticker or company (AAPL, TCS.NS)..."
                value={newTicker}
                onChange={(e) => setNewTicker(e.target.value)}
                onFocus={() => searchHits.length > 0 && setSearchOpen(true)}
                className="w-full bg-[#161f30] border border-[#243049] rounded pl-8 pr-2.5 py-1.5 text-xs text-slate-200 font-mono focus:outline-none focus:border-amber-500 placeholder:text-slate-500"
              />
            </div>
            <button
              type="submit"
              className="px-3 py-1.5 bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold rounded text-xs font-mono transition-colors shrink-0"
            >
              + ADD
            </button>
          </form>

          {searchOpen && searchHits.length > 0 && (
            <div className="absolute left-0 right-0 mt-1 bg-[#0e1422] border border-[#26344f] rounded-lg shadow-2xl z-50 max-h-64 overflow-y-auto divide-y divide-[#1a2234]">
              {searchHits.map((hit) => (
                <button
                  key={`${hit.market}-${hit.symbol}`}
                  type="button"
                  onClick={() => addSymbolToActive(hit.symbol)}
                  className="w-full px-3 py-2 text-left flex items-center justify-between gap-2 hover:bg-[#161f30] text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-mono font-bold text-amber-300">{hit.symbol}</div>
                    <div className="text-[11px] text-slate-300 truncate">{hit.company_name}</div>
                  </div>
                  <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-[#161f30] text-slate-400 border border-[#243049] shrink-0">
                    {hit.exchange || hit.market}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {toastMsg && (
        <div className="bg-emerald-950/50 border border-emerald-500/40 text-emerald-200 px-4 py-2 rounded-lg text-xs font-mono flex items-center gap-2">
          <Check className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>{toastMsg}</span>
        </div>
      )}

      {/* Watchlist Data (Mobile Stacked Cards + Desktop Table) */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg overflow-hidden shadow">
        <div className="md:hidden divide-y divide-[#1a2233] font-mono text-xs">
          {loading ? (
            <div className="text-center py-12 text-slate-500">Loading watchlist quotes...</div>
          ) : items.length === 0 ? (
            <div className="text-center py-12 text-slate-500 px-4">This watchlist is empty. Add a ticker above to start tracking.</div>
          ) : (
            items.map((stock) => {
              const chg = String(stock.change_pct || '0').replace('%', '');
              const chgNum = parseFloat(chg);
              const isUp = chgNum > 0;
              const isDown = chgNum < 0;
              return (
                <div
                  key={stock.ticker}
                  onClick={() => navigate(`/stock/${stock.ticker}`)}
                  className="p-3.5 space-y-2.5 hover:bg-[#161f30] transition-colors cursor-pointer"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-bold text-sm text-blue-400 flex items-center gap-1">
                        <span>{stock.ticker}</span>
                        <ExternalLink className="w-3 h-3 opacity-70" />
                      </div>
                      <div className="text-[11px] text-slate-300 truncate">{stock.company || '--'}</div>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="font-bold text-sm text-slate-100">
                        {stock.price != null ? `${getCurSym(stock)}${Number(stock.price).toFixed(2)}` : '--'}
                      </div>
                      <div className={`text-[11px] font-semibold ${isUp ? 'text-emerald-400' : isDown ? 'text-rose-400' : 'text-slate-400'}`}>
                        {stock.change_pct != null ? `${Number(stock.change_pct) > 0 ? '+' : ''}${Number(stock.change_pct).toFixed(2)}%` : '--'}
                      </div>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-x-3 gap-y-1.5 text-[10px] pt-2 border-t border-[#161f30]">
                    <div><span className="text-slate-500 block">P/E</span><span className="text-slate-200">{fmtRatio(stock.pe, 2)}</span></div>
                    <div><span className="text-slate-500 block">ROE</span><span className="text-slate-200">{fmtRatio(stock.roe, 1, '%')}</span></div>
                    <div><span className="text-slate-500 block">RSI(14)</span><span className="text-slate-200">{fmtRatio(stock.rsi_14, 1)}</span></div>
                  </div>
                  <div className="flex items-center justify-between pt-1.5 border-t border-[#161f30] text-[10px]">
                    <span className="text-slate-400">52W Range: <strong className="text-slate-200">{fmtRange(stock)}</strong></span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleRemoveTicker(stock.ticker);
                      }}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#161f30] text-rose-400 border border-[#243049]"
                    >
                      <Trash2 className="w-3 h-3" /> Remove
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
        <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-left text-xs font-mono tabular-nums">
            <thead className="bg-[#0c101a] border-b border-[#1f293d] text-slate-400 font-sans uppercase text-[10px] tracking-wider">
              <tr>
                <th className="py-2.5 px-3 text-left whitespace-nowrap">Ticker</th>
                <th className="py-2.5 px-3 text-left whitespace-nowrap">Company</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Price</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Change</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">P/E</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">ROE</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">RSI(14)</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">52W Range</th>
                <th className="py-2.5 px-3 text-center whitespace-nowrap">Remove</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1a2233]">
              {loading ? (
                <tr>
                  <td colSpan={9} className="text-center py-12 text-slate-500">
                    Loading watchlist quotes...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="text-center py-12 text-slate-500">
                    This watchlist is empty. Add a ticker above to start tracking.
                  </td>
                </tr>
              ) : (
                items.map((stock) => {
                  const chg = String(stock.change_pct || '0').replace('%', '');
                  const chgNum = parseFloat(chg);
                  const isUp = chgNum > 0;
                  const isDown = chgNum < 0;

                  return (
                    <tr
                      key={stock.ticker}
                      className="hover:bg-[#161f30] transition-colors cursor-pointer group"
                      onClick={() => navigate(`/stock/${stock.ticker}`)}
                    >
                      <td className="py-2.5 px-3 font-bold text-blue-400 group-hover:underline whitespace-nowrap">
                        <span className="inline-flex items-center gap-1">
                          {stock.ticker}
                          <ExternalLink className="w-3 h-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-slate-300 font-sans max-w-[180px] truncate" title={stock.company || '--'}>{stock.company || '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-100 font-semibold whitespace-nowrap">
                        {stock.price != null ? `${getCurSym(stock)}${Number(stock.price).toFixed(2)}` : '--'}
                      </td>
                      <td
                        className={`py-2.5 px-3 text-right font-semibold whitespace-nowrap ${
                          isUp ? 'text-emerald-400' : isDown ? 'text-rose-400' : 'text-slate-400'
                        }`}
                      >
                        {stock.change_pct != null ? `${Number(stock.change_pct) > 0 ? '+' : ''}${Number(stock.change_pct).toFixed(2)}%` : '--'}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300 whitespace-nowrap">{fmtRatio(stock.pe, 2)}</td>
                      <td className="py-2.5 px-3 text-right text-slate-300 whitespace-nowrap">{fmtRatio(stock.roe, 1, '%')}</td>
                      <td className="py-2.5 px-3 text-right text-slate-300 whitespace-nowrap">{fmtRatio(stock.rsi_14, 1)}</td>
                      <td className="py-2.5 px-3 text-right text-slate-400 text-[11px] whitespace-nowrap">{fmtRange(stock)}</td>
                      <td
                        className="py-2.5 px-3 text-center"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleRemoveTicker(stock.ticker);
                        }}
                      >
                        <button
                          className="p-1 hover:bg-rose-500/20 text-slate-500 hover:text-rose-400 rounded transition-colors"
                          title="Remove from list"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
