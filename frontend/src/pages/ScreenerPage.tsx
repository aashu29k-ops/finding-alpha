import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import { StockQuote } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { 
  Filter, 
  Download, 
  ArrowUpDown, 
  RotateCcw, 
  Plus, 
  Search,
  Check,
  ExternalLink
} from 'lucide-react';

export const ScreenerPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [stocks, setStocks] = useState<StockQuote[]>([]);
  const [loading, setLoading] = useState(false);
  const [preset, setPreset] = useState<string>('sp500_top');
  const [sector, setSector] = useState<string>(searchParams.get('sector') || '');
  const [minPe, setMinPe] = useState<string>('');
  const [maxPe, setMaxPe] = useState<string>('');
  const [minRoe, setMinRoe] = useState<string>('');
  const [minRsi, setMinRsi] = useState<string>('');
  const [maxRsi, setMaxRsi] = useState<string>('');
  const [sortBy, setSortBy] = useState<string>('market_cap');
  const [sortDir, setSortDir] = useState<string>('desc');
  const [lastUpdated, setLastUpdated] = useState<string>('');

  const [watchlists, setWatchlists] = useState<any[]>([]);
  const [selectedStockForWl, setSelectedStockForWl] = useState<string | null>(null);
  const [addedToast, setAddedToast] = useState<string | null>(null);

  const fetchScreener = async () => {
    setLoading(true);
    try {
      const params: Record<string, any> = {
        preset: sector ? undefined : preset,
        sector: sector || undefined,
        min_pe: minPe ? parseFloat(minPe) : undefined,
        max_pe: maxPe ? parseFloat(maxPe) : undefined,
        min_roe: minRoe ? parseFloat(minRoe) : undefined,
        min_rsi: minRsi ? parseFloat(minRsi) : undefined,
        max_rsi: maxRsi ? parseFloat(maxRsi) : undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        limit: 50,
      };
      const res = await api.getScreenerResults(params);
      setStocks(res);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      console.error('Failed to run screener', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchScreener();
    api.getWatchlists().then(setWatchlists).catch(() => {});
  }, [preset, sector, sortBy, sortDir]);

  const handleReset = () => {
    setSector('');
    setMinPe('');
    setMaxPe('');
    setMinRoe('');
    setMinRsi('');
    setMaxRsi('');
    setSortBy('market_cap');
    setSortDir('desc');
    setPreset('sp500_top');
  };

  const handleExportCSV = () => {
    if (stocks.length === 0) return;
    const headers = ['Ticker', 'Company', 'Sector', 'Price', 'Change %', 'Market Cap', 'P/E', 'Forward P/E', 'ROE', 'RSI'];
    const rows = stocks.map((s) => [
      s.ticker,
      `"${s.company || ''}"`,
      `"${s.sector || ''}"`,
      s.price || '',
      s.change_pct || '',
      s.market_cap || '',
      s.pe || '',
      s.forward_pe || '',
      s.roe || '',
      s.rsi_14 || '',
    ]);
    const csvContent = 'data:text/csv;charset=utf-8,' + [headers.join(','), ...rows.map((e) => e.join(','))].join('\n');
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `finding_alpha_screener_${new Date().toISOString().split('T')[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const handleAddToWatchlist = async (wlId: number, ticker: string) => {
    try {
      await api.addToWatchlist(wlId, ticker);
      setAddedToast(`Added ${ticker} to watchlist`);
      setSelectedStockForWl(null);
      setTimeout(() => setAddedToast(null), 3000);
    } catch (err) {
      console.error(err);
    }
  };

  const formatMarketCap = (val: any) => {
    if (!val) return '--';
    const num = Number(val);
    if (num >= 1e12) return `$${(num / 1e12).toFixed(2)}T`;
    if (num >= 1e9) return `$${(num / 1e9).toFixed(2)}B`;
    if (num >= 1e6) return `$${(num / 1e6).toFixed(2)}M`;
    return `$${num.toLocaleString()}`;
  };

  return (
    <div className="p-3.5 sm:p-6 space-y-5 max-w-7xl mx-auto overflow-x-clip">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <Filter className="w-5 h-5 text-blue-400" />
            Stock Screener Engine
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Quantitative multi-factor equity screening with real-time fundamental &amp; technical metrics
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status="DELAYED" timestamp={lastUpdated} />
          <button
            onClick={handleExportCSV}
            className="flex items-center gap-1.5 text-xs font-mono bg-[#161f30] hover:bg-[#202c44] text-slate-300 px-3 py-1.5 rounded border border-[#263550] transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            EXPORT CSV
          </button>
        </div>
      </div>

      {/* Preset Pills */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-mono text-slate-400 mr-1">PRESETS:</span>
        {[
          { id: 'sp500_top', label: 'S&P 500 Mega-Cap' },
          { id: 'tech', label: 'Semiconductors & Tech' },
          { id: 'growth', label: 'High Growth Momentum' },
          { id: 'dividend', label: 'Dividend Aristocrats' },
          { id: 'finance', label: 'Financials & Banks' },
          { id: 'health', label: 'Healthcare & Pharma' },
          { id: 'energy', label: 'Energy & Oil' },
        ].map((p) => (
          <button
            key={p.id}
            onClick={() => {
              setSector('');
              setPreset(p.id);
            }}
            className={`px-3 py-1 rounded text-xs font-mono transition-colors border ${
              preset === p.id && !sector
                ? 'bg-blue-600 text-white border-blue-500 font-medium'
                : 'bg-[#121724] text-slate-300 border-[#1f293d] hover:bg-[#1a2234]'
            }`}
          >
            {p.label}
          </button>
        ))}
      </div>

      {/* Filter Control Bar */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-4">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {/* Sector filter */}
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">SECTOR</label>
            <select
              value={sector}
              onChange={(e) => setSector(e.target.value)}
              className="w-full bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
            >
              <option value="">All Sectors</option>
              <option value="Technology">Technology</option>
              <option value="Health Care">Healthcare</option>
              <option value="Financials">Financials</option>
              <option value="Consumer Disc.">Consumer Disc.</option>
              <option value="Communication">Communication</option>
              <option value="Industrials">Industrials</option>
              <option value="Energy">Energy</option>
              <option value="Consumer Staples">Consumer Staples</option>
            </select>
          </div>

          {/* Min P/E */}
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">MIN P/E</label>
            <input
              type="number"
              placeholder="e.g. 5"
              value={minPe}
              onChange={(e) => setMinPe(e.target.value)}
              className="w-full bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
            />
          </div>

          {/* Max P/E */}
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">MAX P/E</label>
            <input
              type="number"
              placeholder="e.g. 35"
              value={maxPe}
              onChange={(e) => setMaxPe(e.target.value)}
              className="w-full bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
            />
          </div>

          {/* Min ROE */}
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">MIN ROE (%)</label>
            <input
              type="number"
              placeholder="e.g. 15"
              value={minRoe}
              onChange={(e) => setMinRoe(e.target.value)}
              className="w-full bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
            />
          </div>

          {/* RSI Min */}
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">MIN RSI(14)</label>
            <input
              type="number"
              placeholder="e.g. 30"
              value={minRsi}
              onChange={(e) => setMinRsi(e.target.value)}
              className="w-full bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
            />
          </div>

          {/* Sort By */}
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">SORT BY</label>
            <div className="flex gap-1">
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="flex-1 bg-[#161f30] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
              >
                <option value="market_cap">Market Cap</option>
                <option value="price">Price</option>
                <option value="pe">P/E</option>
                <option value="roe">ROE</option>
                <option value="rsi_14">RSI</option>
              </select>
              <button
                onClick={() => setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'))}
                className="px-2 bg-[#161f30] border border-[#243049] rounded text-slate-300 hover:text-white"
                title={`Sort ${sortDir === 'asc' ? 'Descending' : 'Ascending'}`}
              >
                <ArrowUpDown className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-[#1c2436]">
          <span className="text-xs font-mono text-slate-400">
            SHOWING <strong className="text-slate-100">{stocks.length}</strong> MATCHING STOCKS
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={handleReset}
              className="flex items-center gap-1 text-xs font-mono text-slate-400 hover:text-slate-200 px-2 py-1 rounded transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              RESET FILTERS
            </button>
            <button
              onClick={fetchScreener}
              disabled={loading}
              className="px-4 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded text-xs font-mono font-medium transition-colors"
            >
              {loading ? 'FILTERING...' : 'APPLY FILTERS'}
            </button>
          </div>
        </div>
      </div>

      {/* Toast */}
      {addedToast && (
        <div className="fixed top-16 right-6 z-50 bg-emerald-600 text-white px-4 py-2 rounded shadow-lg text-xs font-mono flex items-center gap-2">
          <Check className="w-4 h-4" />
          {addedToast}
        </div>
      )}

      {/* Stock Data (Mobile Stacked Cards + Desktop Table) */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg overflow-hidden shadow">
        <div className="md:hidden divide-y divide-[#1a2233] font-mono text-xs">
          {loading ? (
            <div className="text-center py-12 text-slate-500">Querying live market universe...</div>
          ) : stocks.length === 0 ? (
            <div className="text-center py-12 text-slate-500 px-4">No stocks match the given criteria. Try relaxing your filters.</div>
          ) : (
            stocks.map((stock) => {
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
                      <div className="flex items-center gap-1.5 font-bold text-sm text-blue-400">
                        <span>{stock.ticker}</span>
                        <ExternalLink className="w-3 h-3 opacity-70" />
                      </div>
                      <div className="text-[11px] text-slate-300 truncate">{stock.company || '--'}</div>
                      <div className="text-[10px] text-slate-500 truncate">{stock.sector || '--'}</div>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="font-bold text-sm text-slate-100">${stock.price ? Number(stock.price).toFixed(2) : '--'}</div>
                      <div className={`text-[11px] font-semibold ${isUp ? 'text-emerald-400' : isDown ? 'text-rose-400' : 'text-slate-400'}`}>
                        {stock.change_pct ? `${stock.change_pct}%` : '--'}
                      </div>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-x-3 gap-y-1.5 text-[10px] pt-2 border-t border-[#161f30]">
                    <div><span className="text-slate-500 block">MCap</span><span className="text-slate-200">{formatMarketCap(stock.market_cap)}</span></div>
                    <div><span className="text-slate-500 block">P/E · Fwd</span><span className="text-slate-200">{stock.pe || '--'} / {stock.forward_pe || '--'}</span></div>
                    <div><span className="text-slate-500 block">ROE · RSI</span><span className="text-slate-200">{stock.roe ? `${stock.roe}%` : '--'} · {stock.rsi_14 || '--'}</span></div>
                  </div>
                  <div className="flex items-center justify-between pt-1.5 border-t border-[#161f30] text-[10px]">
                    <span className="text-slate-400">52W High: <strong className="text-slate-200">{stock.w52_high || '--'}</strong></span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedStockForWl(stock.ticker);
                      }}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#161f30] text-blue-300 border border-[#243049]"
                    >
                      <Plus className="w-3 h-3" /> Watchlist
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
        <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-[#0c101a] border-b border-[#1f293d] text-slate-400 uppercase text-[10px] tracking-wider sticky top-0">
              <tr>
                <th className="py-2.5 px-3">Ticker</th>
                <th className="py-2.5 px-3">Company</th>
                <th className="py-2.5 px-3">Sector</th>
                <th className="py-2.5 px-3 text-right">Price</th>
                <th className="py-2.5 px-3 text-right">Change</th>
                <th className="py-2.5 px-3 text-right">Market Cap</th>
                <th className="py-2.5 px-3 text-right">P/E</th>
                <th className="py-2.5 px-3 text-right">Fwd P/E</th>
                <th className="py-2.5 px-3 text-right">ROE</th>
                <th className="py-2.5 px-3 text-right">RSI(14)</th>
                <th className="py-2.5 px-3 text-right">52W High</th>
                <th className="py-2.5 px-3 text-center">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1a2233]">
              {loading ? (
                <tr>
                  <td colSpan={12} className="text-center py-12 text-slate-500 font-mono">
                    Querying live market universe...
                  </td>
                </tr>
              ) : stocks.length === 0 ? (
                <tr>
                  <td colSpan={12} className="text-center py-12 text-slate-500 font-mono">
                    No stocks match the given criteria. Try relaxing your filters.
                  </td>
                </tr>
              ) : (
                stocks.map((stock) => {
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
                      <td className="py-2.5 px-3 text-slate-300 max-w-[140px] truncate">{stock.company || '--'}</td>
                      <td className="py-2.5 px-3 text-slate-400 max-w-[120px] truncate">{stock.sector || '--'}</td>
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
                      <td className="py-2.5 px-3 text-right text-slate-300">{formatMarketCap(stock.market_cap)}</td>
                      <td className="py-2.5 px-3 text-right text-slate-300">{stock.pe || '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-300">{stock.forward_pe || '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-300">{stock.roe ? `${stock.roe}%` : '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-300">{stock.rsi_14 || '--'}</td>
                      <td className="py-2.5 px-3 text-right text-slate-400 text-[11px]">{stock.w52_high || '--'}</td>
                      <td
                        className="py-2.5 px-3 text-center"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedStockForWl(stock.ticker);
                        }}
                      >
                        <button
                          className="p-1 hover:bg-blue-600/20 text-slate-400 hover:text-blue-400 rounded transition-colors"
                          title="Add to Watchlist"
                        >
                          <Plus className="w-3.5 h-3.5" />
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

      {/* Add to Watchlist Modal */}
      {selectedStockForWl && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-5 max-w-sm w-full space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-white">Add {selectedStockForWl} to Watchlist</h3>
              <button
                onClick={() => setSelectedStockForWl(null)}
                className="text-slate-400 hover:text-white text-xs font-mono"
              >
                CLOSE
              </button>
            </div>
            <p className="text-xs text-slate-400 font-mono">Select target watchlist:</p>
            <div className="space-y-1.5 max-h-48 overflow-y-auto">
              {watchlists.map((wl) => (
                <button
                  key={wl.id}
                  onClick={() => handleAddToWatchlist(wl.id, selectedStockForWl)}
                  className="w-full text-left px-3 py-2 bg-[#161f30] hover:bg-blue-600 hover:text-white rounded text-xs font-mono text-slate-200 transition-colors"
                >
                  {wl.name}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
