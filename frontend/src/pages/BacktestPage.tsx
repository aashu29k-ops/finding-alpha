import React, { useEffect, useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import {
  Activity, Play, RefreshCw, ShieldCheck, AlertTriangle, TrendingUp,
  BarChart3, History, CheckCircle2, XCircle, Info, ExternalLink
} from 'lucide-react';

interface BucketStat {
  bucket: string;
  total_signals: number;
  count_1y: number;
  avg_return_1y_pct: number | null;
  spy_return_1y_pct: number | null;
  avg_alpha_1y_pct: number | null;
  win_rate_1y_pct: number | null;
  count_3y: number;
  avg_return_3y_pct: number | null;
  spy_return_3y_pct: number | null;
  avg_alpha_3y_pct: number | null;
  win_rate_3y_pct: number | null;
  count_5y: number;
  avg_return_5y_pct: number | null;
  spy_return_5y_pct: number | null;
  avg_alpha_5y_pct: number | null;
  win_rate_5y_pct: number | null;
}

interface ScatterPoint {
  ticker: string;
  rebalance_date: string;
  filed_date: string;
  margin_of_safety_pct: number;
  return_1y_pct: number | null;
  return_3y_pct: number | null;
  spy_3y_pct: number | null;
  alpha_3y_pct: number | null;
  bucket: string;
  buffett_quality_pass: boolean;
}

interface EquityPoint {
  date: string;
  undervalued_equity: number;
  all_universe_equity: number;
  spy_equity: number;
  undervalued_picks: number;
}

const fmtPct = (v: number | null | undefined) => {
  if (v === null || v === undefined) return '--';
  const sign = v > 0 ? '+' : '';
  return `${sign}${v.toFixed(1)}%`;
};

const fmtMoney = (v: number | null | undefined) => {
  if (v === null || v === undefined) return '--';
  return `$${v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
};

export const BacktestPage: React.FC = () => {
  const navigate = useNavigate();

  const [presets, setPresets] = useState<Record<string, { label: string; tickers: string[] }>>({});
  const [tickersInput, setTickersInput] = useState(
    'META, GOOGL, MSFT, CROX, QCOM, CSCO, CVX, JNJ, KO, BRK-B'
  );
  const [years, setYears] = useState<number>(8);
  const [frequency, setFrequency] = useState<'annual' | 'quarterly'>('annual');
  const [discountRate, setDiscountRate] = useState<number>(10);
  const [terminalGrowth, setTerminalGrowth] = useState<number>(3);
  const [fcfBasis, setFcfBasis] = useState<'fcf' | 'normalized_3y' | 'owner_earnings'>('fcf');
  const [requireQuality, setRequireQuality] = useState<boolean>(false);

  const [jobId, setJobId] = useState<string | null>(null);
  const [jobState, setJobState] = useState<any>(null);
  const [recentJobs, setRecentJobs] = useState<any[]>([]);
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hoveredPoint, setHoveredPoint] = useState<ScatterPoint | null>(null);
  const [bucketFilter, setBucketFilter] = useState<string>('ALL');

  useEffect(() => {
    api.getBacktestPresets().then(setPresets).catch(() => {});
    api.getBacktestJobs().then((jobs) => {
      setRecentJobs(jobs);
      const completed = jobs.find((j) => j.status === 'completed');
      if (completed && !jobId) {
        api.getBacktestJob(completed.job_id).then((full) => {
          setJobId(completed.job_id);
          setJobState(full);
        }).catch(() => {});
      }
    }).catch(() => {});
  }, []);

  // Poll running job until completion
  useEffect(() => {
    if (!jobId) return;
    if (jobState?.status === 'completed' || jobState?.status === 'failed') return;

    const timer = setInterval(async () => {
      try {
        const res = await api.getBacktestJob(jobId);
        setJobState(res);
        if (res.status === 'completed' || res.status === 'failed') {
          clearInterval(timer);
          api.getBacktestJobs().then(setRecentJobs).catch(() => {});
        }
      } catch (err: any) {
        setError(err.message || 'Polling failed');
        clearInterval(timer);
      }
    }, 1200);

    return () => clearInterval(timer);
  }, [jobId, jobState?.status]);

  const handleRunBacktest = async () => {
    setError(null);
    const tickers = tickersInput
      .split(',')
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);
    if (tickers.length === 0) {
      setError('Enter at least one ticker symbol.');
      return;
    }
    setLaunching(true);
    try {
      const res = await api.startBacktest({
        tickers,
        years,
        frequency,
        discount_rate: discountRate / 100,
        terminal_growth: terminalGrowth / 100,
        fcf_basis: fcfBasis,
        require_quality_pass: requireQuality,
      });
      setJobId(res.job_id);
      setJobState({
        job_id: res.job_id,
        status: 'pending',
        progress: 2,
        current_step: 'Queued SEC + Yahoo Finance backtest job...',
      });
    } catch (err: any) {
      setError(err.message || 'Failed to launch backtest');
    } finally {
      setLaunching(false);
    }
  };

  const handleLoadJob = async (id: string) => {
    try {
      const full = await api.getBacktestJob(id);
      setJobId(id);
      setJobState(full);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const result = jobState?.result;
  const summary = result?.summary;
  const buckets: BucketStat[] = result?.buckets || [];
  const equityCurve: EquityPoint[] = result?.equity_curve || [];
  const scatterRaw: ScatterPoint[] = result?.scatter_points || [];
  const observations: any[] = result?.observations || [];

  // Scatter plot scaling (prefer 3Y returns, fallback to 1Y if zero 3Y points exist)
  const use3Y = useMemo(() => scatterRaw.some((p) => p.return_3y_pct !== null), [scatterRaw]);
  const scatterData = useMemo(() => {
    return scatterRaw
      .map((p) => ({
        ...p,
        plotReturn: use3Y ? p.return_3y_pct : p.return_1y_pct,
      }))
      .filter((p) => p.plotReturn !== null && p.plotReturn !== undefined);
  }, [scatterRaw, use3Y]);

  const filteredObservations = useMemo(() => {
    if (bucketFilter === 'ALL') return observations;
    return observations.filter((o) => o.bucket === bucketFilter);
  }, [observations, bucketFilter]);

  const isRunning = jobState && (jobState.status === 'pending' || jobState.status === 'running');

  return (
    <div className="p-3.5 sm:p-6 space-y-6 max-w-7xl mx-auto overflow-x-clip">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <History className="w-6 h-6 text-blue-400" />
            Historical Valuation Backtesting Agent
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Point-in-time SEC EDGAR filings (`filed` date gated) + split-adjusted Yahoo Finance total returns vs SPY
          </p>
        </div>
        <div className="flex items-center gap-2 text-[10px] font-mono">
          <span className="px-2 py-1 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5" /> ZERO LOOK-AHEAD BIAS
          </span>
          <span className="px-2 py-1 rounded bg-blue-500/10 text-blue-400 border border-blue-500/30">
            SPLIT-ALIGNED
          </span>
        </div>
      </div>

      {/* Configuration Panel */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-mono text-slate-400 mr-1">PRESETS:</span>
          {Object.entries(presets).map(([key, p]) => (
            <button
              key={key}
              onClick={() => setTickersInput(p.tickers.join(', '))}
              className="px-2.5 py-1 rounded text-xs font-mono bg-[#161f30] hover:bg-blue-600/20 hover:text-blue-300 text-slate-300 border border-[#243049] transition-colors"
            >
              {p.label}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-6 gap-3">
          <div className="md:col-span-2">
            <label className="block text-[10px] font-mono text-slate-400 mb-1">TICKER UNIVERSE (COMMA-SEPARATED)</label>
            <input
              type="text"
              value={tickersInput}
              onChange={(e) => setTickersInput(e.target.value)}
              placeholder="AAPL, NVDA, GOOGL, MSFT, META"
              className="w-full bg-[#161f30] border border-[#243049] rounded px-3 py-1.5 text-xs text-slate-200 font-mono focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">LOOKBACK (YEARS)</label>
            <select
              value={years}
              onChange={(e) => setYears(Number(e.target.value))}
              className="w-full bg-[#161f30] border border-[#243049] rounded px-2.5 py-1.5 text-xs text-slate-200 font-mono"
            >
              {[5, 6, 7, 8, 9, 10].map((y) => (
                <option key={y} value={y}>{y} Years</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">REBALANCE</label>
            <select
              value={frequency}
              onChange={(e) => setFrequency(e.target.value as 'annual' | 'quarterly')}
              className="w-full bg-[#161f30] border border-[#243049] rounded px-2.5 py-1.5 text-xs text-slate-200 font-mono"
            >
              <option value="annual">Annual (Apr 1)</option>
              <option value="quarterly">Quarterly</option>
            </select>
          </div>

          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">DCF DISCOUNT / TERM %</label>
            <div className="flex gap-1.5">
              <input
                type="number"
                min={5}
                max={20}
                step={0.5}
                value={discountRate}
                onChange={(e) => setDiscountRate(Number(e.target.value))}
                className="w-1/2 bg-[#161f30] border border-[#243049] rounded px-2 py-1.5 text-xs text-slate-200 font-mono"
                title="Discount Rate (%)"
              />
              <input
                type="number"
                min={0}
                max={6}
                step={0.5}
                value={terminalGrowth}
                onChange={(e) => setTerminalGrowth(Number(e.target.value))}
                className="w-1/2 bg-[#161f30] border border-[#243049] rounded px-2 py-1.5 text-xs text-slate-200 font-mono"
                title="Terminal Growth (%)"
              />
            </div>
          </div>

          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">CASH FLOW BASIS</label>
            <select
              value={fcfBasis}
              onChange={(e) => setFcfBasis(e.target.value as any)}
              className="w-full bg-[#161f30] border border-[#243049] rounded px-2.5 py-1.5 text-xs text-slate-200 font-mono"
            >
              <option value="fcf">TTM Free Cash Flow</option>
              <option value="normalized_3y">3Y Avg Free Cash Flow</option>
              <option value="owner_earnings">Buffett Owner Earnings</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#1c2436]">
          <label className="flex items-center gap-2 text-xs font-mono text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={requireQuality}
              onChange={(e) => setRequireQuality(e.target.checked)}
              className="rounded border-[#243049] bg-[#161f30] text-blue-600"
            />
            Require Buffett Business Quality Pass (5Y ROE &gt;15%, ROIC &gt;15%, D/E ≤0.5, +FCF)
          </label>

          <div className="flex items-center gap-3">
            {recentJobs.length > 0 && (
              <select
                value={jobId || ''}
                onChange={(e) => e.target.value && handleLoadJob(e.target.value)}
                className="bg-[#161f30] border border-[#243049] rounded px-2.5 py-1.5 text-xs text-slate-300 font-mono max-w-[200px]"
              >
                <option value="">Recent runs...</option>
                {recentJobs.map((j) => (
                  <option key={j.job_id} value={j.job_id}>
                    {j.job_id} ({j.status}) · {(j.params?.tickers || []).length} tk
                  </option>
                ))}
              </select>
            )}

            <button
              onClick={handleRunBacktest}
              disabled={launching || Boolean(isRunning)}
              className="flex items-center gap-1.5 px-4 py-1.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded text-xs font-mono font-bold transition-colors"
            >
              {isRunning ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
              {isRunning ? 'RUNNING AGENT...' : 'RUN BACKTEST AGENT'}
            </button>
          </div>
        </div>
      </div>

      {/* Live Background Progress Bar */}
      {isRunning && (
        <div className="bg-[#111622] border border-blue-500/30 rounded-lg p-4 space-y-2">
          <div className="flex items-center justify-between text-xs font-mono">
            <span className="text-blue-400 font-semibold flex items-center gap-2">
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
              {jobState.current_step}
            </span>
            <span className="text-slate-300 font-bold">{(jobState.progress || 0).toFixed(0)}%</span>
          </div>
          <div className="w-full h-2 bg-[#0a0d14] rounded-full overflow-hidden border border-[#1f293d]">
            <div
              className="h-full bg-gradient-to-r from-blue-600 to-emerald-500 transition-all duration-300"
              style={{ width: `${Math.max(4, jobState.progress || 0)}%` }}
            />
          </div>
        </div>
      )}

      {/* Error Banner */}
      {(error || jobState?.status === 'failed') && (
        <div className="bg-rose-950/30 border border-rose-500/30 rounded-lg p-4 text-xs font-mono text-rose-400 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error || jobState?.error || 'Backtest failed.'}</span>
        </div>
      )}

      {/* Completed Results */}
      {result && summary && (
        <>
          {/* Skipped / Non-SEC Warning */}
          {result.skipped_tickers?.length > 0 && (
            <div className="bg-amber-950/20 border border-amber-500/30 rounded-lg p-3 text-xs font-mono text-amber-300 flex flex-wrap items-center gap-2">
              <Info className="w-4 h-4 shrink-0" />
              <span>Skipped gracefully:</span>
              {result.skipped_tickers.map((s: any, i: number) => (
                <span key={i} className="px-2 py-0.5 rounded bg-amber-900/30 border border-amber-500/20 text-[11px]">
                  {s.ticker}: {s.reason}
                </span>
              ))}
            </div>
          )}

          {/* 4 Headline KPIs */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 font-mono">
            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
              <div className="text-[10px] text-slate-400 uppercase">Undervalued Win Rate vs SPY</div>
              <div className="text-2xl font-black text-emerald-400 mt-1">
                {summary.undervalued_win_rate_vs_spy_pct !== null ? `${summary.undervalued_win_rate_vs_spy_pct}%` : 'N/A'}
              </div>
              <div className="text-[10px] text-slate-500 mt-1">
                % of &gt;30% MoS picks beating SPY
              </div>
            </div>

            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
              <div className="text-[10px] text-slate-400 uppercase">Avg Alpha (Undervalued)</div>
              <div
                className={`text-2xl font-black mt-1 ${
                  (summary.undervalued_avg_alpha_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {fmtPct(summary.undervalued_avg_alpha_pct)}
              </div>
              <div className="text-[10px] text-slate-500 mt-1">
                Excess return over identical-window SPY
              </div>
            </div>

            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
              <div className="text-[10px] text-slate-400 uppercase">Max Drawdown (Strategy / SPY)</div>
              <div className="text-2xl font-black text-rose-400 mt-1">
                {summary.undervalued_max_drawdown_pct !== null ? `${summary.undervalued_max_drawdown_pct}%` : '--'}
              </div>
              <div className="text-[10px] text-slate-500 mt-1">
                SPY Max DD: {summary.spy_max_drawdown_pct}%
              </div>
            </div>

            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
              <div className="text-[10px] text-slate-400 uppercase">Point-in-Time Signals</div>
              <div className="text-2xl font-black text-white mt-1">{summary.total_observations}</div>
              <div className="text-[10px] text-slate-500 mt-1">
                {summary.tickers_tested} SEC filers · {summary.rebalance_dates_count} rebalances
              </div>
            </div>
          </div>

          {/* Bucket Performance Table */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-[#1f293d] flex items-center justify-between">
              <h2 className="text-xs font-mono font-bold text-slate-200 uppercase flex items-center gap-1.5">
                <BarChart3 className="w-4 h-4 text-blue-400" />
                Valuation Bucket Total Returns vs S&P 500 (SPY Adj Close)
              </h2>
              <span className="text-[10px] font-mono text-slate-500">Undervalued = &gt;30% Margin of Safety</span>
            </div>
            <div className="md:hidden divide-y divide-[#1a2233] font-mono text-xs">
              {buckets.map((b) => {
                const bColor =
                  b.bucket === 'Undervalued'
                    ? 'text-emerald-400'
                    : b.bucket === 'Fairly Valued'
                    ? 'text-amber-400'
                    : 'text-rose-400';
                return (
                  <div key={b.bucket} className="p-3.5 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className={`font-bold text-sm ${bColor}`}>{b.bucket}</span>
                      <span className="text-[11px] text-slate-300">Signals: <strong>{b.total_signals}</strong></span>
                    </div>
                    <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-[10px] pt-1.5 border-t border-[#161f30]">
                      <div className="flex justify-between"><span className="text-slate-500">1Y Ret / Alpha</span><span className="text-slate-200">{fmtPct(b.avg_return_1y_pct)} / <strong className={(b.avg_alpha_1y_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{fmtPct(b.avg_alpha_1y_pct)}</strong></span></div>
                      <div className="flex justify-between"><span className="text-slate-500">3Y Ret / Alpha</span><span className="text-slate-200">{fmtPct(b.avg_return_3y_pct)} / <strong className={(b.avg_alpha_3y_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{fmtPct(b.avg_alpha_3y_pct)}</strong></span></div>
                      <div className="flex justify-between"><span className="text-slate-500">SPY 3Y · Win Rate</span><span className="text-blue-400">{fmtPct(b.spy_return_3y_pct)} · {b.win_rate_3y_pct !== null ? `${b.win_rate_3y_pct}%` : '--'}</span></div>
                      <div className="flex justify-between"><span className="text-slate-500">5Y Ret / Alpha</span><span className="text-slate-200">{fmtPct(b.avg_return_5y_pct)} / <strong className={(b.avg_alpha_5y_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{fmtPct(b.avg_alpha_5y_pct)}</strong></span></div>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left text-xs font-mono tabular-nums">
                <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] font-sans text-slate-400 uppercase">
                  <tr>
                    <th className="py-2.5 px-3 text-left whitespace-nowrap">Valuation Bucket</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">Signals</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">1Y Avg Ret</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">1Y Alpha</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">3Y Avg Ret</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">3Y SPY</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">3Y Alpha</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">3Y Win Rate</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">5Y Avg Ret</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">5Y Alpha</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1a2233]">
                  {buckets.map((b) => {
                    const bColor =
                      b.bucket === 'Undervalued'
                        ? 'text-emerald-400'
                        : b.bucket === 'Fairly Valued'
                        ? 'text-amber-400'
                        : 'text-rose-400';
                    return (
                      <tr key={b.bucket} className="hover:bg-[#161f30]">
                        <td className={`py-2.5 px-3 font-bold ${bColor}`}>{b.bucket}</td>
                        <td className="py-2.5 px-3 text-right text-slate-200">{b.total_signals}</td>
                        <td className="py-2.5 px-3 text-right text-slate-200">{fmtPct(b.avg_return_1y_pct)}</td>
                        <td className={`py-2.5 px-3 text-right ${(b.avg_alpha_1y_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {fmtPct(b.avg_alpha_1y_pct)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-semibold text-slate-100">{fmtPct(b.avg_return_3y_pct)}</td>
                        <td className="py-2.5 px-3 text-right text-slate-400">{fmtPct(b.spy_return_3y_pct)}</td>
                        <td className={`py-2.5 px-3 text-right font-bold ${(b.avg_alpha_3y_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {fmtPct(b.avg_alpha_3y_pct)}
                        </td>
                        <td className="py-2.5 px-3 text-right text-blue-400 font-bold">
                          {b.win_rate_3y_pct !== null ? `${b.win_rate_3y_pct}%` : '--'}
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-200">{fmtPct(b.avg_return_5y_pct)}</td>
                        <td className={`py-2.5 px-3 text-right ${(b.avg_alpha_5y_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {fmtPct(b.avg_alpha_5y_pct)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Charts Grid: Scatter Plot + Equity Curve */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Scatter Plot: Margin of Safety vs Subsequent 3Y Return */}
            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-xs font-mono font-bold text-slate-200 uppercase">
                    Margin of Safety at Purchase vs. Subsequent {use3Y ? '3-Year' : '1-Year'} Return
                  </h3>
                  <p className="text-[10px] font-mono text-slate-500">
                    Hover points to inspect SEC filing date &amp; alpha vs SPY
                  </p>
                </div>
                <div className="flex items-center gap-2 text-[9px] font-mono">
                  <span className="text-emerald-400">● &gt;30% MoS</span>
                  <span className="text-amber-400">● Fair</span>
                  <span className="text-rose-400">● Overvalued</span>
                </div>
              </div>

              {scatterData.length > 0 ? (
                <div className="relative">
                  {(() => {
                    const W = 560;
                    const H = 290;
                    const padL = 48;
                    const padR = 16;
                    const padT = 16;
                    const padB = 34;

                    const xs = scatterData.map((d) => d.margin_of_safety_pct);
                    const ys = scatterData.map((d) => d.plotReturn as number);
                    const minX = Math.min(-150, Math.floor(Math.min(...xs) / 25) * 25);
                    const maxX = Math.max(70, Math.ceil(Math.max(...xs) / 25) * 25);
                    const minY = Math.min(-40, Math.floor(Math.min(...ys) / 25) * 25);
                    const maxY = Math.max(100, Math.ceil(Math.max(...ys) / 25) * 25);

                    const sx = (x: number) => padL + ((x - minX) / Math.max(1, maxX - minX)) * (W - padL - padR);
                    const sy = (y: number) => H - padB - ((y - minY) / Math.max(1, maxY - minY)) * (H - padT - padB);

                    const x30 = sx(30);
                    const y0 = sy(0);

                    return (
                      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-72 bg-[#0b101b] rounded border border-[#1a2234]">
                        {/* Zero Return Horizontal Line */}
                        {minY <= 0 && maxY >= 0 && (
                          <line x1={padL} y1={y0} x2={W - padR} y2={y0} stroke="#334155" strokeDasharray="4 4" strokeWidth="1" />
                        )}
                        {/* 30% Margin of Safety Threshold */}
                        {minX <= 30 && maxX >= 30 && (
                          <>
                            <line x1={x30} y1={padT} x2={x30} y2={H - padB} stroke="#10b981" strokeDasharray="4 4" strokeWidth="1" opacity="0.65" />
                            <text x={x30 + 4} y={padT + 10} fill="#10b981" fontSize="9" fontFamily="monospace">
                              30% MoS
                            </text>
                          </>
                        )}

                        {/* Axes */}
                        <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="#263550" strokeWidth="1" />
                        <line x1={padL} y1={padT} x2={padL} y2={H - padB} stroke="#263550" strokeWidth="1" />

                        {/* Axis Labels */}
                        <text x={padL - 6} y={padT + 8} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
                          {maxY}%
                        </text>
                        <text x={padL - 6} y={H - padB} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
                          {minY}%
                        </text>
                        <text x={padL} y={H - 10} fill="#64748b" fontSize="9" fontFamily="monospace">
                          {minX}%
                        </text>
                        <text x={W / 2} y={H - 10} textAnchor="middle" fill="#94a3b8" fontSize="9" fontFamily="monospace">
                          Margin of Safety (%)
                        </text>
                        <text x={W - padR} y={H - 10} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
                          {maxX}%
                        </text>

                        {/* Scatter Dots */}
                        {scatterData.map((pt, idx) => {
                          const cx = sx(pt.margin_of_safety_pct);
                          const cy = sy(pt.plotReturn as number);
                          const fill =
                            pt.bucket === 'Undervalued'
                              ? '#10b981'
                              : pt.bucket === 'Fairly Valued'
                              ? '#f59e0b'
                              : '#ef4444';
                          const isHovered =
                            hoveredPoint?.ticker === pt.ticker && hoveredPoint?.rebalance_date === pt.rebalance_date;
                          return (
                            <circle
                              key={`${pt.ticker}_${pt.rebalance_date}_${idx}`}
                              cx={cx}
                              cy={cy}
                              r={isHovered ? 7 : 4.5}
                              fill={fill}
                              fillOpacity={0.82}
                              stroke={isHovered ? '#ffffff' : '#0b101b'}
                              strokeWidth={isHovered ? 2 : 1}
                              className="cursor-pointer transition-all"
                              onMouseEnter={() => setHoveredPoint(pt)}
                              onMouseLeave={() => setHoveredPoint(null)}
                            />
                          );
                        })}
                      </svg>
                    );
                  })()}

                  {hoveredPoint && (
                    <div className="mt-2 p-2.5 bg-[#0c101a] border border-blue-500/40 rounded text-[11px] font-mono flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <strong className="text-blue-400">{hoveredPoint.ticker}</strong> ·{' '}
                        <span className="text-slate-300">{hoveredPoint.rebalance_date}</span>{' '}
                        <span className="text-slate-500">(SEC filed: {hoveredPoint.filed_date})</span>
                      </div>
                      <div className="flex items-center gap-3">
                        <span>MoS: <strong className="text-amber-300">{hoveredPoint.margin_of_safety_pct.toFixed(1)}%</strong></span>
                        <span>3Y Ret: <strong className="text-emerald-400">{fmtPct(hoveredPoint.return_3y_pct ?? hoveredPoint.return_1y_pct)}</strong></span>
                        <span>SPY: <strong className="text-slate-300">{fmtPct(hoveredPoint.spy_3y_pct)}</strong></span>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="h-64 flex items-center justify-center text-xs font-mono text-slate-500">
                  Run a 5–10 year backtest to plot Margin of Safety vs Forward Returns.
                </div>
              )}
            </div>

            {/* Equity Curve: Strategy vs SPY */}
            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-xs font-mono font-bold text-slate-200 uppercase flex items-center gap-1.5">
                    <TrendingUp className="w-4 h-4 text-emerald-400" />
                    Cumulative Growth of $100 (Rebalanced Portfolio)
                  </h3>
                  <p className="text-[10px] font-mono text-slate-500">
                    Undervalued (&gt;30% MoS) vs All Universe vs SPY
                  </p>
                </div>
                <div className="flex items-center gap-3 text-[10px] font-mono">
                  <span className="text-emerald-400">━ Undervalued (${summary.undervalued_final_equity})</span>
                  <span className="text-blue-400">━ SPY (${summary.spy_final_equity})</span>
                </div>
              </div>

              {equityCurve.length > 0 ? (
                (() => {
                  const W = 560;
                  const H = 290;
                  const padL = 48;
                  const padR = 16;
                  const padT = 16;
                  const padB = 34;

                  const pts = [{ date: 'Start', undervalued_equity: 100, all_universe_equity: 100, spy_equity: 100 }, ...equityCurve];
                  const allVals = pts.flatMap((p) => [p.undervalued_equity, p.spy_equity, p.all_universe_equity]);
                  const minY = Math.max(0, Math.floor(Math.min(...allVals) * 0.9));
                  const maxY = Math.ceil(Math.max(...allVals) * 1.05);

                  const sx = (idx: number) => padL + (idx / Math.max(1, pts.length - 1)) * (W - padL - padR);
                  const sy = (y: number) => H - padB - ((y - minY) / Math.max(1, maxY - minY)) * (H - padT - padB);

                  const pathFor = (fn: (p: any) => number) =>
                    pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${sx(i).toFixed(1)},${sy(fn(p)).toFixed(1)}`).join(' ');

                  return (
                    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-72 bg-[#0b101b] rounded border border-[#1a2234]">
                      <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="#263550" strokeWidth="1" />
                      <line x1={padL} y1={padT} x2={padL} y2={H - padB} stroke="#263550" strokeWidth="1" />

                      <text x={padL - 6} y={padT + 8} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
                        ${maxY}
                      </text>
                      <text x={padL - 6} y={H - padB} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
                        ${minY}
                      </text>
                      <text x={padL} y={H - 10} fill="#64748b" fontSize="9" fontFamily="monospace">
                        {pts[1]?.date || ''}
                      </text>
                      <text x={W - padR} y={H - 10} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
                        {pts[pts.length - 1]?.date || ''}
                      </text>

                      <path d={pathFor((p) => p.all_universe_equity)} fill="none" stroke="#64748b" strokeWidth="1.5" strokeDasharray="3 3" />
                      <path d={pathFor((p) => p.spy_equity)} fill="none" stroke="#3b82f6" strokeWidth="2" />
                      <path d={pathFor((p) => p.undervalued_equity)} fill="none" stroke="#10b981" strokeWidth="2.5" />
                    </svg>
                  );
                })()
              ) : (
                <div className="h-64 flex items-center justify-center text-xs font-mono text-slate-500">
                  Not enough rebalance intervals to plot equity curve.
                </div>
              )}
            </div>
          </div>

          {/* Point-in-Time & Split-Adjustment Audit Ledger */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-[#1f293d] flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-xs font-mono font-bold text-slate-200 uppercase">
                  Point-in-Time &amp; Split-Alignment Signal Ledger ({filteredObservations.length})
                </h2>
                <p className="text-[10px] font-mono text-slate-500">
                  Verifies exact SEC `filed_date &lt;= trade_date` and Yahoo Finance split factor reconstruction
                </p>
              </div>
              <div className="flex items-center gap-1.5 text-[10px] font-mono">
                {['ALL', 'Undervalued', 'Fairly Valued', 'Overvalued'].map((b) => (
                  <button
                    key={b}
                    onClick={() => setBucketFilter(b)}
                    className={`px-2.5 py-1 rounded border transition-colors ${
                      bucketFilter === b
                        ? 'bg-blue-600 text-white border-blue-500'
                        : 'bg-[#161f30] text-slate-400 border-[#243049] hover:text-white'
                    }`}
                  >
                    {b}
                  </button>
                ))}
              </div>
            </div>

            <div className="md:hidden divide-y divide-[#1a2233] max-h-[460px] overflow-y-auto font-mono text-xs">
              {filteredObservations.slice(0, 200).map((o, i) => (
                <div
                  key={`${o.ticker}_${o.rebalance_date}_${i}`}
                  onClick={() => navigate(`/stock/${o.ticker}`)}
                  className="p-3.5 space-y-2 hover:bg-[#161f30] cursor-pointer"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-bold text-blue-400 flex items-center gap-1">
                        <span>{o.ticker}</span>
                        <ExternalLink className="w-3 h-3 opacity-50" />
                      </div>
                      <div className="text-[10px] text-slate-400">Trade {o.trade_date} · Filed {o.filed_date}</div>
                    </div>
                    <span className={`px-1.5 py-0.5 rounded text-[10px] shrink-0 ${
                      o.bucket === 'Undervalued'
                        ? 'bg-emerald-900/40 text-emerald-400'
                        : o.bucket === 'Fairly Valued'
                        ? 'bg-amber-900/40 text-amber-400'
                        : 'bg-rose-900/40 text-rose-400'
                    }`}>
                      {o.bucket}
                    </span>
                  </div>
                  <div className="grid grid-cols-3 gap-x-3 gap-y-1.5 text-[10px] pt-1.5 border-t border-[#161f30]">
                    <div><span className="text-slate-500 block">Unadj / IV</span><span className="text-slate-200">{fmtMoney(o.unadjusted_price)} / <strong className="text-amber-300">{fmtMoney(o.intrinsic_value_per_share)}</strong></span></div>
                    <div><span className="text-slate-500 block">MoS % · Split</span><span className={o.margin_of_safety_pct >= 30 ? 'text-emerald-400 font-bold' : o.margin_of_safety_pct >= 0 ? 'text-amber-400 font-bold' : 'text-rose-400 font-bold'}>{o.margin_of_safety_pct.toFixed(1)}% ({o.split_factor_to_today}x)</span></div>
                    <div><span className="text-slate-500 block">1Y / 3Y / SPY</span><span className="text-slate-200">{fmtPct(o.return_1y_pct)} / {fmtPct(o.return_3y_pct)} / {fmtPct(o.spy_3y_pct)}</span></div>
                  </div>
                </div>
              ))}
            </div>

            <div className="hidden md:block overflow-x-auto max-h-[460px]">
              <table className="w-full text-left text-xs font-mono tabular-nums">
                <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] font-sans text-slate-400 uppercase sticky top-0">
                  <tr>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Ticker</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Trade Date</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">SEC Filed</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">Split Factor</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">Unadj Price</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">IV / Sh</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">MoS %</th>
                    <th className="py-2 px-3 text-center whitespace-nowrap">Bucket</th>
                    <th className="py-2 px-3 text-center whitespace-nowrap">Qual</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">1Y Ret</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">3Y Ret</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">SPY 3Y</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1a2233]">
                  {filteredObservations.slice(0, 200).map((o, i) => (
                    <tr
                      key={`${o.ticker}_${o.rebalance_date}_${i}`}
                      onClick={() => navigate(`/stock/${o.ticker}`)}
                      className="hover:bg-[#161f30] cursor-pointer"
                    >
                      <td className="py-2 px-3 font-bold text-blue-400 whitespace-nowrap">
                        <span className="inline-flex items-center gap-1">
                          {o.ticker}
                          <ExternalLink className="w-3 h-3 opacity-40" />
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-300">{o.trade_date}</td>
                      <td className="py-2 px-3 text-slate-400">{o.filed_date}</td>
                      <td className="py-2 px-3 text-right text-slate-400">{o.split_factor_to_today}x</td>
                      <td className="py-2 px-3 text-right text-slate-200">{fmtMoney(o.unadjusted_price)}</td>
                      <td className="py-2 px-3 text-right text-amber-300">{fmtMoney(o.intrinsic_value_per_share)}</td>
                      <td className={`py-2 px-3 text-right font-bold ${o.margin_of_safety_pct >= 30 ? 'text-emerald-400' : o.margin_of_safety_pct >= 0 ? 'text-amber-400' : 'text-rose-400'}`}>
                        {o.margin_of_safety_pct.toFixed(1)}%
                      </td>
                      <td className="py-2 px-3 text-center">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] ${
                          o.bucket === 'Undervalued'
                            ? 'bg-emerald-900/40 text-emerald-400'
                            : o.bucket === 'Fairly Valued'
                            ? 'bg-amber-900/40 text-amber-400'
                            : 'bg-rose-900/40 text-rose-400'
                        }`}>
                          {o.bucket}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-center">
                        {o.quality_business_pass ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 mx-auto" />
                        ) : (
                          <XCircle className="w-3.5 h-3.5 text-slate-600 mx-auto" />
                        )}
                      </td>
                      <td className={`py-2 px-3 text-right ${(o.return_1y_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {fmtPct(o.return_1y_pct)}
                      </td>
                      <td className={`py-2 px-3 text-right font-semibold ${(o.return_3y_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {fmtPct(o.return_3y_pct)}
                      </td>
                      <td className="py-2 px-3 text-right text-slate-400">{fmtPct(o.spy_3y_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};

export default BacktestPage;
