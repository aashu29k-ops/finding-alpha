import React, { useEffect, useState, useMemo } from 'react';
import { api } from '../services/api';
import { OptionsData, StrikeGexItem } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { 
  Layers, 
  RefreshCw, 
  BarChart2, 
  TrendingUp, 
  TrendingDown, 
  ShieldAlert, 
  Compass, 
  ArrowUpRight, 
  ArrowDownRight,
  Sliders,
  Info
} from 'lucide-react';

const POPULAR_TICKERS = ['SPY', 'QQQ', 'NVDA', 'AAPL', 'TSLA', 'MSFT', 'AMZN', 'META', 'AMD', 'GOOGL'];

export const OptionsPage: React.FC = () => {
  const [ticker, setTicker] = useState('SPY');
  const [searchVal, setSearchVal] = useState('SPY');
  const [data, setData] = useState<OptionsData | null>(null);
  const [loading, setLoading] = useState(false);
  const [selectedExp, setSelectedExp] = useState<string>('all');
  const [strikeRange, setStrikeRange] = useState<'narrow' | 'medium' | 'wide' | 'all'>('medium');
  const [lastUpdated, setLastUpdated] = useState<string>('');
  const [activeStrikeHover, setActiveStrikeHover] = useState<StrikeGexItem | null>(null);

  const loadOptions = async (t: string, exp = 'all') => {
    setLoading(true);
    try {
      const res = await api.getOptionsChain(t, exp);
      setData(res);
      setSelectedExp(res.selected_expiration || exp);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      console.error('Failed to load options data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOptions(ticker, selectedExp);
  }, [ticker]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchVal.trim()) return;
    const t = searchVal.trim().toUpperCase();
    setTicker(t);
  };

  const handleExpChange = (exp: string) => {
    setSelectedExp(exp);
    loadOptions(ticker, exp);
  };

  const analytics = data?.analytics;
  const spotPrice = analytics?.current_price || 0;

  // Filter strikes for chart based on range selector
  const chartStrikes = useMemo(() => {
    if (!analytics?.gex_by_strike || analytics.gex_by_strike.length === 0) return [];
    if (strikeRange === 'all' || spotPrice <= 0) return analytics.gex_by_strike;

    const pctMap = {
      narrow: 0.10, // +/- 10%
      medium: 0.20, // +/- 20%
      wide: 0.35,   // +/- 35%
    };
    const pct = pctMap[strikeRange];
    const low = spotPrice * (1 - pct);
    const high = spotPrice * (1 + pct);

    const filtered = analytics.gex_by_strike.filter((s) => s.strike >= low && s.strike <= high);
    return filtered.length > 0 ? filtered : analytics.gex_by_strike.slice(0, 40);
  }, [analytics?.gex_by_strike, strikeRange, spotPrice]);

  const maxAbsGex = useMemo(() => {
    if (chartStrikes.length === 0) return 1;
    return Math.max(...chartStrikes.map((s) => Math.max(Math.abs(s.net_gex), s.call_gex, s.put_gex)), 0.1);
  }, [chartStrikes]);

  const formatLarge = (num: number | undefined) => {
    if (num === undefined || num === null) return '--';
    if (Math.abs(num) >= 1e9) return `${(num / 1e9).toFixed(2)}B`;
    if (Math.abs(num) >= 1e6) return `${(num / 1e6).toFixed(2)}M`;
    if (Math.abs(num) >= 1e3) return `${(num / 1e3).toFixed(1)}K`;
    return num.toLocaleString(undefined, { maximumFractionDigits: 2 });
  };

  const isNetLongGamma = (analytics?.net_gex || 0) >= 0;

  return (
    <div className="p-3.5 sm:p-6 space-y-6 max-w-7xl mx-auto overflow-x-clip">
      {/* Top Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <Layers className="w-5 h-5 text-indigo-400" />
            Advanced Option Flow & Positioning Dashboard
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Full options chain quantitative engine: Market Maker Net GEX, Call/Put Walls, and OI-Weighted Portfolio Greeks
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status="DELAYED" timestamp={lastUpdated} />
          <button
            onClick={() => loadOptions(ticker, selectedExp)}
            disabled={loading}
            className="flex items-center gap-1.5 text-xs font-mono bg-[#161f30] hover:bg-[#202c44] text-slate-300 px-3 py-1.5 rounded border border-[#263550] transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-blue-400' : ''}`} />
            REFRESH
          </button>
        </div>
      </div>

      {/* Control Bar: Ticker & Expiration Mode */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#111622] p-4 rounded-lg border border-[#1f293d]">
        <div className="flex flex-wrap items-center gap-2">
          <form onSubmit={handleSearch} className="flex items-center gap-1.5">
            <input
              type="text"
              placeholder="Ticker (e.g. SPY, NVDA)..."
              value={searchVal}
              onChange={(e) => setSearchVal(e.target.value)}
              className="w-36 bg-[#161f30] border border-[#243049] rounded px-3 py-1.5 text-xs text-white font-mono uppercase focus:outline-none focus:border-blue-500"
            />
            <button
              type="submit"
              className="px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded text-xs font-mono font-medium transition-colors"
            >
              ANALYZE
            </button>
          </form>

          {/* Popular Tickers Quick Jump */}
          <div className="hidden lg:flex items-center gap-1 font-mono text-xs ml-2">
            {POPULAR_TICKERS.map((t) => (
              <button
                key={t}
                onClick={() => {
                  setTicker(t);
                  setSearchVal(t);
                }}
                className={`px-2 py-1 rounded border transition-colors ${
                  ticker === t
                    ? 'bg-blue-600/30 text-blue-400 border-blue-500/50 font-bold'
                    : 'bg-[#161f30] text-slate-400 border-[#243049] hover:text-white'
                }`}
              >
                {t}
              </button>
            ))}
          </div>
        </div>

        {/* Expiration Mode Selector */}
        <div className="flex items-center gap-2 text-xs font-mono">
          <span className="text-slate-400 text-[11px]">EXPIRATION SCOPE:</span>
          <div className="flex items-center bg-[#161f30] border border-[#243049] rounded p-0.5">
            <button
              onClick={() => handleExpChange('all')}
              className={`px-2.5 py-1 rounded text-xs transition-colors ${
                selectedExp === 'all' || selectedExp === 'ALL'
                  ? 'bg-blue-600 text-white font-bold'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              All Active (Full Chain)
            </button>
            <select
              value={selectedExp === 'all' || selectedExp === 'ALL' ? '' : selectedExp}
              onChange={(e) => handleExpChange(e.target.value)}
              className="bg-transparent text-slate-200 px-2 py-1 text-xs focus:outline-none border-l border-[#243049]"
            >
              <option value="" disabled>Specific Expiry...</option>
              {data?.expirations?.map((exp) => (
                <option key={exp} value={exp} className="bg-[#111622] text-slate-200">
                  {exp}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Hero Positioning KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 font-mono min-w-0">
        {/* Metric 1: Net Gamma Exposure (Net GEX) */}
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 relative overflow-hidden min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-1.5 text-xs text-slate-400">
            <span className="uppercase tracking-wider font-sans font-semibold truncate">Market Maker Net GEX</span>
            <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold shrink-0 whitespace-nowrap ${
              isNetLongGamma ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400'
            }`}>
              {isNetLongGamma ? 'LONG GAMMA' : 'SHORT GAMMA'}
            </span>
          </div>

          <div className="mt-2 flex items-baseline gap-2">
            <span className={`text-2xl font-bold tracking-tight ${
              isNetLongGamma ? 'text-emerald-400' : 'text-rose-500'
            }`}>
              {analytics?.net_gex !== undefined ? (analytics.net_gex > 0 ? `+${formatLarge(analytics.net_gex)}` : formatLarge(analytics.net_gex)) : '--'}
            </span>
            <span className="text-xs text-slate-400">contracts</span>
          </div>

          <div className="mt-1 text-xs text-slate-300 font-medium">
            Dollar Value: {analytics?.net_dollar_gex ? `$${formatLarge(analytics.net_dollar_gex)}` : '--'}
          </div>

          <p className="text-[10px] text-slate-500 mt-2 leading-relaxed border-t border-[#1a2233] pt-2">
            {isNetLongGamma
              ? 'Market Makers are Long Gamma: buying dips and selling rips. Dampens realized volatility.'
              : 'Market Makers are Short Gamma: selling dips and buying breakouts. Expands realized volatility.'}
          </p>
        </div>

        {/* Metric 2: Call Wall */}
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 relative overflow-hidden min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-1.5 text-xs text-slate-400">
            <span className="uppercase tracking-wider font-sans font-semibold text-emerald-400 flex items-center gap-1 min-w-0 truncate">
              <ArrowUpRight className="w-3.5 h-3.5 shrink-0" />
              Call Wall Strike
            </span>
            <span className="text-[10px] bg-emerald-500/10 text-emerald-400 px-1.5 py-0.5 rounded border border-emerald-500/20 shrink-0 whitespace-nowrap">
              MAJOR RESISTANCE
            </span>
          </div>

          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-white">
              ${analytics?.call_wall ? analytics.call_wall.toFixed(2) : '--'}
            </span>
            {analytics?.call_wall && spotPrice > 0 && (
              <span className="text-xs text-slate-400">
                ({(((analytics.call_wall - spotPrice) / spotPrice) * 100).toFixed(1)}% from spot)
              </span>
            )}
          </div>

          <div className="mt-1 text-xs text-slate-300 font-medium">
            Peak Call GEX: {formatLarge(analytics?.call_wall_gex)}
          </div>

          <p className="text-[10px] text-slate-500 mt-2 leading-relaxed border-t border-[#1a2233] pt-2">
            Largest absolute Call Gamma concentration. Acts as a key overhead magnet and upside resistance ceiling.
          </p>
        </div>

        {/* Metric 3: Put Wall */}
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 relative overflow-hidden min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-1.5 text-xs text-slate-400">
            <span className="uppercase tracking-wider font-sans font-semibold text-rose-400 flex items-center gap-1 min-w-0 truncate">
              <ArrowDownRight className="w-3.5 h-3.5 shrink-0" />
              Put Wall Strike
            </span>
            <span className="text-[10px] bg-rose-500/10 text-rose-400 px-1.5 py-0.5 rounded border border-rose-500/20 shrink-0 whitespace-nowrap">
              MAJOR SUPPORT
            </span>
          </div>

          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-white">
              ${analytics?.put_wall ? analytics.put_wall.toFixed(2) : '--'}
            </span>
            {analytics?.put_wall && spotPrice > 0 && (
              <span className="text-xs text-slate-400">
                ({(((analytics.put_wall - spotPrice) / spotPrice) * 100).toFixed(1)}% from spot)
              </span>
            )}
          </div>

          <div className="mt-1 text-xs text-slate-300 font-medium">
            Peak Put GEX: {formatLarge(analytics?.put_wall_gex)}
          </div>

          <p className="text-[10px] text-slate-500 mt-2 leading-relaxed border-t border-[#1a2233] pt-2">
            Largest absolute Put Gamma concentration. Acts as key downside hedge support and dealer floor.
          </p>
        </div>

        {/* Metric 4: Portfolio Greeks Feed */}
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 relative overflow-hidden min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-1.5 text-xs text-slate-400">
            <span className="uppercase tracking-wider font-sans font-semibold text-indigo-400 truncate">Portfolio Greeks Feed</span>
            <span className="text-[10px] text-slate-500 shrink-0 whitespace-nowrap">OI-WEIGHTED</span>
          </div>

          <div className="mt-2.5 space-y-1.5 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Total Vega Exposure:</span>
              <span className="text-indigo-400 font-semibold">{formatLarge(analytics?.total_vega)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Total Theta Exposure:</span>
              <span className="text-rose-400 font-semibold">{formatLarge(analytics?.total_theta)}/day</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Put / Call OI Ratio:</span>
              <span className="text-slate-200 font-semibold">{analytics?.put_call_ratio ?? '--'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Reference Spot:</span>
              <span className="text-slate-100 font-bold">${spotPrice.toFixed(2)}</span>
            </div>
          </div>

          <p className="text-[10px] text-slate-500 mt-2 leading-relaxed border-t border-[#1a2233] pt-2">
            Aggregate outstanding sensitivity to 1% IV shift (Vega) and daily calendar time decay (Theta).
          </p>
        </div>
      </div>

      {/* VISUALIZATION: Net GEX by Strike Price Bar Chart */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-5 space-y-4 font-mono">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-3">
          <div>
            <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2">
              <BarChart2 className="w-4 h-4 text-blue-400" />
              Net Gamma Exposure (GEX) by Strike Price Profile
            </h2>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Net GEX = (Call Gamma &times; Call OI) &minus; (Put Gamma &times; Put OI)
            </p>
          </div>

          {/* Range zoom buttons */}
          <div className="flex items-center gap-1 text-xs">
            <span className="text-slate-500 text-[10px] mr-1 flex items-center gap-1">
              <Sliders className="w-3 h-3" />
              RANGE:
            </span>
            {(['narrow', 'medium', 'wide', 'all'] as const).map((r) => (
              <button
                key={r}
                onClick={() => setStrikeRange(r)}
                className={`px-2 py-0.5 rounded text-[11px] capitalize transition-colors ${
                  strikeRange === r
                    ? 'bg-blue-600 text-white font-bold'
                    : 'bg-[#161f30] text-slate-400 hover:text-white'
                }`}
              >
                {r === 'narrow' ? '±10%' : r === 'medium' ? '±20%' : r === 'wide' ? '±35%' : 'All'}
              </button>
            ))}
          </div>
        </div>

        {/* Legend */}
        <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-400">
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-emerald-500"></span>
            <span>Positive GEX (Call Dominant)</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-rose-500"></span>
            <span>Negative GEX (Put Dominant)</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-blue-400 ring-2 ring-blue-500/30"></span>
            <span>Current Spot Price (${spotPrice.toFixed(2)})</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="px-1.5 py-0.2 bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 rounded text-[9px] font-bold">
              CW
            </span>
            <span>Call Wall (${analytics?.call_wall})</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="px-1.5 py-0.2 bg-rose-500/20 text-rose-400 border border-rose-500/40 rounded text-[9px] font-bold">
              PW
            </span>
            <span>Put Wall (${analytics?.put_wall})</span>
          </div>
        </div>

        {/* Bar Chart Container */}
        {loading ? (
          <div className="h-64 flex items-center justify-center text-slate-500 text-xs">
            Computing quantitative Greeks across entire options chain...
          </div>
        ) : chartStrikes.length === 0 ? (
          <div className="h-64 flex items-center justify-center text-slate-500 text-xs">
            No options strikes found in this range.
          </div>
        ) : (
          <div className="relative pt-6 pb-2">
            {/* Center Zero Axis */}
            <div className="h-64 flex items-center gap-1 overflow-x-auto px-2 relative">
              <div className="absolute left-0 right-0 top-1/2 -translate-y-1/2 h-px bg-[#263550] z-0"></div>

              {chartStrikes.map((s) => {
                const isCallWall = analytics?.call_wall === s.strike;
                const isPutWall = analytics?.put_wall === s.strike;
                const isNearSpot = Math.abs(s.strike - spotPrice) <= (spotPrice * 0.008);
                const isPositive = s.net_gex >= 0;
                const heightPct = Math.min((Math.abs(s.net_gex) / maxAbsGex) * 90, 95);

                return (
                  <div
                    key={s.strike}
                    onMouseEnter={() => setActiveStrikeHover(s)}
                    onMouseLeave={() => setActiveStrikeHover(null)}
                    className="flex-1 min-w-[22px] max-w-[42px] h-full flex flex-col items-center relative group cursor-pointer z-10"
                  >
                    {/* Top half: Positive GEX */}
                    <div className="flex-1 w-full flex items-end justify-center pb-0.5">
                      {isPositive && (
                        <div
                          className={`w-full rounded-t transition-all duration-200 ${
                            isCallWall
                              ? 'bg-emerald-400 ring-2 ring-emerald-300 shadow-lg shadow-emerald-500/30'
                              : 'bg-emerald-500 group-hover:bg-emerald-400'
                          }`}
                          style={{ height: `${Math.max(heightPct, 4)}%` }}
                        />
                      )}
                    </div>

                    {/* Center strike label & markers */}
                    <div className="relative my-0.5 flex flex-col items-center">
                      {isCallWall && (
                        <span className="absolute -top-6 text-[8px] font-bold bg-emerald-500 text-slate-950 px-1 rounded shadow">
                          CW
                        </span>
                      )}
                      {isPutWall && (
                        <span className="absolute -bottom-6 text-[8px] font-bold bg-rose-500 text-white px-1 rounded shadow">
                          PW
                        </span>
                      )}
                      {isNearSpot && (
                        <span className="w-1.5 h-1.5 rounded-full bg-blue-400 ring-4 ring-blue-500/30"></span>
                      )}
                      <span className={`text-[9px] font-mono leading-none ${
                        isNearSpot
                          ? 'text-blue-400 font-bold'
                          : isCallWall
                          ? 'text-emerald-400 font-bold'
                          : isPutWall
                          ? 'text-rose-400 font-bold'
                          : 'text-slate-400 group-hover:text-white'
                      }`}>
                        {s.strike}
                      </span>
                    </div>

                    {/* Bottom half: Negative GEX */}
                    <div className="flex-1 w-full flex items-start justify-center pt-0.5">
                      {!isPositive && (
                        <div
                          className={`w-full rounded-b transition-all duration-200 ${
                            isPutWall
                              ? 'bg-rose-400 ring-2 ring-rose-300 shadow-lg shadow-rose-500/30'
                              : 'bg-rose-500 group-hover:bg-rose-400'
                          }`}
                          style={{ height: `${Math.max(heightPct, 4)}%` }}
                        />
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Hover details tooltip panel */}
            {activeStrikeHover && (
              <div className="mt-3 p-3 bg-[#0a0e17] border border-[#23314a] rounded flex flex-wrap items-center justify-between gap-4 text-xs">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-white text-sm">Strike: ${activeStrikeHover.strike}</span>
                  {activeStrikeHover.strike === analytics?.call_wall && (
                    <span className="px-1.5 py-0.5 bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 rounded text-[10px] font-bold">
                      CALL WALL
                    </span>
                  )}
                  {activeStrikeHover.strike === analytics?.put_wall && (
                    <span className="px-1.5 py-0.5 bg-rose-500/20 text-rose-400 border border-rose-500/30 rounded text-[10px] font-bold">
                      PUT WALL
                    </span>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-4 text-[11px]">
                  <div>
                    <span className="text-slate-400">Net GEX: </span>
                    <strong className={activeStrikeHover.net_gex >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                      {activeStrikeHover.net_gex > 0 ? `+${activeStrikeHover.net_gex.toFixed(2)}` : activeStrikeHover.net_gex.toFixed(2)}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-400">Call GEX: </span>
                    <strong className="text-emerald-400">{activeStrikeHover.call_gex.toFixed(2)}</strong>
                  </div>
                  <div>
                    <span className="text-slate-400">Put GEX: </span>
                    <strong className="text-rose-400">{activeStrikeHover.put_gex.toFixed(2)}</strong>
                  </div>
                  <div>
                    <span className="text-slate-400">Call OI: </span>
                    <span className="text-slate-200">{activeStrikeHover.call_oi.toLocaleString()}</span>
                  </div>
                  <div>
                    <span className="text-slate-400">Put OI: </span>
                    <span className="text-slate-200">{activeStrikeHover.put_oi.toLocaleString()}</span>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Comprehensive Strikes Positioning Table */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 font-mono text-xs overflow-hidden shadow">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-bold text-slate-200 text-xs flex items-center gap-1.5">
            Strike-Level Positioning Matrix (Gamma & Open Interest)
          </h3>
          <span className="text-[11px] text-slate-500">
            {chartStrikes.length} strikes shown &bull; Centered near spot
          </span>
        </div>

        <div className="md:hidden space-y-2 max-h-96 overflow-y-auto">
          {chartStrikes.map((s) => {
            const isCW = s.strike === analytics?.call_wall;
            const isPW = s.strike === analytics?.put_wall;
            const isNearSpot = Math.abs(s.strike - spotPrice) <= (spotPrice * 0.008);
            return (
              <div
                key={s.strike}
                className={`bg-[#0d1220] border rounded-md p-3 space-y-1.5 text-[10px] ${
                  isCW ? 'border-emerald-500/40' : isPW ? 'border-rose-500/40' : isNearSpot ? 'border-blue-500/40' : 'border-[#1f293d]'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-bold text-slate-100 text-xs">
                    <span>${s.strike.toFixed(2)}</span>
                    {isNearSpot && <span className="text-[9px] text-blue-400 font-normal">(SPOT)</span>}
                    {isCW && <span className="px-1 py-0.2 rounded bg-emerald-500/20 text-emerald-400 text-[8px] border border-emerald-500/30">CALL WALL</span>}
                    {isPW && <span className="px-1 py-0.2 rounded bg-rose-500/20 text-rose-400 text-[8px] border border-rose-500/30">PUT WALL</span>}
                  </div>
                  <span className={`font-bold ${s.net_gex >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                    Net GEX: {s.net_gex > 0 ? `+${s.net_gex.toFixed(2)}` : s.net_gex.toFixed(2)}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-x-4 gap-y-1 pt-1 border-t border-[#161f30]">
                  <div className="flex justify-between"><span className="text-slate-500">Call GEX / OI</span><span className="text-emerald-400">{s.call_gex.toFixed(2)} / {s.call_oi.toLocaleString()}</span></div>
                  <div className="flex justify-between"><span className="text-slate-500">Put GEX / OI</span><span className="text-rose-400">{s.put_gex.toFixed(2)} / {s.put_oi.toLocaleString()}</span></div>
                  <div className="flex justify-between"><span className="text-slate-500">Call Vol</span><span className="text-slate-300">{s.call_vol?.toLocaleString() || '--'}</span></div>
                  <div className="flex justify-between"><span className="text-slate-500">Put Vol</span><span className="text-slate-300">{s.put_vol?.toLocaleString() || '--'}</span></div>
                </div>
              </div>
            );
          })}
        </div>

        <div className="hidden md:block overflow-x-auto max-h-96">
          <table className="w-full text-left font-mono tabular-nums">
            <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] font-sans text-slate-400 uppercase sticky top-0 z-10">
              <tr>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Strike ($)</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Net GEX</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Call GEX</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Put GEX</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Call OI</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Put OI</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Call Vol</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">Put Vol</th>
                <th className="py-2.5 px-3 text-center whitespace-nowrap">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#161f30]">
              {chartStrikes.map((s) => {
                const isCW = s.strike === analytics?.call_wall;
                const isPW = s.strike === analytics?.put_wall;
                const isNearSpot = Math.abs(s.strike - spotPrice) <= (spotPrice * 0.008);

                return (
                  <tr
                    key={s.strike}
                    className={`hover:bg-[#151c2c] transition-colors ${
                      isCW
                        ? 'bg-emerald-950/20 border-l-2 border-emerald-500'
                        : isPW
                        ? 'bg-rose-950/20 border-l-2 border-rose-500'
                        : isNearSpot
                        ? 'bg-blue-950/20 border-l-2 border-blue-500'
                        : ''
                    }`}
                  >
                    <td className="py-2 px-3 text-right font-bold text-slate-100 whitespace-nowrap">
                      <span className="inline-flex items-center justify-end gap-1.5">
                        ${s.strike.toFixed(2)}
                        {isNearSpot && <span className="text-[9px] text-blue-400 font-normal">(SPOT)</span>}
                      </span>
                    </td>
                    <td className={`py-2 px-3 text-right font-bold ${
                      s.net_gex >= 0 ? 'text-emerald-400' : 'text-rose-400'
                    }`}>
                      {s.net_gex > 0 ? `+${s.net_gex.toFixed(2)}` : s.net_gex.toFixed(2)}
                    </td>
                    <td className="py-2 px-3 text-right text-emerald-400 font-semibold">{s.call_gex.toFixed(2)}</td>
                    <td className="py-2 px-3 text-right text-rose-400 font-semibold">{s.put_gex.toFixed(2)}</td>
                    <td className="py-2 px-3 text-right text-slate-300">{s.call_oi.toLocaleString()}</td>
                    <td className="py-2 px-3 text-right text-slate-300">{s.put_oi.toLocaleString()}</td>
                    <td className="py-2 px-3 text-right text-slate-400">{s.call_vol?.toLocaleString() || '--'}</td>
                    <td className="py-2 px-3 text-right text-slate-400">{s.put_vol?.toLocaleString() || '--'}</td>
                    <td className="py-2 px-3 text-center">
                      {isCW && (
                        <span className="px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-400 text-[9px] font-bold border border-emerald-500/30">
                          CALL WALL
                        </span>
                      )}
                      {isPW && (
                        <span className="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-400 text-[9px] font-bold border border-rose-500/30">
                          PUT WALL
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
