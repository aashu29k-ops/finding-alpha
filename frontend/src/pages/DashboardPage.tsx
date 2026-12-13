import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { MarketIndex, SectorPerf } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { 
  TrendingUp, 
  TrendingDown, 
  Minus, 
  Layers, 
  Flame, 
  ArrowRight,
  Activity,
  Globe,
  BarChart2
} from 'lucide-react';

export const DashboardPage: React.FC = () => {
  const [indices, setIndices] = useState<MarketIndex[]>([]);
  const [sectors, setSectors] = useState<SectorPerf[]>([]);
  const [macroBuffett, setMacroBuffett] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<string>('');
  const navigate = useNavigate();

  const loadData = async () => {
    try {
      setLoading(true);
      const [idxData, secData] = await Promise.all([
        api.getMarketOverview(),
        api.getSectors(),
      ]);
      setIndices(idxData);
      setSectors(secData);
      setLastUpdated(new Date().toISOString());
      api.getMacroBuffettIndicator().then(setMacroBuffett).catch(() => {});
    } catch (err) {
      console.error('Failed to load market data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 60000); // 1 min refresh
    return () => clearInterval(interval);
  }, []);

  const formatPrice = (val: number | null) => {
    if (val === null || val === undefined) return '--';
    return val >= 1000 ? val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : val.toFixed(2);
  };

  const formatPct = (val: number | null) => {
    if (val === null || val === undefined) return '--';
    const sign = val > 0 ? '+' : '';
    return `${sign}${val.toFixed(2)}%`;
  };

  return (
    <div className="p-4 sm:p-6 space-y-6 max-w-7xl mx-auto">
      {/* Top Banner & Status */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            Market Intelligence Overview
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Real-time equity indices, fixed income benchmarks, commodities & sector rotation
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status="DELAYED" timestamp={lastUpdated} />
          <button
            onClick={loadData}
            className="text-xs font-mono bg-[#161f30] hover:bg-[#202c44] text-slate-300 px-2.5 py-1 rounded border border-[#263550] transition-colors"
          >
            REFRESH
          </button>
        </div>
      </div>

      {/* Macro Buffett Indicator Banner */}
      {macroBuffett && macroBuffett.ratio_pct !== null && (
        <section className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="text-[10px] font-mono uppercase tracking-wider text-amber-400 font-bold">
                  MACRO BUFFETT INDICATOR (US MARKET CAP / GDP)
                </span>
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#161f30] text-slate-400 border border-[#243049]">
                  {macroBuffett.market_cap_source} ÷ {macroBuffett.gdp_source}
                </span>
              </div>
              <div className="flex flex-wrap items-baseline gap-3 font-mono">
                <span className="text-2xl font-black text-white">{macroBuffett.ratio_pct}%</span>
                <span
                  className={`text-xs font-bold px-2 py-0.5 rounded border ${
                    macroBuffett.ratio_pct >= 145
                      ? 'bg-rose-500/10 text-rose-400 border-rose-500/30'
                      : macroBuffett.ratio_pct >= 115
                      ? 'bg-amber-500/10 text-amber-400 border-amber-500/30'
                      : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                  }`}
                >
                  {macroBuffett.regime}
                </span>
                <span className="text-xs text-slate-400">
                  Wilshire 5000: <strong className="text-slate-200">${macroBuffett.wilshire_5000_trillions}T</strong> · US GDP ({macroBuffett.gdp_date}): <strong className="text-slate-200">${macroBuffett.us_gdp_trillions}T</strong>
                </span>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <div className="w-48 hidden sm:block">
                <div className="flex justify-between text-[9px] font-mono text-slate-500 mb-1">
                  <span>80%</span>
                  <span>Mean 115%</span>
                  <span>220%+</span>
                </div>
                <div className="h-2 bg-[#0a0d14] rounded-full overflow-hidden border border-[#1f293d] relative">
                  <div
                    className={`h-full rounded-full ${
                      macroBuffett.ratio_pct >= 145
                        ? 'bg-rose-500'
                        : macroBuffett.ratio_pct >= 115
                        ? 'bg-amber-500'
                        : 'bg-emerald-500'
                    }`}
                    style={{ width: `${Math.min(100, Math.max(10, (macroBuffett.ratio_pct / 240) * 100))}%` }}
                  />
                </div>
              </div>
              <button
                onClick={() => navigate('/buffet')}
                className="text-xs font-mono px-3 py-1.5 bg-amber-600/20 hover:bg-amber-600/30 text-amber-300 border border-amber-500/30 rounded transition-colors whitespace-nowrap"
              >
                SEC Buffett Screen →
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Primary Market Indices Grid */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-xs font-mono uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5">
            <Globe className="w-3.5 h-3.5 text-blue-400" />
            Global Benchmarks & Macro Assets
          </h2>
          <span className="text-[11px] font-mono text-slate-500">15 ASSETS TRACKED</span>
        </div>

        {loading && indices.length === 0 ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {Array.from({ length: 10 }).map((_, i) => (
              <div key={i} className="h-20 bg-[#111622] border border-[#1f293d] rounded-lg animate-pulse" />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {indices.map((item) => {
              const isUp = (item.change_pct || 0) > 0;
              const isDown = (item.change_pct || 0) < 0;

              return (
                <div
                  key={item.symbol}
                  className="bg-[#111622] hover:bg-[#141b2b] border border-[#1f293d] hover:border-blue-500/40 p-3 rounded-lg transition-all"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-200">{item.name}</span>
                    {isUp ? (
                      <TrendingUp className="w-3.5 h-3.5 text-emerald-400" />
                    ) : isDown ? (
                      <TrendingDown className="w-3.5 h-3.5 text-rose-500" />
                    ) : (
                      <Minus className="w-3.5 h-3.5 text-slate-500" />
                    )}
                  </div>
                  <div className="mt-2 flex items-baseline justify-between font-mono">
                    <span className="text-sm font-bold text-slate-100">{formatPrice(item.price)}</span>
                    <span
                      className={`text-xs font-medium px-1.5 py-0.5 rounded ${
                        isUp
                          ? 'bg-emerald-500/10 text-emerald-400'
                          : isDown
                          ? 'bg-rose-500/10 text-rose-400'
                          : 'bg-slate-700/20 text-slate-400'
                      }`}
                    >
                      {formatPct(item.change_pct)}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[10px] text-slate-500 font-mono">
                    <span>{item.symbol} · {(item as any).period || '1D'}{(item as any).as_of_date ? ` (${(item as any).as_of_date})` : ''}</span>
                    <span>{item.change !== null ? (item.change > 0 ? `+${item.change.toFixed(2)}` : item.change.toFixed(2)) : ''}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Sector Performance Rotation */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-[#111622] border border-[#1f293d] rounded-lg p-4">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-xs font-mono uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5">
                <BarChart2 className="w-3.5 h-3.5 text-blue-400" />
                S&P 500 Sector Performance Heat Bar
              </h2>
              <span className="text-[11px] text-slate-500 font-mono">Ranked by daily price change percentage</span>
            </div>
            <button
              onClick={() => navigate('/heatmap')}
              className="text-xs text-blue-400 hover:text-blue-300 font-mono flex items-center gap-1 hover:underline"
            >
              Open Heatmap <ArrowRight className="w-3 h-3" />
            </button>
          </div>

          <div className="space-y-2.5">
            {sectors.map((sec) => {
              const pct = sec.change_pct || 0;
              const isUp = pct >= 0;
              const barWidth = Math.min(Math.abs(pct) * 15, 100);

              return (
                <div
                  key={sec.etf}
                  onClick={() => navigate(`/screener?sector=${encodeURIComponent(sec.sector)}`)}
                  className="flex items-center gap-3 text-xs group cursor-pointer hover:bg-[#151c2c] p-1.5 rounded transition-colors"
                >
                  <div className="w-28 sm:w-36 font-medium text-slate-300 truncate group-hover:text-blue-400">
                    {sec.sector}
                  </div>
                  <span className="w-12 text-[11px] font-mono text-slate-500">{sec.etf}</span>
                  <div className="flex-1 h-3 bg-[#0a0d14] rounded-full overflow-hidden flex items-center relative border border-[#1f293d]">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${
                        isUp ? 'bg-emerald-500' : 'bg-rose-500'
                      }`}
                      style={{ width: `${Math.max(barWidth, 3)}%` }}
                    />
                  </div>
                  <span
                    className={`w-16 text-right font-mono font-semibold ${
                      isUp ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {formatPct(sec.change_pct)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Quick Launch & Research Shortcuts */}
        <div className="space-y-4">
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
            <h2 className="text-xs font-mono uppercase tracking-wider text-slate-400 font-semibold mb-3 flex items-center gap-1.5">
              <Activity className="w-3.5 h-3.5 text-emerald-400" />
              Terminal Quick Launch
            </h2>
            <div className="space-y-2">
              <button
                onClick={() => navigate('/screener')}
                className="w-full text-left p-2.5 bg-[#151c2c] hover:bg-[#1b253b] border border-[#202b40] rounded flex items-center justify-between text-xs transition-colors"
              >
                <div>
                  <div className="font-semibold text-slate-200">High Growth Screener</div>
                  <div className="text-[10px] text-slate-400 font-mono">PE &lt; 35 • ROE &gt; 15% • Tech & Growth</div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400" />
              </button>

              <button
                onClick={() => navigate('/options')}
                className="w-full text-left p-2.5 bg-[#151c2c] hover:bg-[#1b253b] border border-[#202b40] rounded flex items-center justify-between text-xs transition-colors"
              >
                <div>
                  <div className="font-semibold text-slate-200">Gamma Exposure (GEX)</div>
                  <div className="text-[10px] text-slate-400 font-mono">Call/Put Walls & Net Gamma Profile</div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400" />
              </button>

              <button
                onClick={() => navigate('/heatmap')}
                className="w-full text-left p-2.5 bg-[#151c2c] hover:bg-[#1b253b] border border-[#202b40] rounded flex items-center justify-between text-xs transition-colors"
              >
                <div>
                  <div className="font-semibold text-slate-200">S&P 500 Market Heatmap</div>
                  <div className="text-[10px] text-slate-400 font-mono">Market Cap Weighted Treemap</div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400" />
              </button>

              <button
                onClick={() => navigate('/news')}
                className="w-full text-left p-2.5 bg-[#151c2c] hover:bg-[#1b253b] border border-[#202b40] rounded flex items-center justify-between text-xs transition-colors"
              >
                <div>
                  <div className="font-semibold text-slate-200">Breaking Financial Wire</div>
                  <div className="text-[10px] text-slate-400 font-mono">WSJ, Bloomberg, CNBC, Reuters Live Feeds</div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400" />
              </button>
            </div>
          </div>

          {/* Popular Mega-caps jump */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
            <h3 className="text-xs font-mono uppercase tracking-wider text-slate-400 font-semibold mb-2">
              Popular Equities
            </h3>
            <div className="flex flex-wrap gap-1.5 font-mono">
              {['AAPL', 'NVDA', 'MSFT', 'AMZN', 'GOOGL', 'META', 'TSLA', 'AMD', 'PLTR', 'JPM', 'LLY'].map(
                (sym) => (
                  <button
                    key={sym}
                    onClick={() => navigate(`/stock/${sym}`)}
                    className="px-2 py-1 bg-[#161f30] hover:bg-blue-600 hover:text-white text-xs text-slate-300 rounded border border-[#263550] transition-colors"
                  >
                    {sym}
                  </button>
                )
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
};
