import React, { useEffect, useState } from 'react';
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
  RefreshCw 
} from 'lucide-react';

export const WatchlistPage: React.FC = () => {
  const [watchlists, setWatchlists] = useState<Watchlist[]>([]);
  const [activeWlId, setActiveWlId] = useState<number | null>(null);
  const [items, setItems] = useState<StockQuote[]>([]);
  const [loading, setLoading] = useState(false);
  const [newTicker, setNewTicker] = useState('');
  const [newWlName, setNewWlName] = useState('');
  const [isCreatingWl, setIsCreatingWl] = useState(false);
  const [editingWlId, setEditingWlId] = useState<number | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [lastUpdated, setLastUpdated] = useState<string>('');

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

  const handleAddTicker = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTicker.trim() || !activeWlId) return;
    try {
      await api.addToWatchlist(activeWlId, newTicker.trim().toUpperCase());
      setNewTicker('');
      loadItems(activeWlId);
    } catch (err) {
      console.error(err);
    }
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

        {/* Add Ticker input */}
        <form onSubmit={handleAddTicker} className="flex items-center gap-1.5">
          <input
            type="text"
            placeholder="Add ticker (e.g. AMD)..."
            value={newTicker}
            onChange={(e) => setNewTicker(e.target.value)}
            className="bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 font-mono focus:outline-none focus:border-blue-500 uppercase placeholder:normal-case"
          />
          <button
            type="submit"
            className="px-3 py-1 bg-blue-600 hover:bg-blue-500 text-white rounded text-xs font-mono font-medium transition-colors"
          >
            + ADD
          </button>
        </form>
      </div>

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
                      <div className="font-bold text-sm text-slate-100">${stock.price ? Number(stock.price).toFixed(2) : '--'}</div>
                      <div className={`text-[11px] font-semibold ${isUp ? 'text-emerald-400' : isDown ? 'text-rose-400' : 'text-slate-400'}`}>
                        {stock.change_pct ? `${stock.change_pct}%` : '--'}
                      </div>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-x-3 gap-y-1.5 text-[10px] pt-2 border-t border-[#161f30]">
                    <div><span className="text-slate-500 block">P/E</span><span className="text-slate-200">{stock.pe || '--'}</span></div>
                    <div><span className="text-slate-500 block">ROE</span><span className="text-slate-200">{stock.roe ? `${stock.roe}%` : '--'}</span></div>
                    <div><span className="text-slate-500 block">RSI(14)</span><span className="text-slate-200">{stock.rsi_14 || '--'}</span></div>
                  </div>
                  <div className="flex items-center justify-between pt-1.5 border-t border-[#161f30] text-[10px]">
                    <span className="text-slate-400">52W Range: <strong className="text-slate-200">{stock.w52_high || '--'}</strong></span>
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
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-[#0c101a] border-b border-[#1f293d] text-slate-400 uppercase text-[10px] tracking-wider">
              <tr>
                <th className="py-2.5 px-3">Ticker</th>
                <th className="py-2.5 px-3">Company</th>
                <th className="py-2.5 px-3 text-right">Price</th>
                <th className="py-2.5 px-3 text-right">Change</th>
                <th className="py-2.5 px-3 text-right">P/E</th>
                <th className="py-2.5 px-3 text-right">ROE</th>
                <th className="py-2.5 px-3 text-right">RSI(14)</th>
                <th className="py-2.5 px-3 text-right">52W Range</th>
                <th className="py-2.5 px-3 text-center">Remove</th>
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
                      <td className="py-2.5 px-3 font-bold text-blue-400 group-hover:underline flex items-center gap-1">
                        {stock.ticker}
                        <ExternalLink className="w-3 h-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                      </td>
                      <td className="py-2.5 px-3 text-slate-300 max-w-[160px] truncate">{stock.company || '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-100 font-semibold">
                        ${stock.price ? Number(stock.price).toFixed(2) : '--'}
                      </td>
                      <td
                        className={`py-2.5 px-3 text-right font-semibold ${
                          isUp ? 'text-emerald-400' : isDown ? 'text-rose-400' : 'text-slate-400'
                        }`}
                      >
                        {stock.change_pct ? `${stock.change_pct}%` : '--'}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300">{stock.pe || '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-300">{stock.roe ? `${stock.roe}%` : '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-300">{stock.rsi_14 || '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-400 text-[11px]">{stock.w52_high || '--'}</td>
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
