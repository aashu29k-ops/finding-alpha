import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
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
  BarChart2,
  Lock
} from 'lucide-react';

export const DashboardPage: React.FC = () => {
  const { isPro, openLoginModal } = useAuth();
  const [indices, setIndices] = useState<MarketIndex[]>([]);
  const [sectors, setSectors] = useState<SectorPerf[]>([]);
  const [basePreview, setBasePreview] = useState<any>(null);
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
      if (isPro) {
        api.getMacroBuffettIndicator().then(setMacroBuffett).catch(() => {});
        setBasePreview(null);
      } else {
        setMacroBuffett(null);
        api.getBasePreview().then(setBasePreview).catch(() => {});
      }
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
  }, [isPro]);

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
    <div className="p-4 sm:p-6 space-y-6 max-w-7xl mx-auto overflow-x-clip">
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

      {/* Base Tier Public Preview Banner & 5-Ticker Sample Quotes */}
      {!isPro && (
        <section className="space-y-4">
          <div className="bg-[#0f141e] border border-amber-500/35 rounded-lg p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="space-y-1 min-w-0">
              <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/35 text-[10px] font-mono font-bold text-amber-300 uppercase">
                BASE TIER · PUBLIC PREVIEW (5 SAMPLE TICKERS)
              </div>
              <h2 className="text-sm font-bold text-slate-100">
                Public Market Quotes Only — Valuations, DCF &amp; Moat Scoring Locked
              </h2>
              <p className="text-xs text-slate-400">
                Public Base access includes Overview, Market Wire &amp; Watchlists. Sign in to unlock Quick Launch, Screener, Buffett quality layers, and 3-statement DCF models.
              </p>
            </div>
            <button
              type="button"
              onClick={openLoginModal}
              className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs shrink-0 transition-colors"
            >
              <Lock className="w-3.5 h-3.5" />
              Sign in for full access
            </button>
          </div>

          {basePreview?.tickers?.length > 0 && (
            <div className="bg-[#0f141e] border border-[#1e2738] rounded-lg overflow-hidden">
              <div className="px-4 py-2.5 bg-[#0a0d14] border-b border-[#1e2738] flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-mono font-bold text-amber-400 uppercase tracking-wider">
                  Base Sample Quotes (5 Tickers · Price &amp; Daily Change Only)
                </span>
                <span className="text-[10px] font-mono text-slate-500">
                  NO DCF · NO MOAT · NO RANKING
                </span>
              </div>
              <div className="md:hidden divide-y divide-[#1a2233] font-mono text-xs tabular-nums">
                {basePreview.tickers.map((t: any) => {
                  const up = (t.change_pct ?? 0) > 0;
                  const down = (t.change_pct ?? 0) < 0;
                  return (
                    <div
                      key={t.ticker}
                      onClick={() => navigate(`/stock/${encodeURIComponent(t.ticker)}`)}
                      className="p-3 flex items-center justify-between gap-3 cursor-pointer hover:bg-[#141b2b]"
                    >
                      <div className="min-w-0">
                        <div className="font-bold text-amber-300">{t.ticker}</div>
                        <div className="font-sans text-[11px] text-slate-300 truncate" title={t.company_name}>{t.company_name}</div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="font-bold text-slate-100">{t.price != null ? `$${Number(t.price).toFixed(2)}` : 'N/A'}</div>
                        <div className={`text-[11px] ${up ? 'text-emerald-400' : down ? 'text-rose-400' : 'text-slate-400'}`}>
                          {t.change != null ? `${t.change > 0 ? '+' : ''}${Number(t.change).toFixed(2)} ` : ''}
                          ({t.change_pct != null ? `${t.change_pct > 0 ? '+' : ''}${Number(t.change_pct).toFixed(2)}%` : 'N/A'})
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left text-xs font-mono tabular-nums">
                  <thead className="bg-[#0a0d14] border-b border-[#1e2738] text-[10px] font-sans text-slate-400 uppercase">
                    <tr>
                      <th className="py-2 px-4 text-left whitespace-nowrap">Ticker</th>
                      <th className="py-2 px-4 text-left whitespace-nowrap">Company Name</th>
                      <th className="py-2 px-4 text-right whitespace-nowrap">Price</th>
                      <th className="py-2 px-4 text-right whitespace-nowrap">Daily Change</th>
                      <th className="py-2 px-4 text-right whitespace-nowrap">Daily Change %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1a2233]">
                    {basePreview.tickers.map((t: any) => {
                      const up = (t.change_pct ?? 0) > 0;
                      const down = (t.change_pct ?? 0) < 0;
                      return (
                        <tr
                          key={t.ticker}
                          onClick={() => navigate(`/stock/${encodeURIComponent(t.ticker)}`)}
                          className="hover:bg-[#141b2b] cursor-pointer"
                        >
                          <td className="py-2 px-4 font-bold text-amber-300 whitespace-nowrap">{t.ticker}</td>
                          <td className="py-2 px-4 font-sans text-slate-200 max-w-[260px] truncate" title={t.company_name}>{t.company_name}</td>
                          <td className="py-2 px-4 text-right font-semibold text-slate-100 whitespace-nowrap">
                            {t.price != null ? `$${Number(t.price).toFixed(2)}` : 'N/A'}
                          </td>
                          <td className={`py-2 px-4 text-right whitespace-nowrap ${up ? 'text-emerald-400' : down ? 'text-rose-400' : 'text-slate-400'}`}>
                            {t.change != null ? `${t.change > 0 ? '+' : ''}${Number(t.change).toFixed(2)}` : 'N/A'}
                          </td>
                          <td className={`py-2 px-4 text-right font-semibold whitespace-nowrap ${up ? 'text-emerald-400' : down ? 'text-rose-400' : 'text-slate-400'}`}>
                            {t.change_pct != null ? `${t.change_pct > 0 ? '+' : ''}${Number(t.change_pct).toFixed(2)}%` : 'N/A'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}

      {/* Macro Buffett Indicator Banner (Pro Only) */}
      {isPro && macroBuffett && macroBuffett.ratio_pct !== null && (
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
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 min-w-0">
            {indices.map((item) => {
              const isUp = (item.change_pct || 0) > 0;
              const isDown = (item.change_pct || 0) < 0;

              return (
                <div
                  key={item.symbol}
                  className="bg-[#111622] hover:bg-[#141b2b] border border-[#1f293d] hover:border-amber-500/40 p-3 rounded-lg transition-all min-w-0 overflow-hidden"
                >
                  <div className="flex items-center justify-between gap-1.5 min-w-0">
                    <span className="text-xs font-semibold text-slate-200 truncate" title={item.name}>{item.name}</span>
                    {isUp ? (
                      <TrendingUp className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                    ) : isDown ? (
                      <TrendingDown className="w-3.5 h-3.5 text-rose-500 shrink-0" />
                    ) : (
                      <Minus className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                    )}
                  </div>
                  <div className="mt-2 flex items-baseline justify-between gap-1.5 font-mono tabular-nums min-w-0">
                    <span className="text-sm font-bold text-slate-100 truncate" title={formatPrice(item.price)}>{formatPrice(item.price)}</span>
                    <span
                      className={`text-xs font-medium px-1.5 py-0.5 rounded shrink-0 ${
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
                  <div className="mt-1 flex items-center justify-between gap-1.5 text-[10px] text-slate-500 font-mono tabular-nums min-w-0">
                    <span
                      className="truncate min-w-0"
                      title={`${item.symbol} · ${(item as any).period || '1D'}${(item as any).as_of_date ? ` (${(item as any).as_of_date})` : ''}`}
                    >
                      {item.symbol} · {(item as any).period || '1D'}{(item as any).as_of_date ? ` (${(item as any).as_of_date})` : ''}
                    </span>
                    <span className="shrink-0">{item.change !== null ? (item.change > 0 ? `+${item.change.toFixed(2)}` : item.change.toFixed(2)) : ''}</span>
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
                  onClick={() => {
                    if (isPro) navigate(`/screener?sector=${encodeURIComponent(sec.sector)}`);
                  }}
                  title={isPro ? `Filter Screener by ${sec.sector}` : `${sec.sector} (${sec.etf}) · Pro required for Screener`}
                  className={`flex items-center gap-3 text-xs group p-1.5 rounded transition-colors ${
                    isPro ? 'cursor-pointer hover:bg-[#151c2c]' : 'cursor-default hover:bg-[#121826]'
                  }`}
                >
                  <div className="w-28 sm:w-36 font-medium text-slate-300 truncate group-hover:text-amber-400 shrink-0" title={sec.sector}>
                    {sec.sector}
                  </div>
                  <span className="w-12 text-[11px] font-mono text-slate-500 shrink-0">{sec.etf}</span>
                  <div className="flex-1 min-w-0 h-3 bg-[#0a0d14] rounded-full overflow-hidden flex items-center relative border border-[#1f293d]">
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
            <div className="flex items-center justify-between gap-2 mb-3">
              <h2 className="text-xs font-mono uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-emerald-400" />
                Terminal Quick Launch
              </h2>
              {!isPro && (
                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-slate-800 border border-slate-700 text-[9px] font-mono text-amber-300">
                  <Lock className="w-2.5 h-2.5" /> PRO ONLY
                </span>
              )}
            </div>
            {!isPro ? (
              <div className="space-y-2.5">
                <div className="space-y-1.5 select-none">
                  {[
                    { title: 'High Growth Screener', sub: 'PE < 35 • ROE > 15% • Tech & Growth' },
                    { title: 'Gamma Exposure (GEX)', sub: 'Call/Put Walls & Net Gamma Profile' },
                    { title: 'S&P 500 Market Heatmap', sub: 'Market Cap Weighted Treemap' },
                    { title: 'Buffett Quality & 3-Stmt DCF', sub: 'Owner Moat, WACC & Intrinsic Value' },
                  ].map((ql) => (
                    <button
                      key={ql.title}
                      type="button"
                      disabled
                      aria-disabled="true"
                      className="w-full text-left p-2.5 bg-[#0c1018] border border-[#1a2233] rounded flex items-center justify-between text-xs opacity-55 cursor-not-allowed"
                    >
                      <div className="min-w-0">
                        <div className="font-semibold text-slate-300 truncate">{ql.title}</div>
                        <div className="text-[10px] text-slate-500 font-mono truncate">{ql.sub}</div>
                      </div>
                      <Lock className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={openLoginModal}
                  className="w-full py-2 px-3 bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs rounded flex items-center justify-center gap-2 transition-colors"
                >
                  <Lock className="w-3.5 h-3.5" />
                  Sign in to unlock Quick Launch
                </button>
              </div>
            ) : (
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
            )}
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
