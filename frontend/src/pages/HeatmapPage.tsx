import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { StockQuote } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { Flame, RefreshCw, ZoomIn } from 'lucide-react';

export const HeatmapPage: React.FC = () => {
  const [stocks, setStocks] = useState<StockQuote[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedSector, setSelectedSector] = useState<string>('All');
  const [lastUpdated, setLastUpdated] = useState<string>('');
  const navigate = useNavigate();

  const loadData = async () => {
    setLoading(true);
    try {
      const data = await api.getScreenerResults({ preset: 'sp500_top', limit: 60 });
      setStocks(data);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      console.error('Failed to load heatmap data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  // Group by sector
  const sectors = ['All', ...Array.from(new Set(stocks.map((s) => s.sector).filter(Boolean)))];

  const filteredStocks =
    selectedSector === 'All' ? stocks : stocks.filter((s) => s.sector === selectedSector);

  const getHeatColor = (changePct: any) => {
    const val = parseFloat(String(changePct || '0').replace('%', ''));
    if (isNaN(val)) return 'bg-slate-800 text-slate-300';
    if (val >= 3) return 'bg-emerald-600 text-white';
    if (val >= 1.5) return 'bg-emerald-700 text-white';
    if (val > 0) return 'bg-emerald-800/90 text-emerald-100';
    if (val === 0) return 'bg-slate-800 text-slate-300';
    if (val <= -3) return 'bg-rose-600 text-white';
    if (val <= -1.5) return 'bg-rose-700 text-white';
    return 'bg-rose-800/90 text-rose-100';
  };

  return (
    <div className="p-4 sm:p-6 space-y-5 max-w-7xl mx-auto overflow-x-clip">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <Flame className="w-5 h-5 text-amber-500" />
            Market Heatmap
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Performance treemap organized by market capitalization and sector performance
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status="DELAYED" timestamp={lastUpdated} />
          <button
            onClick={loadData}
            disabled={loading}
            className="flex items-center gap-1.5 text-xs font-mono bg-[#161f30] hover:bg-[#202c44] text-slate-300 px-3 py-1.5 rounded border border-[#263550] transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            REFRESH
          </button>
        </div>
      </div>

      {/* Sector filter tabs */}
      <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs">
        {sectors.map((sec) => (
          <button
            key={sec as string}
            onClick={() => setSelectedSector(sec as string)}
            className={`px-3 py-1 rounded transition-colors border ${
              selectedSector === sec
                ? 'bg-blue-600 text-white border-blue-500 font-semibold'
                : 'bg-[#121724] text-slate-400 border-[#1f293d] hover:bg-[#1a2234] hover:text-slate-200'
            }`}
          >
            {sec as string}
          </button>
        ))}
      </div>

      {/* Heatmap Grid */}
      {loading ? (
        <div className="h-96 flex items-center justify-center bg-[#111622] rounded-lg border border-[#1f293d] text-slate-500 font-mono text-xs">
          Loading market map...
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2.5">
          {filteredStocks.map((stock) => {
            const heatClass = getHeatColor(stock.change_pct);
            const mktCap = stock.market_cap ? Number(stock.market_cap) : 0;
            const isMega = mktCap > 500e9;

            return (
              <div
                key={stock.ticker}
                onClick={() => navigate(`/stock/${stock.ticker}`)}
                className={`${heatClass} ${
                  isMega ? 'col-span-2 row-span-2 p-4' : 'p-3'
                } rounded-lg border border-black/20 hover:scale-[1.02] hover:shadow-xl transition-all cursor-pointer flex flex-col justify-between`}
              >
                <div className="flex items-start justify-between gap-2 min-w-0">
                  <div className="min-w-0 flex-1">
                    <span className={`font-mono font-bold tracking-wider ${isMega ? 'text-lg' : 'text-sm'}`}>
                      {stock.ticker}
                    </span>
                    <div className="text-[10px] opacity-80 font-sans truncate" title={stock.company || ''}>
                      {stock.company || ''}
                    </div>
                  </div>
                  <span className="text-[10px] font-mono opacity-70 border border-white/20 px-1 rounded shrink-0">
                    {stock.sector?.split(' ')[0] || ''}
                  </span>
                </div>

                <div className="mt-3 flex items-baseline justify-between font-mono">
                  <span className={`font-semibold ${isMega ? 'text-base' : 'text-xs'}`}>
                    ${stock.price ? Number(stock.price).toFixed(2) : '--'}
                  </span>
                  <span className={`font-bold ${isMega ? 'text-sm' : 'text-xs'}`}>
                    {stock.change_pct ? `${stock.change_pct}%` : '--'}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
