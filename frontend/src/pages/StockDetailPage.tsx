import React, { useEffect, useState, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { StockQuote, OHLCVBar, OptionsData, OptionContract } from '../types';
import { PriceChart } from '../components/PriceChart';
import { StatusBadge } from '../components/StatusBadge';
import { 
  TrendingUp, 
  TrendingDown, 
  Bookmark, 
  ExternalLink, 
  BarChart, 
  FileText, 
  Layers, 
  Users, 
  Newspaper,
  Check,
  ArrowUpRight,
  ArrowDownRight,
  BarChart2,
  RefreshCw,
  Shield,
  CheckCircle2,
  XCircle,
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Target,
  Share2
} from 'lucide-react';
import { ShareModal } from '../components/ShareModal';
import { getPublicShareUrl, triggerNativeShare } from '../utils/share';

const PERIOD_BUTTONS = [
  { label: '1D', period: '1d', interval: '5m' },
  { label: '5D', period: '5d', interval: '15m' },
  { label: '1M', period: '1mo', interval: '1d' },
  { label: '3M', period: '3mo', interval: '1d' },
  { label: '6M', period: '6mo', interval: '1d' },
  { label: 'YTD', period: 'ytd', interval: '1d' },
  { label: '1Y', period: '1y', interval: '1d' },
  { label: '5Y', period: '5y', interval: '1wk' },
  { label: 'MAX', period: 'max', interval: '1mo' },
];

export const StockDetailPage: React.FC = () => {
  const { ticker = 'AAPL' } = useParams<{ ticker: string }>();
  const navigate = useNavigate();

  const [quote, setQuote] = useState<StockQuote | null>(null);
  const [history, setHistory] = useState<OHLCVBar[]>([]);
  const [financials, setFinancials] = useState<any>(null);
  const [options, setOptions] = useState<OptionsData | null>(null);
  const [news, setNews] = useState<any[]>([]);
  const [insiders, setInsiders] = useState<any[]>([]);
  const [secAnalysis, setSecAnalysis] = useState<any>(null);
  const [secLoading, setSecLoading] = useState(false);
  const [dcfDiscount, setDcfDiscount] = useState<number>(10);
  const [dcfTermGrowth, setDcfTermGrowth] = useState<number>(3);
  const [dcfBasis, setDcfBasis] = useState<'fcf' | 'normalized_3y' | 'owner_earnings'>('fcf');

  const [activeTab, setActiveTab] = useState<'chart' | 'fundamentals' | 'sec_valuation' | 'statements' | 'options' | 'insider' | 'news'>('chart');
  const [selectedPeriod, setSelectedPeriod] = useState<string>('1y');
  const [chartType, setChartType] = useState<'candlestick' | 'line'>('candlestick');
  const [finFreq, setFinFreq] = useState<'annual' | 'quarterly'>('annual');
  const [finType, setFinType] = useState<'income' | 'balance' | 'cash'>('income');
  const [selectedExp, setSelectedExp] = useState<string>('all');

  const [loading, setLoading] = useState(true);
  const [optionsLoading, setOptionsLoading] = useState(false);
  const [watchlists, setWatchlists] = useState<any[]>([]);
  const [showWlModal, setShowWlModal] = useState(false);
  const [showShareModal, setShowShareModal] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const loadStockData = async () => {
    setLoading(true);
    try {
      const [quoteRes, histRes] = await Promise.all([
        api.getQuote(ticker),
        api.getHistory(ticker, selectedPeriod, '1d'),
      ]);
      setQuote(quoteRes);
      setHistory(histRes);

      api.getFinancials(ticker).then(setFinancials).catch(() => {});
      api.getOptionsChain(ticker, 'all').then((data) => {
        setOptions(data);
        if (data.selected_expiration) setSelectedExp(data.selected_expiration);
      }).catch(() => {});
      api.getStockNews(ticker).then(setNews).catch(() => {});
      api.getStockInsider(ticker).then(setInsiders).catch(() => {});
      api.getWatchlists().then(setWatchlists).catch(() => {});
    } catch (err) {
      console.error('Failed to load stock data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStockData();
  }, [ticker]);

  const [dcfModel, setDcfModel] = useState<any>(null);
  const [dcfLoading, setDcfLoading] = useState(false);
  const [dcfError, setDcfError] = useState<string | null>(null);
  const [resyncingDcf, setResyncingDcf] = useState(false);
  const [inrUnit, setInrUnit] = useState<'Cr' | 'M'>('Cr');
  const [showAuditTags, setShowAuditTags] = useState(false);
  const [showValuationAssumptions, setShowValuationAssumptions] = useState(true);
  const [includeDcf, setIncludeDcf] = useState(true);
  const [waccOverride, setWaccOverride] = useState<string>('');
  const [termGOverride, setTermGOverride] = useState<string>('');
  const [exitMultOverride, setExitMultOverride] = useState<string>('');

  const loadThreeStatementDcf = async (forceRefresh = false, useOverrides = false) => {
    setDcfLoading(true);
    setDcfError(null);
    try {
      const params: Record<string, any> = {};
      if (forceRefresh) params.force_refresh = true;
      if (useOverrides) {
        if (waccOverride.trim() && !isNaN(Number(waccOverride))) {
          params.discount_rate = Number(waccOverride) / 100;
        }
        if (termGOverride.trim() && !isNaN(Number(termGOverride))) {
          params.terminal_growth = Number(termGOverride) / 100;
        }
        if (exitMultOverride.trim() && !isNaN(Number(exitMultOverride))) {
          params.exit_multiple = Number(exitMultOverride);
        }
      }
      const res = await api.getBuffetValuation(ticker, params);
      setDcfModel(res);
    } catch (err: any) {
      setDcfError(err?.message || `3-Statement DCF unavailable for ${ticker}`);
    } finally {
      setDcfLoading(false);
    }
  };

  const handleResyncDcf = async () => {
    setResyncingDcf(true);
    setDcfError(null);
    try {
      const res = await api.resyncBuffetTicker(ticker);
      setDcfModel(res);
      setWaccOverride('');
      setTermGOverride('');
      setExitMultOverride('');
      setToast(`Re-synced & audited ${ticker.toUpperCase()} 3-Statement DCF`);
      setTimeout(() => setToast(null), 3000);
    } catch (err: any) {
      setDcfError(err?.message || `Re-sync failed for ${ticker}`);
    } finally {
      setResyncingDcf(false);
    }
  };

  useEffect(() => {
    setWaccOverride('');
    setTermGOverride('');
    setExitMultOverride('');
    loadThreeStatementDcf(false, false);
  }, [ticker]);

  const isIndiaTicker =
    ticker.toUpperCase().endsWith('.NS') ||
    ticker.toUpperCase().endsWith('.BO') ||
    dcfModel?.market === 'IN';
  const curSym = isIndiaTicker ? '₹' : '$';
  const activeCurrency: 'USD' | 'INR' = isIndiaTicker ? 'INR' : 'USD';

  const handlePeriodChange = async (period: string, interval: string) => {
    setSelectedPeriod(period);
    try {
      const hist = await api.getHistory(ticker, period, interval);
      setHistory(hist);
    } catch (err) {
      console.error(err);
    }
  };

  const handleExpChange = async (exp: string) => {
    setSelectedExp(exp);
    setOptionsLoading(true);
    try {
      const data = await api.getOptionsChain(ticker, exp);
      setOptions(data);
    } catch (err) {
      console.error(err);
    } finally {
      setOptionsLoading(false);
    }
  };

  const handleAddToWatchlist = async (wlId: number) => {
    try {
      await api.addToWatchlist(wlId, ticker);
      setToast(`Added ${ticker} to watchlist`);
      setShowWlModal(false);
      setTimeout(() => setToast(null), 3000);
    } catch (err) {
      console.error(err);
    }
  };

  const formatLarge = (val: any) => {
    if (val === null || val === undefined || val === '') return '--';
    const num = Number(val);
    if (isNaN(num)) return String(val);
    if (activeCurrency === 'INR') {
      if (inrUnit === 'Cr') {
        const cr = num / 1e7;
        return `₹${cr.toLocaleString('en-IN', { maximumFractionDigits: 1 })} Cr`;
      }
      return `₹${(num / 1e6).toLocaleString('en-IN', { maximumFractionDigits: 1 })} M`;
    }
    if (Math.abs(num) >= 1e12) return `$${(num / 1e12).toFixed(2)}T`;
    if (Math.abs(num) >= 1e9) return `$${(num / 1e9).toFixed(2)}B`;
    if (Math.abs(num) >= 1e6) return `$${(num / 1e6).toFixed(2)}M`;
    if (Math.abs(num) >= 1e3) return `$${(num / 1e3).toFixed(1)}K`;
    return `$${num.toLocaleString()}`;
  };

  const chgNum = parseFloat(String(quote?.change_pct || '0').replace('%', ''));
  const isUp = chgNum >= 0;

  const optAnalytics = options?.analytics;
  const spotPrice = optAnalytics?.current_price || quote?.price || 0;
  const maxAbsGex = useMemo(() => {
    if (!optAnalytics?.gex_by_strike || optAnalytics.gex_by_strike.length === 0) return 1;
    return Math.max(...optAnalytics.gex_by_strike.map((s) => Math.abs(s.net_gex)), 0.1);
  }, [optAnalytics?.gex_by_strike]);

  return (
    <div className="p-4 sm:p-6 space-y-6 max-w-7xl mx-auto">
      {toast && (
        <div className="fixed top-16 right-6 z-50 bg-emerald-600 text-white px-4 py-2 rounded shadow-lg text-xs font-mono flex items-center gap-2">
          <Check className="w-4 h-4" />
          {toast}
        </div>
      )}

      {/* Stock Header Card */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-white font-mono">
                {ticker.toUpperCase()}
              </h1>
              <span className="text-sm text-slate-300 font-medium">{dcfModel?.company_name || quote?.company || 'Loading...'}</span>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#161f30] border border-[#243049] text-slate-300">
                {activeCurrency}
              </span>
              {dcfModel?.buffet_layers?.market_cap_segment?.segment && (
                <span
                  title={dcfModel.buffet_layers.market_cap_segment.basis}
                  className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-blue-950/60 border border-blue-500/30 text-blue-300 font-semibold"
                >
                  {dcfModel.buffet_layers.market_cap_segment.segment}
                </span>
              )}
              {dcfModel?.buffet_layers?.valuation?.verdict && dcfModel.buffet_layers.valuation.verdict !== 'N/A' && (
                <span
                  title={dcfModel.buffet_layers.valuation.label}
                  className={`text-[10px] font-mono px-2 py-0.5 rounded font-bold border ${
                    dcfModel.buffet_layers.valuation.verdict === 'UNDERVALUED'
                      ? 'bg-emerald-950/70 text-emerald-400 border-emerald-500/40'
                      : dcfModel.buffet_layers.valuation.verdict === 'FAIRLY VALUED'
                      ? 'bg-amber-950/70 text-amber-300 border-amber-500/40'
                      : 'bg-rose-950/70 text-rose-400 border-rose-500/40'
                  }`}
                >
                  {dcfModel.buffet_layers.valuation.label}
                </span>
              )}
              <StatusBadge status={quote?.data_freshness || 'DELAYED'} timestamp={quote?.last_updated} />
            </div>

            <div className="flex flex-wrap items-center gap-3 mt-2 text-xs font-mono text-slate-400">
              <span>{quote?.exchange || 'NASDAQ'}</span>
              <span>•</span>
              <button
                onClick={() => navigate(`/screener?sector=${encodeURIComponent(quote?.sector || '')}`)}
                className="hover:text-blue-400 hover:underline"
              >
                {quote?.sector || '--'}
              </button>
              <span>•</span>
              <span>{quote?.industry || '--'}</span>
              {quote?.website && (
                <>
                  <span>•</span>
                  <a
                    href={quote.website}
                    target="_blank"
                    rel="noreferrer"
                    className="text-blue-400 hover:underline flex items-center gap-1"
                  >
                    Website <ExternalLink className="w-3 h-3" />
                  </a>
                </>
              )}
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className="text-right">
              <div className="text-2xl sm:text-3xl font-bold font-mono text-white">
                {quote?.price ? `${curSym}${Number(quote.price).toFixed(2)}` : dcfModel?.market_price ? `${curSym}${Number(dcfModel.market_price).toFixed(2)}` : '--'}
              </div>
              <div
                className={`text-xs font-mono font-semibold flex items-center justify-end gap-1 ${
                  isUp ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {isUp ? <TrendingUp className="w-3.5 h-3.5" /> : <TrendingDown className="w-3.5 h-3.5" />}
                {quote?.change_pct ? `${quote.change_pct}%` : '--'}
              </div>
            </div>

            <button
              onClick={async () => {
                const sym = ticker.toUpperCase();
                const comp = dcfModel?.company_name || quote?.company || sym;
                const px = quote?.price ? `${curSym}${Number(quote.price).toFixed(2)}` : dcfModel?.market_price ? `${curSym}${Number(dcfModel.market_price).toFixed(2)}` : '';
                const status = await triggerNativeShare({
                  title: `${sym} (${comp}) — Finding Alpha`,
                  text: `Analyze ${sym} (${comp}${px ? `, ${px}` : ''}) fundamentals, 3-Statement DCF & Buffet Screen on Finding Alpha:`,
                  url: getPublicShareUrl(`/stock/${encodeURIComponent(sym)}`),
                });
                if (status === 'unsupported') {
                  setShowShareModal(true);
                }
              }}
              className="p-2.5 bg-[#161f30] hover:bg-blue-600 hover:text-white text-blue-300 border border-[#243049] rounded-md transition-colors"
              title="Share Stock Analysis"
              aria-label="Share Stock Analysis"
            >
              <Share2 className="w-4 h-4" />
            </button>

            <button
              onClick={() => setShowWlModal(true)}
              className="p-2.5 bg-[#161f30] hover:bg-blue-600 hover:text-white text-slate-300 border border-[#243049] rounded-md transition-colors"
              title="Add to Watchlist"
            >
              <Bookmark className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Quick Fundamental Ribbon */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2 mt-5 pt-4 border-t border-[#1a2233] text-xs font-mono">
          <div>
            <div className="text-[10px] text-slate-500">MKT CAP</div>
            <div className="font-semibold text-slate-200">{formatLarge(quote?.market_cap || dcfModel?.market_cap)}</div>
            {dcfModel?.buffet_layers?.market_cap_segment?.segment && (
              <div className="text-[10px] text-blue-300">{dcfModel.buffet_layers.market_cap_segment.segment}</div>
            )}
          </div>
          <div>
            <div className="text-[10px] text-slate-500">P/E (TTM)</div>
            <div className="font-semibold text-slate-200">{quote?.pe || '--'}</div>
          </div>
          <div>
            <div className="text-[10px] text-slate-500">FWD P/E</div>
            <div className="font-semibold text-slate-200">{quote?.forward_pe || '--'}</div>
          </div>
          <div>
            <div className="text-[10px] text-slate-500">PEG</div>
            <div className="font-semibold text-slate-200">{quote?.peg || '--'}</div>
          </div>
          <div>
            <div className="text-[10px] text-slate-500">ROE</div>
            <div className="font-semibold text-slate-200">{quote?.roe ? `${quote.roe}%` : '--'}</div>
          </div>
          <div>
            <div className="text-[10px] text-slate-500">RSI(14)</div>
            <div className="font-semibold text-slate-200">{quote?.rsi_14 || '--'}</div>
          </div>
          <div>
            <div className="text-[10px] text-slate-500">52W HIGH</div>
            <div className="font-semibold text-slate-200">{quote?.w52_high || '--'}</div>
          </div>
          <div>
            <div className="text-[10px] text-slate-500">DIV YIELD</div>
            <div className="font-semibold text-slate-200">{quote?.dividend_ttm || '--'}</div>
          </div>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex border-b border-[#1f293d] gap-2 overflow-x-auto pb-1 font-mono text-xs">
        {[
          { id: 'chart', label: 'Price Chart', icon: BarChart },
          { id: 'fundamentals', label: 'Fundamentals', icon: FileText },
          { id: 'sec_valuation', label: '3-Stmt DCF & Audit', icon: Shield },
          { id: 'statements', label: 'Financials', icon: FileText },
          { id: 'options', label: 'Options & GEX Flow', icon: Layers },
          { id: 'insider', label: 'Insider Trades', icon: Users },
          { id: 'news', label: 'Stock News', icon: Newspaper },
        ].map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-t font-semibold transition-colors border-b-2 ${
                activeTab === tab.id
                  ? 'border-blue-500 text-blue-400 bg-[#111622]'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: PRICE CHART */}
      {activeTab === 'chart' && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3 bg-[#111622] p-2.5 rounded-lg border border-[#1f293d]">
            <div className="flex items-center gap-1">
              {PERIOD_BUTTONS.map((btn) => (
                <button
                  key={btn.label}
                  onClick={() => handlePeriodChange(btn.period, btn.interval)}
                  className={`px-2.5 py-1 text-xs font-mono rounded transition-colors ${
                    selectedPeriod === btn.period
                      ? 'bg-blue-600 text-white font-bold'
                      : 'text-slate-400 hover:text-white hover:bg-[#161f30]'
                  }`}
                >
                  {btn.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-2 text-xs font-mono">
              <span className="text-slate-500">STYLE:</span>
              <button
                onClick={() => setChartType('candlestick')}
                className={`px-2 py-0.5 rounded ${
                  chartType === 'candlestick' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                Candles
              </button>
              <button
                onClick={() => setChartType('line')}
                className={`px-2 py-0.5 rounded ${
                  chartType === 'line' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                Line
              </button>
            </div>
          </div>

          <div className="h-[460px] w-full">
            <PriceChart data={history} ticker={ticker.toUpperCase()} chartType={chartType} />
          </div>
        </div>
      )}

      {/* TAB 2: FUNDAMENTALS DETAIL */}
      {activeTab === 'fundamentals' && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 font-mono text-xs">
          {/* Valuation */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
            <h3 className="font-bold text-slate-100 uppercase tracking-wider text-xs border-b border-[#1a2233] pb-2 text-blue-400">
              Valuation Metrics
            </h3>
            <div className="space-y-2">
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Market Capitalization</span>
                <span className="text-slate-200">{formatLarge(quote?.market_cap)}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Enterprise Value</span>
                <span className="text-slate-200">{formatLarge(quote?.enterprise_value)}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">P/E Ratio (TTM)</span>
                <span className="text-slate-200">{quote?.pe || '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Forward P/E</span>
                <span className="text-slate-200">{quote?.forward_pe || '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">PEG Ratio</span>
                <span className="text-slate-200">{quote?.peg || '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Price to Sales (P/S)</span>
                <span className="text-slate-200">{quote?.ps || '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Price to Book (P/B)</span>
                <span className="text-slate-200">{quote?.pb || '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">EV / EBITDA</span>
                <span className="text-slate-200">{quote?.ev_ebitda || '--'}</span>
              </div>
            </div>
          </div>

          {/* Profitability & Returns */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
            <h3 className="font-bold text-slate-100 uppercase tracking-wider text-xs border-b border-[#1a2233] pb-2 text-emerald-400">
              Profitability & Margins
            </h3>
            <div className="space-y-2">
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Gross Margin</span>
                <span className="text-slate-200">{quote?.gross_margin ? `${quote.gross_margin}%` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Operating Margin</span>
                <span className="text-slate-200">{quote?.oper_margin ? `${quote.oper_margin}%` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Net Profit Margin</span>
                <span className="text-slate-200">{quote?.profit_margin ? `${quote.profit_margin}%` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Return on Equity (ROE)</span>
                <span className="text-slate-200">{quote?.roe ? `${quote.roe}%` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Return on Assets (ROA)</span>
                <span className="text-slate-200">{quote?.roa ? `${quote.roa}%` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Return on Invested Capital</span>
                <span className="text-slate-200">{quote?.roic ? `${quote.roic}%` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">EPS (TTM)</span>
                <span className="text-slate-200">{quote?.eps_ttm != null ? `${curSym}${quote.eps_ttm}` : '--'}</span>
              </div>
            </div>
          </div>

          {/* Financial Health & Balance Sheet */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
            <h3 className="font-bold text-slate-100 uppercase tracking-wider text-xs border-b border-[#1a2233] pb-2 text-indigo-400">
              Balance Sheet & Health
            </h3>
            <div className="space-y-2">
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Current Ratio</span>
                <span className="text-slate-200">{quote?.current_ratio || '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Quick Ratio</span>
                <span className="text-slate-200">{quote?.quick_ratio || '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Debt to Equity</span>
                <span className="text-slate-200">{quote?.debt_eq || '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Total Cash / Share</span>
                <span className="text-slate-200">{quote?.cash_sh != null ? `${curSym}${quote.cash_sh}` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Book Value / Share</span>
                <span className="text-slate-200">{quote?.book_sh != null ? `${curSym}${quote.book_sh}` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Short Float %</span>
                <span className="text-slate-200">{quote?.short_float ? `${quote.short_float}%` : '--'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#161f30]">
                <span className="text-slate-400">Beta</span>
                <span className="text-slate-200">{quote?.beta || '--'}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2B: LINKED 3-STATEMENT DCF, WACC, AUDIT GATE & MOAT */}
      {activeTab === 'sec_valuation' && (
        <div className="space-y-5 font-mono text-xs">
          {/* Header: Data Verification Badge, Currency Toggle & Model Controls */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <Shield className="w-4 h-4 text-amber-400" />
                <span className="font-bold text-slate-100 uppercase">
                  Linked 3-Statement DCF &amp; Accounting Audit Gate
                </span>
                {dcfModel?.verification_badge && (
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                    dcfModel.verification_badge.status === 'VERIFIED'
                      ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                      : dcfModel.verification_badge.status === 'PARTIAL'
                      ? 'bg-amber-500/10 text-amber-300 border-amber-500/30'
                      : 'bg-rose-500/10 text-rose-400 border-rose-500/30'
                  }`}>
                    {dcfModel.verification_badge.status} · {dcfModel.verification_badge.filing_source}
                  </span>
                )}
                <span className="px-2 py-0.5 rounded text-[10px] bg-blue-500/10 text-blue-300 border border-blue-500/30 font-bold">
                  {activeCurrency} ({curSym})
                </span>
              </div>
              {dcfModel?.verification_badge && (
                <div className="text-[11px] text-slate-400 flex flex-wrap gap-x-3 gap-y-1">
                  <span>ID: <strong className="text-slate-200">{dcfModel.cik_or_isin || '--'}</strong></span>
                  <span>Filed: <strong className="text-slate-200">{dcfModel.verification_badge.latest_filing_date || '--'}</strong></span>
                  <span>Balance Sheet: <strong className="text-emerald-400">{dcfModel.verification_badge.balance_sheet_check}</strong></span>
                  <span>Cash Flow: <strong className="text-emerald-400">{dcfModel.verification_badge.cash_flow_check}</strong></span>
                  <span>Units/Splits: <strong className="text-sky-300">{dcfModel.verification_badge.unit_split_check}</strong></span>
                </div>
              )}
              {dcfModel?.verification_badge?.unit_split_note && (
                <div className="text-[10px] text-slate-500">{dcfModel.verification_badge.unit_split_note}</div>
              )}
            </div>

            <div className="flex flex-wrap items-end gap-2.5">
              <label
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded border text-xs font-semibold cursor-pointer select-none ${
                  includeDcf
                    ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                    : 'bg-[#161f30] border-[#243049] text-slate-400'
                }`}
              >
                <input
                  type="checkbox"
                  checked={includeDcf}
                  onChange={(e) => setIncludeDcf(e.target.checked)}
                  className="rounded border-slate-600 bg-[#0d1220] text-amber-500"
                />
                Include 3-Stmt DCF Model
              </label>
              {isIndiaTicker && (
                <div>
                  <label className="block text-[9px] text-slate-500 mb-0.5">INR DISPLAY</label>
                  <div className="flex bg-[#161f30] rounded border border-[#243049] p-0.5 text-[10px]">
                    <button
                      type="button"
                      onClick={() => setInrUnit('Cr')}
                      className={`px-2 py-0.5 rounded font-bold ${inrUnit === 'Cr' ? 'bg-orange-600 text-white' : 'text-slate-400'}`}
                    >
                      ₹ Cr
                    </button>
                    <button
                      type="button"
                      onClick={() => setInrUnit('M')}
                      className={`px-2 py-0.5 rounded font-bold ${inrUnit === 'M' ? 'bg-orange-600 text-white' : 'text-slate-400'}`}
                    >
                      ₹ M
                    </button>
                  </div>
                </div>
              )}
              {includeDcf && (
                <>
                  <div>
                    <label className="block text-[9px] text-slate-500 mb-0.5">WACC % (AUTO {dcfModel?.wacc_breakdown?.wacc_pct ?? '--'}%)</label>
                    <input
                      type="number"
                      step={0.25}
                      placeholder="Auto"
                      value={waccOverride}
                      onChange={(e) => setWaccOverride(e.target.value)}
                      className="w-24 bg-[#161f30] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
                    />
                  </div>
                  <div>
                    <label className="block text-[9px] text-slate-500 mb-0.5">TERM G %</label>
                    <input
                      type="number"
                      step={0.25}
                      placeholder={String(dcfModel?.wacc_breakdown?.terminal_growth_pct ?? '3.0')}
                      value={termGOverride}
                      onChange={(e) => setTermGOverride(e.target.value)}
                      className="w-20 bg-[#161f30] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
                    />
                  </div>
                  <div>
                    <label className="block text-[9px] text-slate-500 mb-0.5">EXIT EV/EBITDA</label>
                    <input
                      type="number"
                      step={0.5}
                      placeholder={String(dcfModel?.wacc_breakdown?.exit_ebitda_multiple ?? '14')}
                      value={exitMultOverride}
                      onChange={(e) => setExitMultOverride(e.target.value)}
                      className="w-24 bg-[#161f30] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => loadThreeStatementDcf(false, true)}
                    className="px-3 py-1.5 rounded bg-[#1c263b] hover:bg-[#253350] border border-[#2f4063] text-slate-200 text-xs font-semibold"
                  >
                    Apply
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={handleResyncDcf}
                disabled={resyncingDcf}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-300 text-xs font-semibold disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${resyncingDcf ? 'animate-spin' : ''}`} />
                Re-sync &amp; Recalculate
              </button>
            </div>
          </div>

          {dcfLoading && !dcfModel ? (
            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-12 text-center text-slate-400">
              <RefreshCw className="w-6 h-6 animate-spin text-blue-400 mx-auto mb-2" />
              Fetching filings, running accounting audit gate &amp; building linked 3-Statement DCF...
            </div>
          ) : dcfError ? (
            <div className="bg-rose-950/20 border border-rose-500/30 rounded-lg p-6 text-center space-y-2">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded bg-rose-500/15 border border-rose-500/30 text-rose-300 font-bold">
                <AlertCircle className="w-4 h-4" /> Financial Statements Unavailable
              </div>
              <p className="text-slate-300">{dcfError}</p>
            </div>
          ) : dcfModel ? (
            <>
              {/* 4 KPI Cards: Blended IV, MoS, WACC, Moat */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                {includeDcf ? (
                  <>
                    <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
                      <div className="text-[10px] text-slate-400 uppercase">Blended 3-Stmt Intrinsic Value</div>
                      <div className="flex items-center gap-2 mt-1 flex-wrap">
                        <span className="text-2xl font-black text-amber-300">
                          {dcfModel.dcf_valuation?.intrinsic_value_per_share != null
                            ? `${curSym}${Number(dcfModel.dcf_valuation.intrinsic_value_per_share).toFixed(2)}`
                            : 'N/A'}
                        </span>
                        {dcfModel.buffet_layers?.valuation?.verdict && (
                          <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                            dcfModel.buffet_layers.valuation.verdict === 'UNDERVALUED'
                              ? 'bg-emerald-950/70 text-emerald-400 border-emerald-500/40'
                              : dcfModel.buffet_layers.valuation.verdict === 'FAIRLY VALUED'
                              ? 'bg-amber-950/70 text-amber-300 border-amber-500/40'
                              : dcfModel.buffet_layers.valuation.verdict === 'OVERVALUED'
                              ? 'bg-rose-950/70 text-rose-400 border-rose-500/40'
                              : 'bg-slate-800 text-slate-400 border-slate-700'
                          }`}>
                            {dcfModel.buffet_layers.valuation.verdict}
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-400 mt-1">
                        {dcfModel.buffet_layers?.valuation?.label || `${dcfModel.dcf_valuation?.iv_method} · Price ${curSym}${dcfModel.market_price?.toFixed(2) ?? '--'}`}
                      </div>
                    </div>

                    <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
                      <div className="text-[10px] text-slate-400 uppercase">Margin of Safety</div>
                      <div className={`text-2xl font-black mt-1 ${
                        (dcfModel.dcf_valuation?.margin_of_safety_pct ?? -999) >= 30
                          ? 'text-emerald-400'
                          : (dcfModel.dcf_valuation?.margin_of_safety_pct ?? -999) >= 0
                          ? 'text-amber-300'
                          : 'text-rose-400'
                      }`}>
                        {dcfModel.dcf_valuation?.margin_of_safety_pct != null
                          ? `${dcfModel.dcf_valuation.margin_of_safety_pct.toFixed(1)}%`
                          : 'N/A'}
                      </div>
                      <div className="text-[10px] text-slate-500 mt-1">
                        Buy Zone (30% MoS): {dcfModel.dcf_valuation?.buy_zone_max ? `${curSym}${dcfModel.dcf_valuation.buy_zone_max.toFixed(2)}` : 'N/A'}
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="col-span-2 bg-[#111622] border border-[#243049] rounded-lg p-4 flex flex-col justify-center">
                    <div className="text-[10px] text-amber-300 font-bold uppercase">3-Statement DCF Model Excluded</div>
                    <div className="text-xs text-slate-300 mt-1">
                      Viewing fundamental ratios, accounting audit gate, and business quality only. Re-enable &ldquo;Include 3-Stmt DCF Model&rdquo; above to show Intrinsic Value &amp; Margin of Safety.
                    </div>
                  </div>
                )}

                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
                  <div className="text-[10px] text-slate-400 uppercase">Market-Specific WACC</div>
                  <div className="text-2xl font-black text-sky-400 mt-1">
                    {dcfModel.wacc_breakdown?.wacc_pct != null ? `${dcfModel.wacc_breakdown.wacc_pct}%` : 'N/A'}
                  </div>
                  <div className="text-[10px] text-slate-500 mt-1">
                    Rf {dcfModel.wacc_breakdown?.risk_free_rate_pct}% ({dcfModel.wacc_breakdown?.risk_free_source}) · β {dcfModel.wacc_breakdown?.beta}
                  </div>
                </div>

                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
                  <div className="text-[10px] text-slate-400 uppercase">Moat &amp; Buffet Pipeline</div>
                  <div className={`text-2xl font-black mt-1 ${
                    (dcfModel.buffet_layers?.pipeline_stage ?? 0) >= 2
                      ? 'text-emerald-400'
                      : (dcfModel.moat_analysis?.moat_score ?? 0) >= 7
                      ? 'text-amber-300'
                      : 'text-slate-200'
                  }`}>
                    {dcfModel.moat_analysis?.moat_score ?? 0}/10 · Stage {dcfModel.buffet_layers?.pipeline_stage ?? 0}/3
                  </div>
                  <div className="flex flex-wrap items-center gap-1 mt-1 text-[9px]">
                    {(['layer1', 'layer2', 'layer3'] as const).map((lk, idx) => {
                      const st = dcfModel.buffet_layers?.[lk]?.status || 'NA';
                      const cls =
                        st === 'PASS'
                          ? 'bg-emerald-900/50 text-emerald-300 border-emerald-500/40'
                          : st === 'FAIL'
                          ? 'bg-rose-900/50 text-rose-300 border-rose-500/40'
                          : 'bg-amber-900/40 text-amber-300 border-amber-500/40';
                      return (
                        <span key={lk} className={`px-1.5 py-0.2 rounded border font-bold ${cls}`}>
                          L{idx + 1}:{st}
                        </span>
                      );
                    })}
                    <span className="text-slate-400 ml-1">{dcfModel.buffet_layers?.pipeline_label || ''}</span>
                  </div>
                </div>
              </div>

              {/* How We Calculated Intrinsic Value · Assumptions & Data Sources */}
              {includeDcf && dcfModel.valuation_methodology && (
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <FileText className="w-4 h-4 text-amber-400" />
                      <h3 className="font-bold text-slate-100 uppercase">
                        How We Calculated Intrinsic Value · Assumptions &amp; Data Sources
                      </h3>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-amber-950/60 text-amber-300 border border-amber-500/30 font-semibold">
                        {dcfModel.valuation_methodology.method_used}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowValuationAssumptions((v) => !v)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[10px] text-blue-300 font-semibold"
                    >
                      {showValuationAssumptions ? 'Collapse Assumptions & Sources' : 'Expand Assumptions & Sources'}
                      {showValuationAssumptions ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    </button>
                  </div>

                  {/* Plain-English Derivation Summary Callout */}
                  <div className="bg-[#0d1220] border border-[#25324b] rounded-md p-3 text-xs font-sans text-slate-200 leading-relaxed">
                    {dcfModel.valuation_methodology.summary_narrative}
                  </div>

                  {showValuationAssumptions && (
                    <div className="space-y-4">
                      {/* 5-Step Intrinsic Value Derivation */}
                      <div>
                        <div className="text-[10px] text-sky-400 font-bold uppercase tracking-wider mb-2">
                          5-Step Intrinsic Value Walk (Arithmetic &amp; Sources)
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-2.5">
                          {(dcfModel.valuation_methodology.steps || []).map((st: any) => (
                            <div
                              key={st.step}
                              className="bg-[#0d1220] border border-[#1f293d] rounded-md p-2.5 flex flex-col justify-between gap-2"
                            >
                              <div className="space-y-1">
                                <div className="flex items-center justify-between gap-1">
                                  <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-600/20 text-blue-300 border border-blue-500/30">
                                    STEP {st.step}
                                  </span>
                                  <span className="text-[8px] px-1 rounded bg-[#161f30] text-slate-400 border border-[#243049]">
                                    {st.tag}
                                  </span>
                                </div>
                                <div className="text-[11px] font-bold text-slate-100 leading-snug">{st.title}</div>
                                <div className="text-[9px] text-cyan-300/90 leading-snug">{st.formula}</div>
                                <div className="text-[10px] text-slate-400 font-sans leading-snug pt-0.5">{st.calculation}</div>
                              </div>
                              <div className="pt-1.5 border-t border-[#182032] space-y-1">
                                <div className="text-[11px] font-bold text-amber-300">{st.result}</div>
                                <div className="text-[9px] text-slate-500 leading-snug">Source: {st.sources}</div>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* Valuation Assumptions + Input Data Sources (2-Column Grid) */}
                      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
                        {/* Model Assumptions Table */}
                        <div className="bg-[#0d1220] border border-[#1f293d] rounded-md overflow-hidden">
                          <div className="px-3 py-2 bg-[#0b0f19] border-b border-[#1f293d] text-[10px] font-bold text-amber-300 uppercase">
                            Valuation Calculation Assumptions
                          </div>
                          <div className="overflow-x-auto">
                            <table className="w-full text-left text-[10px]">
                              <thead className="bg-[#0b0f19] text-slate-500 border-b border-[#161f30] uppercase">
                                <tr>
                                  <th className="py-1.5 px-2.5">Parameter</th>
                                  <th className="py-1.5 px-2.5">Value Used</th>
                                  <th className="py-1.5 px-2.5">Rule / Methodology &amp; Source</th>
                                  <th className="py-1.5 px-2.5 text-center">Tag</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-[#161f30]">
                                {(dcfModel.valuation_methodology.assumptions || []).map((a: any, idx: number) => (
                                  <tr key={idx} className="hover:bg-[#131a29]">
                                    <td className="py-1.5 px-2.5 font-semibold text-slate-200">{a.parameter}</td>
                                    <td className="py-1.5 px-2.5 text-amber-300 font-semibold whitespace-nowrap">{a.value}</td>
                                    <td className="py-1.5 px-2.5 text-slate-400">
                                      <div>{a.rule_or_source}</div>
                                      {a.data_source && <div className="text-[9px] text-cyan-300/80 mt-0.5">Src: {a.data_source}</div>}
                                    </td>
                                    <td className="py-1.5 px-2.5 text-center">
                                      <span className="text-[8px] px-1 py-0.5 rounded bg-[#161f30] text-slate-400 border border-[#243049] whitespace-nowrap">
                                        {a.tag}
                                      </span>
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>

                        {/* Raw Input Data Sources Audit Table */}
                        <div className="bg-[#0d1220] border border-[#1f293d] rounded-md overflow-hidden">
                          <div className="px-3 py-2 bg-[#0b0f19] border-b border-[#1f293d] text-[10px] font-bold text-emerald-400 uppercase">
                            Input Data Sources &amp; Exact XBRL / Ind-AS Tags
                          </div>
                          <div className="overflow-x-auto">
                            <table className="w-full text-left text-[10px]">
                              <thead className="bg-[#0b0f19] text-slate-500 border-b border-[#161f30] uppercase">
                                <tr>
                                  <th className="py-1.5 px-2.5">Input Number</th>
                                  <th className="py-1.5 px-2.5">Value</th>
                                  <th className="py-1.5 px-2.5">Source &amp; Tag / Series</th>
                                  <th className="py-1.5 px-2.5 text-right">As Of</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-[#161f30]">
                                {(dcfModel.valuation_methodology.data_sources || []).map((ds: any, idx: number) => (
                                  <tr key={idx} className="hover:bg-[#131a29]">
                                    <td className="py-1.5 px-2.5 font-semibold text-slate-200">{ds.input}</td>
                                    <td className="py-1.5 px-2.5 text-emerald-300 font-semibold">{ds.value}</td>
                                    <td className="py-1.5 px-2.5 text-slate-400">
                                      <div>{ds.source}</div>
                                      <div className="text-[9px] text-cyan-300/90 mt-0.5">{ds.tag_or_series}</div>
                                    </td>
                                    <td className="py-1.5 px-2.5 text-right text-slate-500 whitespace-nowrap">{ds.as_of}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Dual Terminal Value Bridge, WACC Build-up, and Historical Drivers */}
              <div className={`grid grid-cols-1 ${includeDcf ? 'lg:grid-cols-3' : 'lg:grid-cols-2'} gap-5`}>
                {/* EV -> Equity Bridge & Dual Terminal Cross-Check */}
                {includeDcf && (
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2">
                    <h3 className="font-bold text-amber-400 uppercase border-b border-[#1a2233] pb-2">
                      Dual Terminal Value &amp; EV Bridge
                    </h3>
                    {[
                      ['Perpetuity Growth IV / Sh', dcfModel.dcf_valuation?.intrinsic_value_perpetuity != null ? `${curSym}${dcfModel.dcf_valuation.intrinsic_value_perpetuity.toFixed(2)}` : 'N/A'],
                      ['Exit EV/EBITDA IV / Sh', dcfModel.dcf_valuation?.intrinsic_value_exit_multiple != null ? `${curSym}${dcfModel.dcf_valuation.intrinsic_value_exit_multiple.toFixed(2)}` : 'N/A'],
                      ['Graham Number / EPV', `${dcfModel.dcf_valuation?.graham_number != null ? `${curSym}${dcfModel.dcf_valuation.graham_number.toFixed(2)}` : 'N/A'} / ${dcfModel.dcf_valuation?.epv_value != null ? `${curSym}${dcfModel.dcf_valuation.epv_value.toFixed(2)}` : 'N/A'}`],
                      ['PV of 5Y Unlevered FCF', formatLarge(dcfModel.dcf_valuation?.pv_ufcf_5y)],
                      ['PV Terminal (Perp / Exit)', `${formatLarge(dcfModel.dcf_valuation?.pv_terminal_perp)} / ${formatLarge(dcfModel.dcf_valuation?.pv_terminal_exit)}`],
                      ['(+) Cash & Equivalents', formatLarge(dcfModel.dcf_valuation?.cash_and_equivalents)],
                      ['(-) Total Debt & Minority', `${formatLarge(dcfModel.dcf_valuation?.total_debt)} / ${formatLarge(dcfModel.dcf_valuation?.minority_interest)}`],
                      ['Diluted Shares', dcfModel.diluted_shares ? `${(dcfModel.diluted_shares / 1e6).toLocaleString(undefined, { maximumFractionDigits: 1 })}M` : '--'],
                    ].map(([lbl, val]) => (
                      <div key={lbl} className="flex justify-between py-1 border-b border-[#161f30] last:border-0">
                        <span className="text-slate-400">{lbl}</span>
                        <span className="text-slate-200 font-semibold">{val}</span>
                      </div>
                    ))}
                  </div>
                )}

                {/* Market-Specific WACC Build & Historical Drivers */}
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2">
                  <h3 className="font-bold text-sky-400 uppercase border-b border-[#1a2233] pb-2">
                    WACC Inputs &amp; 5Y Working Capital Drivers
                  </h3>
                  {[
                    ['Cost of Equity / Cost of Debt', `${dcfModel.wacc_breakdown?.cost_of_equity_pct}% / ${dcfModel.wacc_breakdown?.after_tax_cost_of_debt_pct}%`],
                    ['Equity / Debt Weight', `${dcfModel.wacc_breakdown?.equity_weight_pct}% / ${dcfModel.wacc_breakdown?.debt_weight_pct}%`],
                    ['5Y Avg Gross / EBITDA Margin', `${dcfModel.historical_baseline?.gross_margin_5y_pct}% / ${dcfModel.historical_baseline?.ebitda_margin_5y_pct}%`],
                    ['CapEx % / D&A % of Rev', `${dcfModel.historical_baseline?.capex_pct_revenue}% / ${dcfModel.historical_baseline?.da_pct_revenue}%`],
                    ['DSO / DIO / DPO (Days)', `${dcfModel.historical_baseline?.dso_days}d / ${dcfModel.historical_baseline?.dio_days}d / ${dcfModel.historical_baseline?.dpo_days}d`],
                    ['ROE / ROIC (5Y Avg)', `${dcfModel.historical_baseline?.roe_5y_avg_pct ?? '--'}% / ${dcfModel.historical_baseline?.roic_5y_avg_pct ?? '--'}%`],
                    ['Rev / NI CAGR (5Y)', `${dcfModel.historical_baseline?.revenue_cagr_5y_pct ?? '--'}% / ${dcfModel.historical_baseline?.net_income_cagr_5y_pct ?? '--'}%`],
                    ['Debt-to-Equity / Int. Cov', `${dcfModel.historical_baseline?.debt_to_equity ?? '--'} / ${dcfModel.historical_baseline?.interest_coverage ?? '--'}x`],
                  ].map(([lbl, val]) => (
                    <div key={lbl} className="flex justify-between py-1 border-b border-[#161f30] last:border-0">
                      <span className="text-slate-400">{lbl}</span>
                      <span className="text-slate-200 font-semibold">{val}</span>
                    </div>
                  ))}
                </div>

                {/* Market Cap Segment, Valuation Verdict & Economic Moat */}
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2.5">
                  <h3 className="font-bold text-emerald-400 uppercase border-b border-[#1a2233] pb-2">
                    Segment, Valuation &amp; Economic Moat
                  </h3>
                  <div className="space-y-1.5">
                    <div className="flex justify-between py-1 border-b border-[#161f30]">
                      <span className="text-slate-400">Market Cap Segment</span>
                      <span className="text-blue-300 font-semibold">
                        {dcfModel.buffet_layers?.market_cap_segment?.label || 'N/A'}
                      </span>
                    </div>
                    {dcfModel.buffet_layers?.market_cap_segment?.basis && (
                      <div className="text-[10px] text-slate-500">
                        {dcfModel.buffet_layers.market_cap_segment.basis}
                      </div>
                    )}
                    <div className="flex justify-between items-center py-1 border-b border-[#161f30]">
                      <span className="text-slate-400">Valuation Verdict</span>
                      <span className={`font-bold ${
                        dcfModel.buffet_layers?.valuation?.verdict === 'UNDERVALUED'
                          ? 'text-emerald-400'
                          : dcfModel.buffet_layers?.valuation?.verdict === 'FAIRLY VALUED'
                          ? 'text-amber-300'
                          : dcfModel.buffet_layers?.valuation?.verdict === 'OVERVALUED'
                          ? 'text-rose-400'
                          : 'text-slate-400'
                      }`}>
                        {dcfModel.buffet_layers?.valuation?.label || 'N/A'}
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-[#161f30]">
                      <span className="text-slate-400">Moat Classification</span>
                      <span className="text-amber-300 font-semibold">
                        {dcfModel.buffet_layers?.layer2?.moat_type || dcfModel.moat_analysis?.moat_type} ({dcfModel.moat_analysis?.moat_score ?? 0}/10)
                      </span>
                    </div>
                  </div>
                  {dcfModel.buffet_layers?.layer2?.moat_reason && (
                    <div className="text-[10px] text-slate-400">{dcfModel.buffet_layers.layer2.moat_reason}</div>
                  )}
                  {(dcfModel.moat_analysis?.moat_reasons || []).length > 0 && (
                    <div className="pt-1.5 border-t border-[#1a2233] text-[10px] text-emerald-300/90 space-y-0.5">
                      {dcfModel.moat_analysis.moat_reasons.map((r: string, i: number) => (
                        <div key={i}>• {r}</div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Buffet Layer 1 / 2 / 3 Pass Signal Panel */}
              {dcfModel.buffet_layers && (
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                  {/* Layer 1: Hard Filters */}
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2.5">
                    <div className="flex items-center justify-between border-b border-[#1a2233] pb-2">
                      <h3 className="font-bold text-blue-400 uppercase flex items-center gap-1.5">
                        <Shield className="w-4 h-4" /> Layer 1: Hard Filters
                      </h3>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                        dcfModel.buffet_layers.layer1?.status === 'PASS'
                          ? 'bg-emerald-900/40 text-emerald-400 border-emerald-500/30'
                          : dcfModel.buffet_layers.layer1?.status === 'FAIL'
                          ? 'bg-rose-900/40 text-rose-400 border-rose-500/30'
                          : 'bg-amber-900/40 text-amber-300 border-amber-500/30'
                      }`}>
                        {dcfModel.buffet_layers.layer1?.status} ({dcfModel.buffet_layers.layer1?.counts?.passed}/{dcfModel.buffet_layers.layer1?.counts?.total})
                      </span>
                    </div>
                    <div className="divide-y divide-[#161f30]">
                      {(dcfModel.buffet_layers.layer1?.checks || []).map((c: any) => (
                        <div key={c.key} className="py-1.5">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <div className="text-slate-200 font-medium">
                                {c.label}{' '}
                                <span className="text-[8px] px-1 rounded bg-[#161f30] text-slate-500 border border-[#243049]">
                                  {c.tag}
                                </span>
                              </div>
                              {c.note && <div className="text-[10px] text-slate-500 mt-0.5">{c.note}</div>}
                            </div>
                            <div className="text-right shrink-0 flex items-center gap-2">
                              <div>
                                <div className="text-slate-100 font-semibold">{c.display}</div>
                                {c.threshold && c.threshold !== '-' && (
                                  <div className="text-[9px] text-slate-500">vs {c.threshold}</div>
                                )}
                              </div>
                              <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                                c.status === 'PASS'
                                  ? 'bg-emerald-900/40 text-emerald-400 border-emerald-500/30'
                                  : c.status === 'FAIL'
                                  ? 'bg-rose-900/40 text-rose-400 border-rose-500/30'
                                  : 'bg-slate-800 text-slate-400 border-slate-700'
                              }`}>
                                {c.status}
                              </span>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Layer 2: Quality Scorecard */}
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2.5">
                    <div className="flex items-center justify-between border-b border-[#1a2233] pb-2">
                      <h3 className="font-bold text-amber-400 uppercase flex items-center gap-1.5">
                        <Layers className="w-4 h-4" /> Layer 2: Scorecard
                      </h3>
                      <div className="flex items-center gap-1.5">
                        {dcfModel.buffet_layers.layer2?.gated_by_layer1 && (
                          <span className="text-[9px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700">
                            Gated by L1
                          </span>
                        )}
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                          dcfModel.buffet_layers.layer2?.status === 'PASS'
                            ? 'bg-emerald-900/40 text-emerald-400 border-emerald-500/30'
                            : dcfModel.buffet_layers.layer2?.status === 'FAIL'
                            ? 'bg-rose-900/40 text-rose-400 border-rose-500/30'
                            : 'bg-amber-900/40 text-amber-300 border-amber-500/30'
                        }`}>
                          {dcfModel.buffet_layers.layer2?.status}
                        </span>
                      </div>
                    </div>
                    <div className="divide-y divide-[#161f30]">
                      {(dcfModel.buffet_layers.layer2?.checks || []).map((c: any) => (
                        <div key={c.key} className="py-1.5">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <div className="text-slate-200 font-medium">{c.label}</div>
                              {c.note && <div className="text-[10px] text-slate-500 mt-0.5">{c.note}</div>}
                            </div>
                            <div className="text-right shrink-0 flex items-center gap-2">
                              <div>
                                <div className="text-slate-100 font-semibold">{c.display}</div>
                                <div className="text-[9px] text-slate-500">vs {c.threshold}</div>
                              </div>
                              <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                                c.status === 'PASS'
                                  ? 'bg-emerald-900/40 text-emerald-400 border-emerald-500/30'
                                  : c.status === 'FAIL'
                                  ? 'bg-rose-900/40 text-rose-400 border-rose-500/30'
                                  : 'bg-slate-800 text-slate-400 border-slate-700'
                              }`}>
                                {c.status}
                              </span>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                    {dcfModel.buffet_layers.layer2?.technicals && (
                      <div className="pt-2 border-t border-[#1a2233] text-[10px] text-slate-400 space-y-1">
                        <div className="text-slate-300 font-bold">Technical Context ({dcfModel.buffet_layers.layer2.technicals.as_of})</div>
                        <div>
                          RSI(14): {dcfModel.buffet_layers.layer2.technicals.rsi14 ?? '--'} ({dcfModel.buffet_layers.layer2.technicals.label}) ·
                          MACD: {dcfModel.buffet_layers.layer2.technicals.macd_state ?? '--'} ·
                          Vol: {dcfModel.buffet_layers.layer2.technicals.volume_trend}
                        </div>
                        <div>
                          DMAs: 20D {curSym}{dcfModel.buffet_layers.layer2.technicals.sma20 ?? '--'} · 50D {curSym}{dcfModel.buffet_layers.layer2.technicals.sma50 ?? '--'} · 200D {curSym}{dcfModel.buffet_layers.layer2.technicals.sma200 ?? '--'}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Layer 3: Entry & Exit Signals */}
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2.5">
                    <div className="flex items-center justify-between border-b border-[#1a2233] pb-2">
                      <h3 className="font-bold text-emerald-400 uppercase flex items-center gap-1.5">
                        <Target className="w-4 h-4" /> Layer 3: Entry &amp; Exit
                      </h3>
                      <div className="flex items-center gap-1.5">
                        {dcfModel.buffet_layers.layer3?.gated_by_layer2 && (
                          <span className="text-[9px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700">
                            Gated by L2
                          </span>
                        )}
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                          dcfModel.buffet_layers.layer3?.status === 'PASS'
                            ? 'bg-emerald-900/40 text-emerald-400 border-emerald-500/30'
                            : dcfModel.buffet_layers.layer3?.status === 'FAIL'
                            ? 'bg-rose-900/40 text-rose-400 border-rose-500/30'
                            : 'bg-amber-900/40 text-amber-300 border-amber-500/30'
                        }`}>
                          {dcfModel.buffet_layers.layer3?.signal}
                        </span>
                      </div>
                    </div>
                    <div className="divide-y divide-[#161f30]">
                      {(dcfModel.buffet_layers.layer3?.checks || []).map((c: any) => (
                        <div key={c.key} className="py-1.5">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <div className="text-slate-200 font-medium">{c.label}</div>
                              {c.note && <div className="text-[10px] text-slate-500 mt-0.5">{c.note}</div>}
                            </div>
                            <div className="text-right shrink-0 flex items-center gap-2">
                              <div>
                                <div className="text-slate-100 font-semibold">{c.display}</div>
                                <div className="text-[9px] text-slate-500">vs {c.threshold}</div>
                              </div>
                              <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                                c.status === 'PASS'
                                  ? 'bg-emerald-900/40 text-emerald-400 border-emerald-500/30'
                                  : c.status === 'FAIL'
                                  ? 'bg-rose-900/40 text-rose-400 border-rose-500/30'
                                  : 'bg-slate-800 text-slate-400 border-slate-700'
                              }`}>
                                {c.status}
                              </span>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                    {dcfModel.buffet_layers.layer3?.levels?.available ? (
                      <div className="pt-2 border-t border-[#1a2233] space-y-1 text-[10px]">
                        <div className="flex justify-between">
                          <span className="text-slate-400">Entry Ref / Buy Zone Max</span>
                          <span className="text-slate-100 font-semibold">
                            {curSym}{dcfModel.buffet_layers.layer3.levels.entry_reference} / {curSym}{dcfModel.buffet_layers.layer3.levels.buy_zone_max}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-slate-400">Stop-Loss ({dcfModel.buffet_layers.layer3.levels.stop_method})</span>
                          <span className="text-rose-300 font-semibold">{curSym}{dcfModel.buffet_layers.layer3.levels.stop_loss}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-slate-400">Target 1 (0.85x) / Target 2 (1.0x)</span>
                          <span className="text-emerald-300 font-semibold">
                            {curSym}{dcfModel.buffet_layers.layer3.levels.target_1} / {curSym}{dcfModel.buffet_layers.layer3.levels.target_2}
                            {dcfModel.buffet_layers.layer3.levels.risk_reward_t1 ? ` (R:R ${dcfModel.buffet_layers.layer3.levels.risk_reward_t1})` : ''}
                          </span>
                        </div>
                        <div className="text-[9px] text-slate-500 pt-1">
                          {dcfModel.buffet_layers.layer3.levels.formulas?.exit}
                        </div>
                      </div>
                    ) : (
                      <div className="pt-2 border-t border-[#1a2233] text-[10px] text-slate-500">
                        {dcfModel.buffet_layers.layer3?.levels?.note || 'Levels unavailable'}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Linked 5-Year 3-Statement Forecast Table */}
              {includeDcf && (
              <div className="bg-[#111622] border border-[#1f293d] rounded-lg overflow-hidden">
                <div className="px-4 py-3 border-b border-[#1f293d] flex items-center justify-between">
                  <h3 className="font-bold text-slate-200 uppercase">Linked 5-Year 3-Statement Forecast ({activeCurrency})</h3>
                  <span className="text-[10px] text-slate-400">
                    NOPAT + D&amp;A - CapEx - ΔNWC · WACC {dcfModel.wacc_breakdown?.wacc_pct}%
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left">
                    <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] text-slate-400 uppercase">
                      <tr>
                        <th className="py-2 px-3">Year</th>
                        <th className="py-2 px-3 text-right">Growth</th>
                        <th className="py-2 px-3 text-right">Revenue</th>
                        <th className="py-2 px-3 text-right">EBITDA</th>
                        <th className="py-2 px-3 text-right">EBIT</th>
                        <th className="py-2 px-3 text-right">NOPAT</th>
                        <th className="py-2 px-3 text-right">D&amp;A</th>
                        <th className="py-2 px-3 text-right">CapEx</th>
                        <th className="py-2 px-3 text-right">ΔNWC</th>
                        <th className="py-2 px-3 text-right">PP&amp;E Net</th>
                        <th className="py-2 px-3 text-right text-emerald-400">Unlev. FCF</th>
                        <th className="py-2 px-3 text-right text-amber-300">PV(UFCF)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#161f30]">
                      {(dcfModel.forecast_3statement || []).map((row: any) => (
                        <tr key={row.year_label} className="hover:bg-[#141b2a]">
                          <td className="py-2 px-3 font-bold text-blue-400">{row.year_label}</td>
                          <td className="py-2 px-3 text-right text-slate-300">{row.growth_pct}%</td>
                          <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.revenue)}</td>
                          <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.ebitda)}</td>
                          <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.ebit)}</td>
                          <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.nopat)}</td>
                          <td className="py-2 px-3 text-right text-slate-400">{formatLarge(row.depreciation_amortization)}</td>
                          <td className="py-2 px-3 text-right text-slate-400">{formatLarge(row.capex)}</td>
                          <td className="py-2 px-3 text-right text-slate-400">{formatLarge(row.delta_nwc)}</td>
                          <td className="py-2 px-3 text-right text-slate-400">{formatLarge(row.ppe_net)}</td>
                          <td className="py-2 px-3 text-right font-semibold text-emerald-400">{formatLarge(row.unlevered_fcf)}</td>
                          <td className="py-2 px-3 text-right font-semibold text-amber-300">{formatLarge(row.present_value_ufcf)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              )}

              {/* Historical 3-Statement Audit Table + Expandable XBRL / Ind-AS Tag Provenance */}
              <div className="bg-[#111622] border border-[#1f293d] rounded-lg overflow-hidden">
                <div className="px-4 py-3 border-b border-[#1f293d] flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-slate-200 uppercase">Historical 3-Statement Audit Table</h3>
                    <span className="text-[10px] text-slate-500">
                      Every line audited for Balance Sheet equality (&le;0.5%) &amp; Cash Flow reconciliation before valuation
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAuditTags((v) => !v)}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[11px] text-blue-300 font-semibold"
                  >
                    {showAuditTags ? 'Hide Exact Tag Trace' : 'Inspect XBRL / Ind-AS Audit Tags'}
                    {showAuditTags ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left">
                    <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] text-slate-400 uppercase">
                      <tr>
                        <th className="py-2 px-3">FY</th>
                        <th className="py-2 px-3">Filed</th>
                        <th className="py-2 px-3 text-right">Revenue</th>
                        <th className="py-2 px-3 text-right">EBIT</th>
                        <th className="py-2 px-3 text-right">Net Inc</th>
                        <th className="py-2 px-3 text-right">Assets</th>
                        <th className="py-2 px-3 text-right">Equity</th>
                        <th className="py-2 px-3 text-right">OCF</th>
                        <th className="py-2 px-3 text-right">CapEx</th>
                        <th className="py-2 px-3 text-right">FCF</th>
                        <th className="py-2 px-3 text-right">ROIC%</th>
                        <th className="py-2 px-3 text-center">BS / CF Audit</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#161f30]">
                      {[...(dcfModel.historical_3statement_audit || [])].reverse().map((row: any) => {
                        const yrCheck = (dcfModel.verification_badge?.yearly_checks || []).find(
                          (c: any) => c.fiscal_year === row.fiscal_year
                        );
                        return (
                          <React.Fragment key={row.fiscal_year}>
                            <tr className="hover:bg-[#141b2a]">
                              <td className="py-2 px-3 font-bold text-blue-400">{row.fiscal_year}</td>
                              <td className="py-2 px-3 text-slate-400">{row.filed_date || row.end_date || '--'}</td>
                              <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.revenue)}</td>
                              <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.operating_income)}</td>
                              <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.net_income)}</td>
                              <td className="py-2 px-3 text-right text-slate-300">{formatLarge(row.total_assets)}</td>
                              <td className="py-2 px-3 text-right text-slate-300">{formatLarge(row.stockholders_equity)}</td>
                              <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.operating_cash_flow)}</td>
                              <td className="py-2 px-3 text-right text-slate-400">{formatLarge(row.capex)}</td>
                              <td className={`py-2 px-3 text-right font-semibold ${(row.free_cash_flow || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                                {formatLarge(row.free_cash_flow)}
                              </td>
                              <td className="py-2 px-3 text-right text-slate-200">{row.roic_pct != null ? `${row.roic_pct}%` : '--'}</td>
                              <td className="py-2 px-3 text-center text-[10px]">
                                <span className={yrCheck?.balance_sheet_status === 'PASS' ? 'text-emerald-400' : 'text-amber-300'}>
                                  BS:{yrCheck?.balance_sheet_status || '--'}
                                </span>
                                {' · '}
                                <span className={yrCheck?.cash_flow_status === 'PASS' ? 'text-emerald-400' : 'text-amber-300'}>
                                  CF:{yrCheck?.cash_flow_status || '--'}
                                </span>
                              </td>
                            </tr>
                            {showAuditTags && row.audit_tags && (
                              <tr className="bg-[#0b0f19]">
                                <td colSpan={12} className="px-4 py-2 text-[10px] text-slate-400">
                                  <div className="flex flex-wrap gap-x-4 gap-y-1">
                                    {Object.entries(row.audit_tags).map(([field, tag]: [string, any]) => (
                                      <span key={field}>
                                        <span className="text-slate-500">{field}:</span>{' '}
                                        <span className="text-cyan-300">{String(tag)}</span>
                                      </span>
                                    ))}
                                  </div>
                                </td>
                              </tr>
                            )}
                          </React.Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : null}
        </div>
      )}

      {/* TAB 3: FINANCIAL STATEMENTS */}
      {activeTab === 'statements' && (
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-4 font-mono text-xs">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1f293d] pb-3">
            <div className="flex items-center gap-2">
              <button
                onClick={() => setFinType('income')}
                className={`px-3 py-1 rounded ${
                  finType === 'income' ? 'bg-blue-600 text-white' : 'bg-[#161f30] text-slate-400'
                }`}
              >
                Income Statement
              </button>
              <button
                onClick={() => setFinType('balance')}
                className={`px-3 py-1 rounded ${
                  finType === 'balance' ? 'bg-blue-600 text-white' : 'bg-[#161f30] text-slate-400'
                }`}
              >
                Balance Sheet
              </button>
              <button
                onClick={() => setFinType('cash')}
                className={`px-3 py-1 rounded ${
                  finType === 'cash' ? 'bg-blue-600 text-white' : 'bg-[#161f30] text-slate-400'
                }`}
              >
                Cash Flow
              </button>
            </div>

            <div className="flex items-center gap-1 bg-[#161f30] p-0.5 rounded">
              <button
                onClick={() => setFinFreq('annual')}
                className={`px-2.5 py-0.5 rounded ${
                  finFreq === 'annual' ? 'bg-blue-600 text-white' : 'text-slate-400'
                }`}
              >
                Annual
              </button>
              <button
                onClick={() => setFinFreq('quarterly')}
                className={`px-2.5 py-0.5 rounded ${
                  finFreq === 'quarterly' ? 'bg-blue-600 text-white' : 'text-slate-400'
                }`}
              >
                Quarterly
              </button>
            </div>
          </div>

          {(() => {
            const statementKey =
              finType === 'income'
                ? finFreq === 'annual' ? 'income_statement' : 'income_statement_quarterly'
                : finType === 'balance'
                ? finFreq === 'annual' ? 'balance_sheet' : 'balance_sheet_quarterly'
                : finFreq === 'annual' ? 'cash_flow' : 'cash_flow_quarterly';

            const data = financials?.[statementKey];

            if (!data || Object.keys(data).length === 0) {
              return <div className="text-center py-12 text-slate-500">Loading financial statement from SEC reports...</div>;
            }

            const dates = Object.keys(data);
            const lineItems = Object.keys(data[dates[0]] || {});

            return (
              <div className="overflow-x-auto">
                <table className="w-full text-left">
                  <thead className="bg-[#0c101a] border-b border-[#1f293d] text-slate-400">
                    <tr>
                      <th className="py-2 px-3">Line Item</th>
                      {dates.map((d) => (
                        <th key={d} className="py-2 px-3 text-right">
                          {d}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#161f30]">
                    {lineItems.map((item) => (
                      <tr key={item} className="hover:bg-[#141b2a]">
                        <td className="py-2 px-3 text-slate-300 font-medium">{item}</td>
                        {dates.map((d) => {
                          const val = data[d]?.[item];
                          return (
                            <td key={d} className="py-2 px-3 text-right text-slate-200">
                              {val !== null && val !== undefined ? formatLarge(val) : '--'}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })()}
        </div>
      )}

      {/* TAB 4: ADVANCED OPTIONS & GEX FLOW */}
      {activeTab === 'options' && (
        <div className="space-y-4 font-mono text-xs">
          {/* Expiration Scope Selector */}
          <div className="flex flex-wrap items-center justify-between gap-3 bg-[#111622] p-3 rounded-lg border border-[#1f293d]">
            <div className="flex items-center gap-2">
              <span className="text-slate-400 text-[11px]">EXPIRATION SCOPE:</span>
              <button
                onClick={() => handleExpChange('all')}
                className={`px-2.5 py-1 rounded text-xs transition-colors ${
                  selectedExp === 'all' || selectedExp === 'ALL'
                    ? 'bg-blue-600 text-white font-bold'
                    : 'bg-[#161f30] text-slate-400 hover:text-white'
                }`}
              >
                All Active (Full Chain)
              </button>
              <select
                value={selectedExp === 'all' || selectedExp === 'ALL' ? '' : selectedExp}
                onChange={(e) => handleExpChange(e.target.value)}
                className="bg-[#161f30] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200 focus:outline-none"
              >
                <option value="" disabled>Specific Expiry...</option>
                {options?.expirations?.map((exp) => (
                  <option key={exp} value={exp} className="bg-[#111622] text-slate-200">
                    {exp}
                  </option>
                ))}
              </select>
            </div>
            <button
              onClick={() => handleExpChange(selectedExp)}
              disabled={optionsLoading}
              className="flex items-center gap-1 text-[11px] bg-[#161f30] hover:bg-[#202c44] text-slate-300 px-2 py-1 rounded border border-[#243049]"
            >
              <RefreshCw className={`w-3 h-3 ${optionsLoading ? 'animate-spin text-blue-400' : ''}`} />
              Recalculate GEX
            </button>
          </div>

          {/* 4 Hero Positioning KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3.5">
              <div className="text-[10px] text-slate-400 uppercase font-semibold">Net Gamma Exposure (Net GEX)</div>
              <div className={`text-xl font-bold mt-1 ${
                (optAnalytics?.net_gex || 0) >= 0 ? 'text-emerald-400' : 'text-rose-500'
              }`}>
                {optAnalytics?.net_gex !== undefined ? (optAnalytics.net_gex > 0 ? `+${optAnalytics.net_gex.toFixed(1)}` : optAnalytics.net_gex.toFixed(1)) : '--'}
              </div>
              <div className="text-[10px] text-slate-500 mt-1">
                {(optAnalytics?.net_gex || 0) >= 0 ? 'Long Gamma (Volatility Dampening)' : 'Short Gamma (Volatility Expanding)'}
              </div>
            </div>

            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3.5">
              <div className="text-[10px] text-emerald-400 uppercase font-semibold flex items-center gap-1">
                <ArrowUpRight className="w-3 h-3" />
                Call Wall Strike
              </div>
              <div className="text-xl font-bold text-white mt-1">
                ${optAnalytics?.call_wall ? optAnalytics.call_wall.toFixed(2) : '--'}
              </div>
              <div className="text-[10px] text-slate-400 mt-1">
                GEX: {optAnalytics?.call_wall_gex?.toFixed(1) || '--'} &bull; Resistance Ceiling
              </div>
            </div>

            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3.5">
              <div className="text-[10px] text-rose-400 uppercase font-semibold flex items-center gap-1">
                <ArrowDownRight className="w-3 h-3" />
                Put Wall Strike
              </div>
              <div className="text-xl font-bold text-white mt-1">
                ${optAnalytics?.put_wall ? optAnalytics.put_wall.toFixed(2) : '--'}
              </div>
              <div className="text-[10px] text-slate-400 mt-1">
                GEX: {optAnalytics?.put_wall_gex?.toFixed(1) || '--'} &bull; Support Floor
              </div>
            </div>

            <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3.5">
              <div className="text-[10px] text-indigo-400 uppercase font-semibold">Portfolio Greeks Feed</div>
              <div className="text-xs text-slate-200 mt-1 space-y-0.5">
                <div>Vega: <span className="text-indigo-400 font-bold">{optAnalytics?.total_vega?.toFixed(0) || '--'}</span></div>
                <div>Theta: <span className="text-rose-400 font-bold">{optAnalytics?.total_theta?.toFixed(0) || '--'}/day</span></div>
                <div>P/C Ratio: <span className="font-bold">{optAnalytics?.put_call_ratio ?? '--'}</span></div>
              </div>
            </div>
          </div>

          {/* Net GEX Bar Chart */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-slate-200 text-xs flex items-center gap-1.5">
                <BarChart2 className="w-4 h-4 text-blue-400" />
                Net GEX by Strike Price Profile
              </h3>
              <span className="text-[10px] text-slate-500">Green = Positive | Red = Negative</span>
            </div>

            {optAnalytics?.gex_by_strike && optAnalytics.gex_by_strike.length > 0 ? (
              <div className="h-44 flex items-center gap-1 overflow-x-auto px-2 relative border-t border-b border-[#1a2233]">
                <div className="absolute left-0 right-0 top-1/2 -translate-y-1/2 h-px bg-[#263550] z-0"></div>
                {optAnalytics.gex_by_strike.map((s) => {
                  const isCW = s.strike === optAnalytics.call_wall;
                  const isPW = s.strike === optAnalytics.put_wall;
                  const isPositive = s.net_gex >= 0;
                  const heightPct = Math.min((Math.abs(s.net_gex) / maxAbsGex) * 90, 95);

                  return (
                    <div
                      key={s.strike}
                      className="flex-1 min-w-[18px] max-w-[32px] h-full flex flex-col items-center relative group cursor-pointer z-10"
                      title={`Strike: $${s.strike} | Net GEX: ${s.net_gex.toFixed(2)}`}
                    >
                      <div className="flex-1 w-full flex items-end justify-center pb-0.5">
                        {isPositive && (
                          <div
                            className={`w-full rounded-t ${isCW ? 'bg-emerald-400 ring-2 ring-emerald-300' : 'bg-emerald-500'}`}
                            style={{ height: `${Math.max(heightPct, 5)}%` }}
                          />
                        )}
                      </div>
                      <span className={`text-[8px] leading-none my-0.5 ${
                        isCW ? 'text-emerald-400 font-bold' : isPW ? 'text-rose-400 font-bold' : 'text-slate-400'
                      }`}>
                        {s.strike}
                      </span>
                      <div className="flex-1 w-full flex items-start justify-center pt-0.5">
                        {!isPositive && (
                          <div
                            className={`w-full rounded-b ${isPW ? 'bg-rose-400 ring-2 ring-rose-300' : 'bg-rose-500'}`}
                            style={{ height: `${Math.max(heightPct, 5)}%` }}
                          />
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="text-center py-8 text-slate-500">Loading GEX distribution...</div>
            )}
          </div>

          {/* Active Chain Table */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 overflow-x-auto">
            <h3 className="font-bold text-slate-200 text-xs mb-3">Strike Positioning & Open Interest Matrix</h3>
            <table className="w-full text-left">
              <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] text-slate-400 uppercase">
                <tr>
                  <th className="py-2 px-2 text-right">Call OI</th>
                  <th className="py-2 px-2 text-right">Call GEX</th>
                  <th className="py-2 px-2 text-center bg-[#151d2e] font-bold text-blue-400">STRIKE</th>
                  <th className="py-2 px-2 text-left">Put GEX</th>
                  <th className="py-2 px-2 text-left">Put OI</th>
                  <th className="py-2 px-2 text-right font-bold">Net GEX</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#161f30]">
                {optAnalytics?.gex_by_strike?.slice(0, 35).map((s) => {
                  const isCW = s.strike === optAnalytics.call_wall;
                  const isPW = s.strike === optAnalytics.put_wall;

                  return (
                    <tr key={s.strike} className={`hover:bg-[#141b2a] ${
                      isCW ? 'bg-emerald-950/20' : isPW ? 'bg-rose-950/20' : ''
                    }`}>
                      <td className="py-1.5 px-2 text-right text-slate-300">{s.call_oi.toLocaleString()}</td>
                      <td className="py-1.5 px-2 text-right text-emerald-400">{s.call_gex.toFixed(2)}</td>
                      <td className="py-1.5 px-2 text-center font-bold bg-[#151d2e] text-slate-100 flex items-center justify-center gap-1">
                        ${s.strike}
                        {isCW && <span className="text-[8px] bg-emerald-500 text-slate-950 px-1 rounded">CW</span>}
                        {isPW && <span className="text-[8px] bg-rose-500 text-white px-1 rounded">PW</span>}
                      </td>
                      <td className="py-1.5 px-2 text-left text-rose-400">{s.put_gex.toFixed(2)}</td>
                      <td className="py-1.5 px-2 text-left text-slate-300">{s.put_oi.toLocaleString()}</td>
                      <td className={`py-1.5 px-2 text-right font-bold ${
                        s.net_gex >= 0 ? 'text-emerald-400' : 'text-rose-400'
                      }`}>
                        {s.net_gex > 0 ? `+${s.net_gex.toFixed(2)}` : s.net_gex.toFixed(2)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 5: INSIDER TRADES */}
      {activeTab === 'insider' && (
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 font-mono text-xs overflow-x-auto">
          <h3 className="font-bold text-slate-200 text-xs mb-3">SEC Form 4 Insider Transactions</h3>
          <table className="w-full text-left">
            <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] text-slate-400 uppercase">
              <tr>
                <th className="py-2 px-3">Date</th>
                <th className="py-2 px-3">Insider</th>
                <th className="py-2 px-3">Relationship</th>
                <th className="py-2 px-3">Transaction</th>
                <th className="py-2 px-3 text-right">Cost</th>
                <th className="py-2 px-3 text-right"># Shares</th>
                <th className="py-2 px-3 text-right">Value ($)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#161f30]">
              {insiders.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-8 text-slate-500">
                    No recent insider transactions reported.
                  </td>
                </tr>
              ) : (
                insiders.map((item, idx) => {
                  const isBuy = String(item['Transaction']).toLowerCase().includes('buy');
                  return (
                    <tr key={idx} className="hover:bg-[#141b2a]">
                      <td className="py-2 px-3 text-slate-400">{item['Date']}</td>
                      <td className="py-2 px-3 font-semibold text-slate-200">{item['Insider Trading']}</td>
                      <td className="py-2 px-3 text-slate-400">{item['Relationship']}</td>
                      <td className={`py-2 px-3 font-bold ${isBuy ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {item['Transaction']}
                      </td>
                      <td className="py-2 px-3 text-right text-slate-300">${item['Cost']}</td>
                      <td className="py-2 px-3 text-right text-slate-300">{item['#Shares']}</td>
                      <td className="py-2 px-3 text-right text-slate-200">${item['Value ($)']}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* TAB 6: STOCK NEWS */}
      {activeTab === 'news' && (
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 font-mono text-xs space-y-3">
          <h3 className="font-bold text-slate-200 text-xs mb-3">Headlines for {ticker.toUpperCase()}</h3>
          <div className="space-y-2">
            {news.length === 0 ? (
              <div className="text-center py-8 text-slate-500">Loading recent articles...</div>
            ) : (
              news.map((item, idx) => (
                <div
                  key={idx}
                  className="p-3 bg-[#141b2a] hover:bg-[#1a2336] rounded border border-[#1f293d] flex items-start justify-between gap-3 transition-colors"
                >
                  <div>
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium text-slate-200 hover:text-blue-400 flex items-center gap-1.5"
                    >
                      {item.title}
                      <ExternalLink className="w-3 h-3 text-slate-500" />
                    </a>
                    <div className="text-[10px] text-slate-500 mt-1 flex items-center gap-2">
                      <span>{item.source}</span>
                      <span>•</span>
                      <span>{item.date}</span>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {showWlModal && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-5 max-w-sm w-full space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-white">Add {ticker.toUpperCase()} to Watchlist</h3>
              <button
                onClick={() => setShowWlModal(false)}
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
                  onClick={() => handleAddToWatchlist(wl.id)}
                  className="w-full text-left px-3 py-2 bg-[#161f30] hover:bg-blue-600 hover:text-white rounded text-xs font-mono text-slate-200 transition-colors"
                >
                  {wl.name}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
      <ShareModal
        isOpen={showShareModal}
        onClose={() => setShowShareModal(false)}
        title={`${ticker.toUpperCase()} (${dcfModel?.company_name || quote?.company || ticker.toUpperCase()}) — Finding Alpha`}
        text={`Analyze ${ticker.toUpperCase()} (${dcfModel?.company_name || quote?.company || ticker.toUpperCase()}) fundamentals, 3-Statement DCF & Buffet Screen on Finding Alpha:`}
        path={`/stock/${encodeURIComponent(ticker.toUpperCase())}`}
      />
    </div>
  );
};
