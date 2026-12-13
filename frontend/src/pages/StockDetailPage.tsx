import React, { useEffect, useState, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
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
  Share2,
  Lock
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
  const { isPro, openLoginModal } = useAuth();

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

      api.getWatchlists().then(setWatchlists).catch(() => {});

      if (isPro) {
        api.getFinancials(ticker).then(setFinancials).catch(() => {});
        api.getOptionsChain(ticker, 'all').then((data) => {
          setOptions(data);
          if (data.selected_expiration) setSelectedExp(data.selected_expiration);
        }).catch(() => {});
        api.getStockNews(ticker).then(setNews).catch(() => {});
        api.getStockInsider(ticker).then(setInsiders).catch(() => {});
      } else {
        setFinancials(null);
        setOptions(null);
        setNews([]);
        setInsiders([]);
      }
    } catch (err) {
      console.error('Failed to load stock data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStockData();
  }, [ticker, isPro]);

  const isDesktopInit = typeof window !== 'undefined' ? window.innerWidth >= 768 : true;
  const [dcfModel, setDcfModel] = useState<any>(null);
  const [dcfLoading, setDcfLoading] = useState(false);
  const [dcfError, setDcfError] = useState<string | null>(null);
  const [resyncingDcf, setResyncingDcf] = useState(false);
  const [thesisData, setThesisData] = useState<any>(null);
  const [thesisLoading, setThesisLoading] = useState(false);
  const [showMoatRubric, setShowMoatRubric] = useState(false);
  const [inrUnit, setInrUnit] = useState<'Cr' | 'M'>('Cr');
  const [showAuditTags, setShowAuditTags] = useState(false);
  const [showValuationAssumptions, setShowValuationAssumptions] = useState(isDesktopInit);
  const [showDriverComparison, setShowDriverComparison] = useState(isDesktopInit);
  const [showWaccBuild, setShowWaccBuild] = useState(isDesktopInit);
  const [showResearchQualityDetails, setShowResearchQualityDetails] = useState(isDesktopInit);
  const [showFilingThesis, setShowFilingThesis] = useState(isDesktopInit);
  const [includeDcf, setIncludeDcf] = useState(true);
  const [waccOverride, setWaccOverride] = useState<string>('');
  const [termGOverride, setTermGOverride] = useState<string>('');
  const [exitMultOverride, setExitMultOverride] = useState<string>('');
  const [rfOverride, setRfOverride] = useState<string>('');
  const [betaOverride, setBetaOverride] = useState<string>('');
  const [erpOverride, setErpOverride] = useState<string>('');
  const [kdOverride, setKdOverride] = useState<string>('');
  const [debtWeightOverride, setDebtWeightOverride] = useState<string>('');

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
        if (rfOverride.trim() && !isNaN(Number(rfOverride))) {
          params.rf = Number(rfOverride) / 100;
        }
        if (betaOverride.trim() && !isNaN(Number(betaOverride))) {
          params.beta = Number(betaOverride);
        }
        if (erpOverride.trim() && !isNaN(Number(erpOverride))) {
          params.erp = Number(erpOverride) / 100;
        }
        if (kdOverride.trim() && !isNaN(Number(kdOverride))) {
          params.cost_of_debt = Number(kdOverride) / 100;
        }
        if (debtWeightOverride.trim() && !isNaN(Number(debtWeightOverride))) {
          params.debt_weight = Number(debtWeightOverride) / 100;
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

  const handleResetOverrides = async () => {
    setWaccOverride('');
    setTermGOverride('');
    setExitMultOverride('');
    setRfOverride('');
    setBetaOverride('');
    setErpOverride('');
    setKdOverride('');
    setDebtWeightOverride('');
    await loadThreeStatementDcf(false, false);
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
      setRfOverride('');
      setBetaOverride('');
      setErpOverride('');
      setKdOverride('');
      setDebtWeightOverride('');
      setToast(`Re-synced ${ticker.toUpperCase()} 3-Statement DCF & reconciliation checks`);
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
    setRfOverride('');
    setBetaOverride('');
    setErpOverride('');
    setKdOverride('');
    setDebtWeightOverride('');
    if (!isPro) {
      setDcfModel(null);
      setDcfError(null);
      setThesisData(null);
      setThesisLoading(false);
      setActiveTab('chart');
      return;
    }
    loadThreeStatementDcf(false, false);
    setThesisLoading(true);
    api.getFilingThesis(ticker)
      .then(setThesisData)
      .catch(() => setThesisData(null))
      .finally(() => setThesisLoading(false));
  }, [ticker, isPro]);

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
    <div className="p-3.5 sm:p-6 space-y-5 sm:space-y-6 max-w-7xl mx-auto overflow-x-clip">
      {toast && (
        <div className="fixed top-16 right-4 sm:right-6 z-50 bg-emerald-600 text-white px-4 py-2 rounded shadow-lg text-xs font-mono flex items-center gap-2 max-w-[calc(100vw-2rem)]">
          <Check className="w-4 h-4 shrink-0" />
          <span className="truncate">{toast}</span>
        </div>
      )}

      {/* Stock Header Card */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 sm:p-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2.5 sm:gap-3 flex-wrap">
              <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-white font-mono">
                {ticker.toUpperCase()}
              </h1>
              <span className="text-sm text-slate-300 font-medium break-words">{dcfModel?.company_name || quote?.company || 'Loading...'}</span>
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

            <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 mt-2.5 text-xs font-mono text-slate-400">
              <span>{quote?.exchange || 'MARKET'}</span>
              {isPro ? (
                <>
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
                </>
              ) : (
                <>
                  <span>•</span>
                  <span>{quote?.currency || activeCurrency}</span>
                  <span>•</span>
                  <span className="text-amber-300">BASE PUBLIC PREVIEW</span>
                </>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between sm:justify-end gap-3.5 shrink-0">
            <div className="text-left sm:text-right">
              <div className="text-2xl sm:text-3xl font-bold font-mono text-white">
                {quote?.price ? `${curSym}${Number(quote.price).toFixed(2)}` : dcfModel?.market_price ? `${curSym}${Number(dcfModel.market_price).toFixed(2)}` : '--'}
              </div>
              <div
                className={`text-xs font-mono font-semibold flex items-center sm:justify-end gap-1 ${
                  isUp ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {isUp ? <TrendingUp className="w-3.5 h-3.5" /> : <TrendingDown className="w-3.5 h-3.5" />}
                {quote?.change_pct ? `${quote.change_pct}%` : '--'}
              </div>
            </div>

            <div className="flex items-center gap-2.5">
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
        </div>

        {/* Quick Fundamental Ribbon (Pro Only) OR Base Preview Strip */}
        {isPro ? (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-x-4 gap-y-4 mt-5 pt-4 border-t border-[#1a2233] text-xs font-mono">
          <div className="space-y-1">
            <div className="text-[10px] text-slate-500">MKT CAP</div>
            <div className="font-semibold text-slate-200">{formatLarge(quote?.market_cap || dcfModel?.market_cap)}</div>
            {dcfModel?.buffet_layers?.market_cap_segment?.segment && (
              <div className="text-[10px] text-blue-300">{dcfModel.buffet_layers.market_cap_segment.segment}</div>
            )}
          </div>
          <div className="space-y-1">
            <div className="text-[10px] text-slate-500">P/E (TTM)</div>
            <div className="font-semibold text-slate-200">{quote?.pe || '--'}</div>
          </div>
          <div className="space-y-1">
            <div className="text-[10px] text-slate-500">FWD P/E</div>
            <div className="font-semibold text-slate-200">{quote?.forward_pe || '--'}</div>
          </div>
          <div className="space-y-1">
            <div className="text-[10px] text-slate-500">PEG</div>
            <div className="font-semibold text-slate-200">{quote?.peg || '--'}</div>
          </div>
          <div className="space-y-1">
            <div className="text-[10px] text-slate-500">ROE</div>
            <div className="font-semibold text-slate-200">{quote?.roe ? `${quote.roe}%` : '--'}</div>
          </div>
          <div className="space-y-1">
            <div className="text-[10px] text-slate-500">RSI(14)</div>
            <div className="font-semibold text-slate-200">{quote?.rsi_14 || '--'}</div>
          </div>
          <div className="space-y-1">
            <div className="text-[10px] text-slate-500">52W HIGH</div>
            <div className="font-semibold text-slate-200">{quote?.w52_high || '--'}</div>
          </div>
          <div className="space-y-1">
            <div className="text-[10px] text-slate-500">DIV YIELD</div>
            <div className="font-semibold text-slate-200">{quote?.dividend_ttm || '--'}</div>
          </div>
        </div>
        ) : (
        <div className="mt-4 pt-3.5 border-t border-[#1a2233] flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
          <div className="font-mono text-slate-400">
            <span className="text-amber-300 font-bold">BASE TIER QUOTE</span> · Showing price, daily change &amp; historical price chart only.
          </div>
          <button
            type="button"
            onClick={openLoginModal}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs shrink-0 transition-colors"
          >
            <Lock className="w-3.5 h-3.5" />
            Sign in for full access
          </button>
        </div>
        )}
      </div>

      {/* Phase 5: Top Executive Research Summary Card (Pro Only) */}
      {!isPro ? null : dcfLoading && !dcfModel ? (
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg px-4 py-3 text-xs font-mono text-slate-400 flex items-center gap-2">
          <RefreshCw className="w-3.5 h-3.5 animate-spin text-blue-400 shrink-0" />
          <span>Loading Executive Research Summary (Quality, Health, Moat, Valuation Range &amp; Research Quality Score)...</span>
        </div>
      ) : dcfModel ? (
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3.5 font-mono">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2.5">
            <div className="flex items-center gap-2 flex-wrap">
              <Shield className="w-4 h-4 text-sky-400 shrink-0" />
              <span className="text-xs font-bold text-slate-100 uppercase tracking-wide">
                Executive Research Summary
              </span>
              {dcfModel.base_period && (
                <span className="text-[10px] px-2 py-0.5 rounded bg-[#161f30] text-slate-300 border border-[#243049]">
                  {dcfModel.base_period}
                </span>
              )}
            </div>
            {activeTab !== 'sec_valuation' && (
              <button
                type="button"
                onClick={() => setActiveTab('sec_valuation')}
                className="text-[10px] px-2.5 py-1 rounded bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-300 font-semibold"
              >
                Inspect 3-Stmt DCF &amp; Sources
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5 sm:gap-4">
            {/* 1. Business Quality */}
            <div className="bg-[#0d1220] border border-[#1f293d] rounded-md p-3.5 space-y-1.5">
              <div className="text-[10px] text-slate-400 uppercase">Business Quality</div>
              <div className="flex items-center justify-between gap-2">
                <span className={`text-sm font-bold ${
                  dcfModel.buffet_layers?.separate_ratings?.business_quality?.rating?.startsWith('Strong')
                    ? 'text-emerald-400'
                    : dcfModel.buffet_layers?.separate_ratings?.business_quality?.rating?.startsWith('Weak')
                    ? 'text-rose-400'
                    : 'text-amber-300'
                }`}>
                  {dcfModel.buffet_layers?.separate_ratings?.business_quality?.rating || 'N/A'}
                </span>
                {dcfModel.buffet_layers?.separate_ratings?.business_quality?.score != null && (
                  <span className="text-[10px] text-slate-400">
                    {dcfModel.buffet_layers.separate_ratings.business_quality.score}/{dcfModel.buffet_layers.separate_ratings.business_quality.max_score}
                  </span>
                )}
              </div>
              <div className="text-[10px] text-slate-500 truncate">
                {dcfModel.buffet_layers?.separate_ratings?.business_quality?.evidence?.[0] || '5Y ROE/ROIC & Margin Profile'}
              </div>
            </div>

            {/* 2. Financial Health */}
            <div className="bg-[#0d1220] border border-[#1f293d] rounded-md p-3.5 space-y-1.5">
              <div className="text-[10px] text-slate-400 uppercase">Financial Health</div>
              <div className="flex items-center justify-between gap-2">
                <span className={`text-sm font-bold ${
                  dcfModel.buffet_layers?.separate_ratings?.financial_health?.rating?.startsWith('Strong')
                    ? 'text-emerald-400'
                    : dcfModel.buffet_layers?.separate_ratings?.financial_health?.rating?.startsWith('Weak')
                    ? 'text-rose-400'
                    : 'text-amber-300'
                }`}>
                  {dcfModel.buffet_layers?.separate_ratings?.financial_health?.rating || 'N/A'}
                </span>
                {dcfModel.buffet_layers?.separate_ratings?.financial_health?.score != null && (
                  <span className="text-[10px] text-slate-400">
                    {dcfModel.buffet_layers.separate_ratings.financial_health.score}/{dcfModel.buffet_layers.separate_ratings.financial_health.max_score}
                  </span>
                )}
              </div>
              <div className="text-[10px] text-slate-500 truncate">
                {dcfModel.buffet_layers?.separate_ratings?.financial_health?.evidence?.[0] || 'Leverage, Interest Cov. & Cash'}
              </div>
            </div>

            {/* 3. Economic Moat (Heuristic) */}
            <div className="bg-[#0d1220] border border-[#1f293d] rounded-md p-3.5 space-y-1.5">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[10px] text-slate-400 uppercase">Economic Moat</span>
                <span className="text-[8px] px-1 rounded bg-amber-950/60 text-amber-300 border border-amber-500/30">HEURISTIC</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className={`text-sm font-bold ${
                  dcfModel.buffet_layers?.separate_ratings?.economic_moat?.rating?.startsWith('Wide')
                    ? 'text-emerald-400'
                    : (dcfModel.moat_analysis?.moat_score ?? 0) >= 5
                    ? 'text-amber-300'
                    : 'text-slate-300'
                }`}>
                  {dcfModel.buffet_layers?.separate_ratings?.economic_moat?.rating || 'N/A'}
                </span>
                <span className="text-[10px] text-amber-300 font-bold">
                  {dcfModel.moat_analysis?.moat_score ?? 0}/10
                </span>
              </div>
              <div className="text-[10px] text-slate-500 truncate">
                Primary: {dcfModel.buffet_layers?.separate_ratings?.economic_moat?.primary_type || dcfModel.buffet_layers?.moat_assessment?.primary_type || 'None'}
              </div>
            </div>

            {/* 4. Valuation Range */}
            <div className="bg-[#0d1220] border border-[#1f293d] rounded-md p-3.5 space-y-1.5">
              <div className="text-[10px] text-slate-400 uppercase">Valuation Range</div>
              {includeDcf ? (
                <>
                  <div className="text-sm font-bold text-amber-300">
                    {dcfModel.verdict_withheld
                      ? 'Withheld (Guardrail)'
                      : dcfModel.valuation_range?.range_low != null && dcfModel.valuation_range?.range_high != null
                      ? `${curSym}${Number(dcfModel.valuation_range.range_low).toFixed(2)} – ${curSym}${Number(dcfModel.valuation_range.range_high).toFixed(2)}`
                      : dcfModel.dcf_valuation?.intrinsic_value_per_share != null
                      ? `${curSym}${Number(dcfModel.dcf_valuation.intrinsic_value_per_share).toFixed(2)}`
                      : 'N/A'}
                  </div>
                  <div className="text-[10px] text-slate-400 truncate">
                    Base: {dcfModel.dcf_valuation?.intrinsic_value_per_share != null ? `${curSym}${Number(dcfModel.dcf_valuation.intrinsic_value_per_share).toFixed(2)}` : 'N/A'}
                    {' · '}
                    {dcfModel.buffet_layers?.separate_ratings?.valuation?.rating || dcfModel.buffet_layers?.valuation?.verdict || 'N/A'}
                  </div>
                </>
              ) : (
                <>
                  <div className="text-sm font-bold text-slate-400">DCF Excluded</div>
                  <div className="text-[10px] text-slate-500">Toggle 3-Stmt DCF on to view</div>
                </>
              )}
            </div>

            {/* 5. Research Quality Score */}
            <div className="bg-[#0d1220] border border-[#1f293d] rounded-md p-3.5 space-y-1.5">
              <div className="text-[10px] text-slate-400 uppercase">Research Quality Score</div>
              <div className="flex items-center justify-between gap-2">
                <span className={`text-sm font-bold ${
                  dcfModel.research_quality_score?.tier === 'High'
                    ? 'text-emerald-400'
                    : dcfModel.research_quality_score?.tier === 'Moderate'
                    ? 'text-amber-300'
                    : 'text-rose-400'
                }`}>
                  {dcfModel.research_quality_score
                    ? `${dcfModel.research_quality_score.total_score} / ${dcfModel.research_quality_score.max_score}`
                    : 'N/A'}
                </span>
                {dcfModel.research_quality_score?.tier && (
                  <span className={`text-[9px] px-1.5 py-0.5 rounded font-bold border ${
                    dcfModel.research_quality_score.tier === 'High'
                      ? 'bg-emerald-950/60 text-emerald-300 border-emerald-500/30'
                      : dcfModel.research_quality_score.tier === 'Moderate'
                      ? 'bg-amber-950/60 text-amber-300 border-amber-500/30'
                      : 'bg-rose-950/60 text-rose-300 border-rose-500/30'
                  }`}>
                    {dcfModel.research_quality_score.tier}
                  </span>
                )}
              </div>
              <div className="text-[10px] text-slate-500 truncate">
                {dcfModel.verification_badge ? `${dcfModel.verification_badge.filing_source} · ${dcfModel.verification_badge.status}` : '6-component data reliability'}
              </div>
            </div>
          </div>

          <div className="text-[10px] text-slate-500 flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-[#161f30]">
            <span>Independent dimensions — not combined into a buy/sell verdict.</span>
            <span>Educational research tool, not investment advice.</span>
          </div>
        </div>
      ) : null}

      {/* Navigation Tabs */}
      {isPro ? (
      <div className="flex border-b border-[#1f293d] gap-2 overflow-x-auto pb-1 font-mono text-xs">
        {[
          { id: 'chart', label: 'Price Chart', icon: BarChart },
          { id: 'fundamentals', label: 'Fundamentals', icon: FileText },
          { id: 'sec_valuation', label: '3-Stmt DCF & Sources', icon: Shield },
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
              className={`flex items-center gap-1.5 px-3 py-2 rounded-t font-semibold transition-colors border-b-2 whitespace-nowrap ${
                activeTab === tab.id
                  ? 'border-amber-500 text-amber-400 bg-[#111622]'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>
      ) : (
      <div className="bg-[#0f141e] border border-amber-500/30 rounded-lg px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-mono text-slate-300">
          Pro tabs (Fundamentals, 3-Statement DCF, Buffett Quality Layers, Financials, Options GEX &amp; Insiders) are locked in Base tier.
        </span>
        <button
          type="button"
          onClick={openLoginModal}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs transition-colors"
        >
          <Lock className="w-3 h-3" />
          Sign in for full access
        </button>
      </div>
      )}

      {/* TAB 1: PRICE CHART */}
      {activeTab === 'chart' && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3 bg-[#111622] p-2.5 rounded-lg border border-[#1f293d]">
            <div className="flex flex-wrap items-center gap-1">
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

      {/* TAB 2B: LINKED 3-STATEMENT DCF, WACC, PROVENANCE & MOAT */}
      {activeTab === 'sec_valuation' && (
        <div className="space-y-5 font-mono text-xs">
          {/* Header: Provenance Badge, Currency Toggle & Model Controls */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <Shield className="w-4 h-4 text-amber-400" />
                <span className="font-bold text-slate-100 uppercase">
                  Linked 3-Statement DCF &amp; Source Reconciliation
                </span>
                {dcfModel?.verification_badge && (
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                    dcfModel.verification_badge.status === 'CHECKS_PASSED'
                      ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                      : dcfModel.verification_badge.status === 'PARTIAL_CHECKS'
                      ? 'bg-amber-500/10 text-amber-300 border-amber-500/30'
                      : 'bg-rose-500/10 text-rose-400 border-rose-500/30'
                  }`}>
                    Sourced from {dcfModel.verification_badge.filing_source} · {dcfModel.verification_badge.status}
                  </span>
                )}
                <span className="px-2 py-0.5 rounded text-[10px] bg-blue-500/10 text-blue-300 border border-blue-500/30 font-bold">
                  {activeCurrency} ({curSym})
                </span>
                {dcfModel?.base_period && (
                  <span className="px-2 py-0.5 rounded text-[10px] bg-slate-800 text-slate-300 border border-slate-700">
                    Base: {dcfModel.base_period}
                  </span>
                )}
              </div>
              {dcfModel?.verification_badge && (
                <div className="text-[11px] text-slate-400 flex flex-wrap gap-x-3 gap-y-1">
                  <span>{dcfModel.cik_label || dcfModel.cik_or_isin || '--'}</span>
                  <span>Filed: <strong className="text-slate-200">{dcfModel.verification_badge.latest_filing_date || '--'}</strong></span>
                  {dcfModel.latest_accession_number && (
                    <span>Accn: <strong className="text-slate-200">{dcfModel.latest_accession_number}</strong></span>
                  )}
                  <span>BS Reconcile: <strong className="text-emerald-400">{dcfModel.verification_badge.balance_sheet_check}</strong></span>
                  <span>CF Reconcile: <strong className="text-emerald-400">{dcfModel.verification_badge.cash_flow_check}</strong></span>
                  <span>Shares/Split: <strong className="text-sky-300">{dcfModel.verification_badge.unit_split_check}</strong></span>
                </div>
              )}
              {dcfModel?.cash_definition && (
                <div className="text-[10px] text-cyan-300/90 break-words">
                  Cash Definition: {dcfModel.cash_definition}
                </div>
              )}
              {dcfModel?.shares_basis && (
                <div className="text-[10px] text-slate-400 break-words">
                  Shares Basis: {dcfModel.shares_basis}
                </div>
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
              Fetching filings, running reconciliation checks &amp; building linked 3-Statement DCF...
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
              {/* Automatic Reconciliation / Year 1 Guardrail Warning — Verdict Withheld */}
              {dcfModel.verdict_withheld && (
                <div className="bg-rose-950/45 border border-rose-500/50 rounded-lg p-3.5 text-rose-200 flex items-start gap-2.5">
                  <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                  <div className="space-y-1 min-w-0">
                    <div className="font-bold uppercase text-[11px] text-rose-300">
                      Automatic Reconciliation / Guardrail Failed — Valuation Verdict Withheld
                    </div>
                    {(dcfModel.verdict_withhold_reasons || []).length > 0 ? (
                      <ul className="space-y-0.5 text-[11px] list-disc pl-4">
                        {(dcfModel.verdict_withhold_reasons || []).map((r: string, idx: number) => (
                          <li key={idx} className="break-words">{r}</li>
                        ))}
                      </ul>
                    ) : dcfModel.year1_revenue_check?.warning ? (
                      <div className="text-[11px]">{dcfModel.year1_revenue_check.warning}</div>
                    ) : null}
                    <div className="text-[10px] text-rose-300/80 pt-0.5">
                      Educational research tool, not investment advice.
                    </div>
                  </div>
                </div>
              )}

              {/* 4 KPI Cards: Valuation Range, MoS, WACC (+ Beta flag), Moat */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {includeDcf ? (
                  <>
                    <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
                      <div className="text-[10px] text-slate-400 uppercase">Valuation Range (Bear · Base · Bull)</div>
                      <div className="flex items-center gap-2 mt-1 flex-wrap">
                        <span className="text-xl font-black text-amber-300">
                          {dcfModel.valuation_range?.range_low != null && dcfModel.valuation_range?.range_high != null
                            ? `${curSym}${Number(dcfModel.valuation_range.range_low).toFixed(2)} – ${curSym}${Number(dcfModel.valuation_range.range_high).toFixed(2)}`
                            : dcfModel.dcf_valuation?.intrinsic_value_per_share != null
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
                              : 'bg-rose-950/80 text-rose-300 border-rose-500/50'
                          }`}>
                            {dcfModel.buffet_layers.valuation.verdict}
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-400 mt-1">
                        Base Blended: <strong className="text-slate-200">{dcfModel.dcf_valuation?.intrinsic_value_per_share != null ? `${curSym}${dcfModel.dcf_valuation.intrinsic_value_per_share.toFixed(2)}` : 'N/A'}</strong>
                        {' · '}Perp {dcfModel.dcf_valuation?.intrinsic_value_perpetuity != null ? `${curSym}${dcfModel.dcf_valuation.intrinsic_value_perpetuity.toFixed(2)}` : '--'}
                        {' · '}Exit {dcfModel.dcf_valuation?.intrinsic_value_exit_multiple != null ? `${curSym}${dcfModel.dcf_valuation.intrinsic_value_exit_multiple.toFixed(2)}` : '--'}
                      </div>
                      <div className="text-[9px] text-slate-500 mt-1">
                        Educational research only, not investment advice.
                      </div>
                    </div>

                    <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
                      <div className="text-[10px] text-slate-400 uppercase">Margin of Safety (Base Case)</div>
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
                      Viewing fundamental ratios, reconciliation checks, and business quality only. Re-enable &ldquo;Include 3-Stmt DCF Model&rdquo; above to show Intrinsic Value &amp; Margin of Safety.
                    </div>
                  </div>
                )}

                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
                  <div className="flex items-center justify-between gap-1">
                    <div className="text-[10px] text-slate-400 uppercase">Market-Specific WACC</div>
                    {dcfModel.wacc_breakdown?.beta_high_flag && (
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-950/70 text-amber-300 border border-amber-500/40">
                        BETA &gt; 1.5
                      </span>
                    )}
                    {dcfModel.wacc_breakdown?.beta_low_flag && (
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-cyan-950/70 text-cyan-300 border border-cyan-500/40">
                        LOW BETA (&lt; 0.50)
                      </span>
                    )}
                  </div>
                  <div className="text-2xl font-black text-sky-400 mt-1">
                    {dcfModel.wacc_breakdown?.wacc_pct != null ? `${dcfModel.wacc_breakdown.wacc_pct}%` : 'N/A'}
                  </div>
                  <div className="text-[10px] text-slate-500 mt-1">
                    Rf {dcfModel.wacc_breakdown?.risk_free_rate_pct}% · β {dcfModel.wacc_breakdown?.beta} ({dcfModel.wacc_breakdown?.beta_window || '5Y Monthly'})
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

              {/* Phase 2: Scenarios & Reverse DCF BESIDE Sensitivity Grid (WACC 8–14% × Term Growth 2–3%) */}
              {includeDcf && !dcfModel.verdict_withheld && (dcfModel.scenarios?.base || dcfModel.sensitivity_grid?.rows) && (
                <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                  {/* Left: Bear / Base / Bull Scenarios + Exit Implied Growth Check + Reverse DCF */}
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
                      <h3 className="font-bold text-amber-300 uppercase">
                        Scenario Range (Bear · Base · Bull) &amp; Reverse DCF
                      </h3>
                      <span className="text-[9px] text-slate-400">Educational research, not investment advice</span>
                    </div>

                    {/* Perpetuity vs Exit Multiple Separate Comparison + Nominal GDP Warning */}
                    <div className="grid grid-cols-2 gap-2 bg-[#0d1220] border border-[#1f293d] rounded p-2.5 text-[11px]">
                      <div>
                        <div className="text-[9px] text-slate-500 uppercase">Perpetuity Growth IV (g={dcfModel.wacc_breakdown?.terminal_growth_pct}%)</div>
                        <div className="text-sm font-bold text-sky-300">
                          {dcfModel.dcf_valuation?.intrinsic_value_perpetuity != null
                            ? `${curSym}${Number(dcfModel.dcf_valuation.intrinsic_value_perpetuity).toFixed(2)}`
                            : 'N/A'}
                        </div>
                      </div>
                      <div>
                        <div className="text-[9px] text-slate-500 uppercase">
                          Exit {dcfModel.wacc_breakdown?.exit_ebitda_multiple}x EV/EBITDA IV
                        </div>
                        <div className="text-sm font-bold text-amber-300">
                          {dcfModel.dcf_valuation?.intrinsic_value_exit_multiple != null
                            ? `${curSym}${Number(dcfModel.dcf_valuation.intrinsic_value_exit_multiple).toFixed(2)}`
                            : 'N/A'}
                        </div>
                        {dcfModel.dcf_valuation?.implied_g_from_exit_pct != null && (
                          <div className={`text-[9px] mt-0.5 ${dcfModel.dcf_valuation?.exit_implied_growth_exceeds_gdp ? 'text-rose-300 font-bold' : 'text-slate-400'}`}>
                            Implied g: {dcfModel.dcf_valuation.implied_g_from_exit_pct}% (vs GDP cap {dcfModel.dcf_valuation.nominal_gdp_cap_pct}%)
                          </div>
                        )}
                      </div>
                    </div>

                    {dcfModel.dcf_valuation?.exit_implied_growth_warning && (
                      <div className="bg-amber-950/40 border border-amber-500/40 rounded p-2 text-[10px] text-amber-200 flex items-start gap-2">
                        <AlertCircle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                        <span>{dcfModel.dcf_valuation.exit_implied_growth_warning}</span>
                      </div>
                    )}

                    {/* Bear / Base / Bull Scenarios (Mobile Stacked Cards + Desktop Table) */}
                    <div className="md:hidden space-y-2.5">
                      {(['bear', 'base', 'bull'] as const).map((sk) => {
                        const sc = dcfModel.scenarios?.[sk];
                        if (!sc) return null;
                        const color = sk === 'bear' ? 'text-rose-300 border-rose-500/30' : sk === 'base' ? 'text-amber-300 border-amber-500/35' : 'text-emerald-300 border-emerald-500/30';
                        const textCol = sk === 'bear' ? 'text-rose-300' : sk === 'base' ? 'text-amber-300 font-bold' : 'text-emerald-300';
                        return (
                          <div key={sk} className={`bg-[#0d1220] border rounded-md p-3 space-y-2 ${color.split(' ')[1]}`}>
                            <div className="flex items-center justify-between gap-2">
                              <span className={`text-xs font-bold uppercase ${textCol}`}>{sc.label}</span>
                              <div className="text-right">
                                <span className={`text-sm font-black ${textCol}`}>
                                  {sc.iv_blended != null ? `${curSym}${Number(sc.iv_blended).toFixed(2)}` : 'N/A'}
                                </span>
                                <span className={`ml-2 text-[10px] font-semibold ${(sc.upside_vs_price_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                                  {sc.upside_vs_price_pct != null ? `${sc.upside_vs_price_pct > 0 ? '+' : ''}${sc.upside_vs_price_pct}%` : '--'}
                                </span>
                              </div>
                            </div>
                            <div className="grid grid-cols-3 gap-2 text-[10px] pt-1 border-t border-[#161f30]">
                              <div>
                                <div className="text-slate-500">5Y CAGR</div>
                                <div className="text-slate-200 font-semibold">{sc.assumptions?.cagr_5y_pct ?? '--'}%</div>
                              </div>
                              <div>
                                <div className="text-slate-500">Yr5 EBITDA%</div>
                                <div className="text-slate-200 font-semibold">{sc.assumptions?.yr5_ebitda_margin_pct ?? '--'}%</div>
                              </div>
                              <div>
                                <div className="text-slate-500">WACC / g / Exit</div>
                                <div className="text-slate-300">{sc.assumptions?.wacc_pct}% / {sc.assumptions?.terminal_growth_pct}% / {sc.assumptions?.exit_multiple}x</div>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    <div className="hidden md:block overflow-x-auto">
                      <table className="w-full text-left text-[10px] font-mono tabular-nums">
                        <thead className="bg-[#0c101a] text-slate-500 border-b border-[#161f30] font-sans uppercase">
                          <tr>
                            <th className="py-1.5 px-2 text-left whitespace-nowrap">Scenario</th>
                            <th className="py-1.5 px-2 text-right whitespace-nowrap">5Y CAGR</th>
                            <th className="py-1.5 px-2 text-right whitespace-nowrap">Yr5 EBITDA%</th>
                            <th className="py-1.5 px-2 text-right whitespace-nowrap">WACC / g / Exit</th>
                            <th className="py-1.5 px-2 text-right whitespace-nowrap">Blended IV</th>
                            <th className="py-1.5 px-2 text-right whitespace-nowrap">vs Price</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#161f30]">
                          {(['bear', 'base', 'bull'] as const).map((sk) => {
                            const sc = dcfModel.scenarios?.[sk];
                            if (!sc) return null;
                            const color = sk === 'bear' ? 'text-rose-300' : sk === 'base' ? 'text-amber-300 font-bold' : 'text-emerald-300';
                            return (
                              <tr key={sk} className="hover:bg-[#131a29]" title={sc.assumptions?.rule || ''}>
                                <td className={`py-1.5 px-2 ${color}`}>{sc.label}</td>
                                <td className="py-1.5 px-2 text-right text-slate-300">{sc.assumptions?.cagr_5y_pct ?? '--'}%</td>
                                <td className="py-1.5 px-2 text-right text-slate-300">{sc.assumptions?.yr5_ebitda_margin_pct ?? '--'}%</td>
                                <td className="py-1.5 px-2 text-right text-slate-400 whitespace-nowrap">
                                  {sc.assumptions?.wacc_pct}% / {sc.assumptions?.terminal_growth_pct}% / {sc.assumptions?.exit_multiple}x
                                </td>
                                <td className={`py-1.5 px-2 text-right whitespace-nowrap ${color}`}>
                                  {sc.iv_blended != null ? `${curSym}${Number(sc.iv_blended).toFixed(2)}` : 'N/A'}
                                </td>
                                <td className={`py-1.5 px-2 text-right font-semibold ${
                                  (sc.upside_vs_price_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                                }`}>
                                  {sc.upside_vs_price_pct != null ? `${sc.upside_vs_price_pct > 0 ? '+' : ''}${sc.upside_vs_price_pct}%` : '--'}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>

                    {/* Reverse DCF Callout */}
                    {dcfModel.reverse_dcf && (
                      <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2.5 space-y-1 text-[10px]">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-purple-300 uppercase">Reverse DCF (Implied by Price {curSym}{dcfModel.reverse_dcf.current_price})</span>
                          <span className="text-[8px] px-1 rounded bg-slate-800 text-slate-400">{dcfModel.reverse_dcf.type_tag}</span>
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                          <div>
                            <span className="text-slate-400">Implied 5Y Rev CAGR:</span>{' '}
                            <strong className="text-slate-100">
                              {dcfModel.reverse_dcf.implied_5y_rev_cagr_pct != null ? `${dcfModel.reverse_dcf.implied_5y_rev_cagr_pct}%` : 'Out of bounds'}
                            </strong>
                            <div className="text-[9px] text-slate-500">Base 5Y CAGR: {dcfModel.reverse_dcf.base_5y_rev_cagr_pct ?? '--'}% · {dcfModel.reverse_dcf.rev_cagr_note}</div>
                          </div>
                          <div>
                            <span className="text-slate-400">Implied Yr5 EBITDA Margin:</span>{' '}
                            <strong className="text-slate-100">
                              {dcfModel.reverse_dcf.implied_yr5_ebitda_margin_pct != null ? `${dcfModel.reverse_dcf.implied_yr5_ebitda_margin_pct}%` : 'Out of bounds'}
                            </strong>
                            <div className="text-[9px] text-slate-500">Base Yr5 EBITDA%: {dcfModel.reverse_dcf.base_yr5_ebitda_margin_pct ?? '--'}% · {dcfModel.reverse_dcf.ebitda_margin_note}</div>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Right: Sensitivity Grid (WACC 8–14% × Terminal Growth 2–3%) */}
                  {dcfModel.sensitivity_grid?.rows && (
                    <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
                        <h3 className="font-bold text-sky-400 uppercase">
                          Sensitivity Grid (WACC 8%–14% × Term g 2%–3%)
                        </h3>
                        <span className="text-[9px] text-slate-400">
                          Base WACC {dcfModel.sensitivity_grid.base_wacc_pct}% · g {dcfModel.sensitivity_grid.base_term_g_pct}% · Price {curSym}{dcfModel.sensitivity_grid.market_price ?? '--'}
                        </span>
                      </div>
                      <div className="md:hidden space-y-2">
                        {(dcfModel.sensitivity_grid.rows || []).map((row: any) => (
                          <div key={row.wacc_pct} className="bg-[#0d1220] border border-[#1f293d] rounded-md p-2.5 space-y-1.5">
                            <div className="flex items-center justify-between text-[10px]">
                              <span className="font-bold text-slate-200">WACC {row.wacc_pct}%</span>
                              <span className="text-slate-500">Term g: 2.0% → 3.0%</span>
                            </div>
                            <div className="grid grid-cols-5 gap-1 text-center text-[9px]">
                              {(row.cells || []).map((cell: any) => {
                                const up = cell.upside_pct;
                                const bg = cell.is_base_cell
                                  ? 'bg-blue-600/30 border border-blue-400/60 text-white font-bold'
                                  : up == null
                                  ? 'bg-[#121828] text-slate-500'
                                  : up >= 20
                                  ? 'bg-emerald-950/50 text-emerald-300'
                                  : up >= 0
                                  ? 'bg-emerald-950/25 text-emerald-200'
                                  : up >= -20
                                  ? 'bg-amber-950/30 text-amber-200'
                                  : 'bg-rose-950/35 text-rose-300';
                                return (
                                  <div key={cell.term_g_pct} className={`rounded py-1 px-0.5 ${bg}`}>
                                    <div className="text-[8px] text-slate-400">{cell.term_g_pct}%</div>
                                    <div className="font-semibold truncate">{cell.iv_per_share != null ? `${curSym}${Math.round(cell.iv_per_share)}` : '--'}</div>
                                    <div className="text-[8px] opacity-80">{up != null ? `${up > 0 ? '+' : ''}${Math.round(up)}%` : ''}</div>
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        ))}
                      </div>
                      <div className="hidden md:block overflow-x-auto">
                        <table className="w-full text-right text-[10px] font-mono tabular-nums">
                          <thead className="bg-[#0c101a] text-slate-400 border-b border-[#1f293d] font-sans">
                            <tr>
                              <th className="py-1.5 px-2 text-left whitespace-nowrap">WACC \ Term g</th>
                              {(dcfModel.sensitivity_grid.term_g_values_pct || []).map((g: number) => (
                                <th key={g} className="py-1.5 px-2 text-right whitespace-nowrap">{g}%</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#161f30]">
                            {(dcfModel.sensitivity_grid.rows || []).map((row: any) => (
                              <tr key={row.wacc_pct}>
                                <td className="py-1.5 px-2 text-left font-bold text-slate-300 bg-[#0c101a]">{row.wacc_pct}%</td>
                                {(row.cells || []).map((cell: any) => {
                                  const up = cell.upside_pct;
                                  const bg = cell.is_base_cell
                                    ? 'bg-blue-600/30 border border-blue-400/60 text-white font-bold'
                                    : up == null
                                    ? 'text-slate-500'
                                    : up >= 20
                                    ? 'bg-emerald-950/50 text-emerald-300'
                                    : up >= 0
                                    ? 'bg-emerald-950/25 text-emerald-200'
                                    : up >= -20
                                    ? 'bg-amber-950/30 text-amber-200'
                                    : 'bg-rose-950/35 text-rose-300';
                                  return (
                                    <td key={cell.term_g_pct} className={`py-1.5 px-2 ${bg}`}>
                                      <div>{cell.iv_per_share != null ? `${curSym}${Number(cell.iv_per_share).toFixed(1)}` : '--'}</div>
                                      <div className="text-[8px] opacity-80">
                                        {up != null ? `${up > 0 ? '+' : ''}${up}%` : ''}
                                      </div>
                                    </td>
                                  );
                                })}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <div className="text-[9px] text-slate-500">
                        {dcfModel.sensitivity_grid.method}. Green cells sit above live market price; highlighted blue cell marks closest Base WACC &amp; g.
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Phase 2: Side-by-Side Margin/D&A/CapEx Comparison (Simple vs Rev-Weighted vs FY vs TTM vs 5Y Fade) */}
              {dcfModel.driver_comparison?.rows && (
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="font-bold text-slate-100 uppercase">
                        Operating Drivers Comparison &amp; 5-Year Fade Basis
                      </h3>
                      <span className="text-[9px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                        {dcfModel.driver_comparison.type_tag}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowDriverComparison((v) => !v)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[10px] text-blue-300 font-semibold"
                    >
                      {showDriverComparison ? 'Collapse Drivers' : 'Expand Drivers'}
                      {showDriverComparison ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    </button>
                  </div>
                  <div className="text-[11px] font-sans text-sky-200 bg-[#0d1220] border border-sky-500/25 rounded p-2.5">
                    <strong className="text-sky-300">Verdict Driver Basis:</strong> {dcfModel.driver_comparison.verdict_driver_basis}
                  </div>
                  {showDriverComparison && (
                    <>
                      <div className="md:hidden space-y-2.5">
                        {(dcfModel.driver_comparison.rows || []).map((r: any) => (
                          <div key={r.metric} className="bg-[#0d1220] border border-[#1f293d] rounded-md p-3 space-y-2">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold text-slate-100 text-xs">{r.metric}</span>
                              <span className="px-2 py-0.5 rounded bg-amber-950/50 border border-amber-500/30 text-amber-300 font-bold text-[10px]">
                                Fade: {r.model_start_pct}% → {r.model_long_run_pct}%
                              </span>
                            </div>
                            <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-[10px] pt-1 border-t border-[#161f30]">
                              <div className="flex justify-between gap-1">
                                <span className="text-slate-500">Simple 5Y:</span>
                                <span className="text-slate-200">{r.simple_5y_mean_pct != null ? `${r.simple_5y_mean_pct}%` : 'N/A'}</span>
                              </div>
                              <div className="flex justify-between gap-1">
                                <span className="text-slate-500">Rev-Wt 5Y:</span>
                                <span className="text-sky-300 font-semibold">{r.rev_weighted_5y_mean_pct != null ? `${r.rev_weighted_5y_mean_pct}%` : 'N/A'}</span>
                              </div>
                              <div className="flex justify-between gap-1">
                                <span className="text-slate-500">Latest FY:</span>
                                <span className="text-slate-200">{r.latest_fy_pct != null ? `${r.latest_fy_pct}%` : 'N/A'}</span>
                              </div>
                              <div className="flex justify-between gap-1">
                                <span className="text-slate-500">TTM:</span>
                                <span className="text-emerald-300 font-semibold">{r.ttm_pct != null ? `${r.ttm_pct}%` : 'N/A'}</span>
                              </div>
                            </div>
                            <div className="text-[10px] text-slate-400 break-words">{r.fade_rule}</div>
                          </div>
                        ))}
                      </div>
                      <div className="hidden md:block overflow-x-auto">
                        <table className="w-full text-left text-[11px]">
                          <thead className="bg-[#0c101a] text-slate-400 border-b border-[#1f293d] text-[10px] uppercase">
                            <tr>
                              <th className="py-2 px-2.5">Driver</th>
                              <th className="py-2 px-2.5 text-right">Simple 5Y Mean</th>
                              <th className="py-2 px-2.5 text-right">Rev-Weighted 5Y</th>
                              <th className="py-2 px-2.5 text-right">Latest FY</th>
                              <th className="py-2 px-2.5 text-right">TTM</th>
                              <th className="py-2 px-2.5 text-right text-amber-300">Model Yr1 → Yr5 Fade</th>
                              <th className="py-2 px-2.5">Rule</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#161f30]">
                            {(dcfModel.driver_comparison.rows || []).map((r: any) => (
                              <tr key={r.metric} className="hover:bg-[#131a29]">
                                <td className="py-1.5 px-2.5 font-semibold text-slate-200">{r.metric}</td>
                                <td className="py-1.5 px-2.5 text-right text-slate-300">{r.simple_5y_mean_pct != null ? `${r.simple_5y_mean_pct}%` : 'N/A'}</td>
                                <td className="py-1.5 px-2.5 text-right text-sky-300 font-semibold">{r.rev_weighted_5y_mean_pct != null ? `${r.rev_weighted_5y_mean_pct}%` : 'N/A'}</td>
                                <td className="py-1.5 px-2.5 text-right text-slate-300">{r.latest_fy_pct != null ? `${r.latest_fy_pct}%` : 'N/A'}</td>
                                <td className="py-1.5 px-2.5 text-right text-emerald-300 font-semibold">{r.ttm_pct != null ? `${r.ttm_pct}%` : 'N/A'}</td>
                                <td className="py-1.5 px-2.5 text-right text-amber-300 font-bold whitespace-nowrap">
                                  {r.model_start_pct}% → {r.model_long_run_pct}%
                                </td>
                                <td className="py-1.5 px-2.5 text-[10px] text-slate-400">{r.fade_rule}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}
                </div>
              )}

              {/* Phase 2: Full Interactive WACC Build & Per-Input User Overrides */}
              {includeDcf && dcfModel.wacc_breakdown && (
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="font-bold text-sky-400 uppercase">Full WACC Build &amp; Per-Input Overrides</h3>
                      {dcfModel.wacc_breakdown.beta_high_flag && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-950/70 text-amber-300 border border-amber-500/40">
                          HIGH BETA FLAG: β = {dcfModel.wacc_breakdown.beta} (&gt; 1.50)
                        </span>
                      )}
                      {dcfModel.wacc_breakdown.beta_low_flag && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-950/70 text-cyan-300 border border-cyan-500/40">
                          LOW BETA INFO: β = {dcfModel.wacc_breakdown.beta} (&lt; 0.50)
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-[10px] text-slate-400">
                        Applied WACC: <strong className="text-sky-300">{dcfModel.wacc_breakdown.wacc_pct}%</strong>
                        {' '}(Computed: {dcfModel.wacc_breakdown.computed_wacc_pct}%)
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowWaccBuild((v) => !v)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[10px] text-blue-300 font-semibold"
                      >
                        {showWaccBuild ? 'Collapse WACC' : 'Expand WACC'}
                        {showWaccBuild ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                      </button>
                    </div>
                  </div>

                  {showWaccBuild && (
                    <>
                      {dcfModel.wacc_breakdown.beta_flag_note && (
                        <div className="bg-amber-950/30 border border-amber-500/30 rounded p-2 text-[10px] text-amber-200">
                          {dcfModel.wacc_breakdown.beta_flag_note}
                        </div>
                      )}

                      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 text-[10px]">
                    <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2 space-y-1">
                      <div className="text-slate-400">Risk-Free Rate (%)</div>
                      <div className="font-bold text-slate-100">{dcfModel.wacc_breakdown.risk_free_rate_pct}%</div>
                      <div className="text-[9px] text-slate-500 truncate" title={dcfModel.wacc_breakdown.risk_free_source}>{dcfModel.wacc_breakdown.risk_free_source}</div>
                      <input
                        type="number"
                        step={0.1}
                        placeholder={String(dcfModel.wacc_breakdown.risk_free_rate_pct ?? '')}
                        value={rfOverride}
                        onChange={(e) => setRfOverride(e.target.value)}
                        className="w-full bg-[#161f30] border border-[#243049] rounded px-1.5 py-1 text-slate-200"
                      />
                    </div>
                    <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2 space-y-1">
                      <div className="text-slate-400">Beta ({dcfModel.wacc_breakdown.beta_window || '5Y Monthly'})</div>
                      <div className={`font-bold ${
                        dcfModel.wacc_breakdown.beta_high_flag
                          ? 'text-amber-300'
                          : dcfModel.wacc_breakdown.beta_low_flag
                          ? 'text-cyan-300'
                          : 'text-slate-100'
                      }`}>
                        {dcfModel.wacc_breakdown.beta} {dcfModel.wacc_breakdown.beta_reported != null ? `(raw ${dcfModel.wacc_breakdown.beta_reported})` : ''}
                      </div>
                      <div className="text-[9px] text-slate-500 truncate">{dcfModel.wacc_breakdown.beta_source}</div>
                      <input
                        type="number"
                        step={0.05}
                        placeholder={String(dcfModel.wacc_breakdown.beta ?? '')}
                        value={betaOverride}
                        onChange={(e) => setBetaOverride(e.target.value)}
                        className="w-full bg-[#161f30] border border-[#243049] rounded px-1.5 py-1 text-slate-200"
                      />
                    </div>
                    <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2 space-y-1">
                      <div className="text-slate-400">Equity Risk Premium (%)</div>
                      <div className="font-bold text-amber-300">{dcfModel.wacc_breakdown.equity_risk_premium_pct}%</div>
                      <div className="text-[9px] text-slate-500 truncate">{dcfModel.wacc_breakdown.erp_source} (ASSUMPTION)</div>
                      <input
                        type="number"
                        step={0.25}
                        placeholder={String(dcfModel.wacc_breakdown.equity_risk_premium_pct ?? '')}
                        value={erpOverride}
                        onChange={(e) => setErpOverride(e.target.value)}
                        className="w-full bg-[#161f30] border border-[#243049] rounded px-1.5 py-1 text-slate-200"
                      />
                    </div>
                    <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2 space-y-1">
                      <div className="text-slate-400">Pre-Tax Cost of Debt (%)</div>
                      <div className="font-bold text-slate-100">{dcfModel.wacc_breakdown.pre_tax_cost_of_debt_pct}% (AT: {dcfModel.wacc_breakdown.after_tax_cost_of_debt_pct}%)</div>
                      <div className="text-[9px] text-slate-500 truncate">{dcfModel.wacc_breakdown.cost_of_debt_source}</div>
                      <input
                        type="number"
                        step={0.25}
                        placeholder={String(dcfModel.wacc_breakdown.pre_tax_cost_of_debt_pct ?? '')}
                        value={kdOverride}
                        onChange={(e) => setKdOverride(e.target.value)}
                        className="w-full bg-[#161f30] border border-[#243049] rounded px-1.5 py-1 text-slate-200"
                      />
                    </div>
                    <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2 space-y-1">
                      <div className="text-slate-400">Debt Weight (%)</div>
                      <div className="font-bold text-slate-100">We {dcfModel.wacc_breakdown.equity_weight_pct}% / Wd {dcfModel.wacc_breakdown.debt_weight_pct}%</div>
                      <div className="text-[9px] text-slate-500 truncate">{dcfModel.wacc_breakdown.weights_source}</div>
                      <input
                        type="number"
                        step={1}
                        placeholder={String(dcfModel.wacc_breakdown.debt_weight_pct ?? '')}
                        value={debtWeightOverride}
                        onChange={(e) => setDebtWeightOverride(e.target.value)}
                        className="w-full bg-[#161f30] border border-[#243049] rounded px-1.5 py-1 text-slate-200"
                      />
                    </div>
                    <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2 flex flex-col justify-between gap-1.5">
                      <div>
                        <div className="text-slate-400">Ke = Rf + β×ERP</div>
                        <div className="font-bold text-sky-300">{dcfModel.wacc_breakdown.cost_of_equity_pct}%</div>
                        <div className="text-[9px] text-slate-500">Tax Rate {dcfModel.wacc_breakdown.effective_tax_rate_pct}%</div>
                      </div>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => loadThreeStatementDcf(false, true)}
                          className="flex-1 px-2 py-1 rounded bg-blue-600/25 hover:bg-blue-600/40 border border-blue-500/40 text-blue-300 font-semibold"
                        >
                          Apply
                        </button>
                        <button
                          type="button"
                          onClick={handleResetOverrides}
                          className="px-2 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-slate-400"
                        >
                          Reset
                        </button>
                      </div>
                    </div>
                  </div>
                    </>
                  )}
                </div>
              )}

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
                        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-2.5 min-w-0">
                          {(dcfModel.valuation_methodology.steps || []).map((st: any) => (
                            <div
                              key={st.step}
                              className="bg-[#0d1220] border border-[#1f293d] rounded-md p-2.5 flex flex-col justify-between gap-2 min-w-0 break-words"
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
                        {/* Model Assumptions (Mobile Stacked Cards + Desktop Table) */}
                        <div className="bg-[#0d1220] border border-[#1f293d] rounded-md overflow-hidden">
                          <div className="px-3 py-2 bg-[#0b0f19] border-b border-[#1f293d] text-[10px] font-bold text-amber-300 uppercase">
                            Valuation Calculation Assumptions
                          </div>
                          <div className="md:hidden divide-y divide-[#161f30]">
                            {(dcfModel.valuation_methodology.assumptions || []).map((a: any, idx: number) => (
                              <div key={idx} className="p-3 space-y-1 text-[10px]">
                                <div className="flex items-start justify-between gap-2">
                                  <span className="font-semibold text-slate-200">{a.parameter}</span>
                                  <span className="text-amber-300 font-bold shrink-0">{a.value}</span>
                                </div>
                                <div className="text-slate-400 break-words">{a.rule_or_source}</div>
                                <div className="flex items-center justify-between gap-2 pt-0.5">
                                  {a.data_source ? (
                                    <span className="text-[9px] text-cyan-300/80 break-words">Src: {a.data_source}</span>
                                  ) : (
                                    <span />
                                  )}
                                  <span className="text-[8px] px-1.5 py-0.5 rounded bg-[#161f30] text-slate-400 border border-[#243049] shrink-0">
                                    {a.tag}
                                  </span>
                                </div>
                              </div>
                            ))}
                          </div>
                          <div className="hidden md:block overflow-x-auto">
                            <table className="w-full text-left text-[10px] font-mono">
                              <thead className="bg-[#0b0f19] text-slate-500 border-b border-[#161f30] font-sans uppercase">
                                <tr>
                                  <th className="py-1.5 px-2.5 text-left whitespace-nowrap">Parameter</th>
                                  <th className="py-1.5 px-2.5 text-right whitespace-nowrap">Value Used</th>
                                  <th className="py-1.5 px-2.5 text-left whitespace-nowrap">Rule / Methodology &amp; Source</th>
                                  <th className="py-1.5 px-2.5 text-center whitespace-nowrap">Tag</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-[#161f30]">
                                {(dcfModel.valuation_methodology.assumptions || []).map((a: any, idx: number) => (
                                  <tr key={idx} className="hover:bg-[#131a29]">
                                    <td className="py-1.5 px-2.5 font-sans font-semibold text-slate-200">{a.parameter}</td>
                                    <td className="py-1.5 px-2.5 text-right text-amber-300 font-semibold whitespace-nowrap tabular-nums">{a.value}</td>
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

                        {/* Complete Input Provenance & Tag (Mobile Stacked Cards + Desktop Table) */}
                        <div className="bg-[#0d1220] border border-[#1f293d] rounded-md overflow-hidden">
                          <div className="px-3 py-2 bg-[#0b0f19] border-b border-[#1f293d] text-[10px] font-bold text-emerald-400 uppercase">
                            Input Data Sources &amp; Complete Provenance Labels
                          </div>
                          <div className="md:hidden divide-y divide-[#161f30]">
                            {(dcfModel.valuation_methodology.data_sources || []).map((ds: any, idx: number) => (
                              <div key={idx} className="p-3 space-y-1.5 text-[10px]">
                                <div className="flex items-start justify-between gap-2">
                                  <div className="min-w-0">
                                    <div className="font-semibold text-slate-200">{ds.input}</div>
                                    <span className={`inline-block mt-0.5 px-1 py-0.2 rounded text-[8px] font-bold border ${
                                      ds.type_tag === 'REPORTED'
                                        ? 'bg-emerald-950/60 text-emerald-300 border-emerald-500/30'
                                        : ds.type_tag === 'CALCULATED'
                                        ? 'bg-sky-950/60 text-sky-300 border-sky-500/30'
                                        : ds.type_tag === 'ESTIMATE'
                                        ? 'bg-purple-950/60 text-purple-300 border-purple-500/30'
                                        : 'bg-amber-950/60 text-amber-300 border-amber-500/30'
                                    }`}>
                                      {ds.type_tag || 'REPORTED'}
                                    </span>
                                  </div>
                                  <div className="text-right shrink-0">
                                    <div className="text-emerald-300 font-semibold">{ds.value}</div>
                                    <div className="text-[9px] text-slate-500">{ds.currency || activeCurrency} · {ds.units || 'exact'}</div>
                                  </div>
                                </div>
                                <div className="text-slate-400 break-words">{ds.source}</div>
                                <div className="text-[9px] text-cyan-300/90 break-all">{ds.xbrl_tag || ds.tag_or_series}</div>
                                {ds.adjustments && ds.adjustments !== 'None' && (
                                  <div className="text-[9px] text-amber-300/80 break-words">Adj: {ds.adjustments}</div>
                                )}
                                <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-[9px] text-slate-400 pt-0.5 border-t border-[#161f30]">
                                  <span>Period: <strong className="text-slate-200">{ds.reporting_period || '--'}</strong></span>
                                  <span>Filed: {ds.filing_date || ds.as_of || '--'}</span>
                                  <span className="break-all">Accn: {ds.accession_number || 'N/A'}</span>
                                </div>
                              </div>
                            ))}
                          </div>
                          <div className="hidden md:block overflow-x-auto">
                            <table className="w-full text-left text-[10px] font-mono">
                              <thead className="bg-[#0b0f19] text-slate-500 border-b border-[#161f30] font-sans uppercase">
                                <tr>
                                  <th className="py-1.5 px-2.5 text-left whitespace-nowrap">Input &amp; Type</th>
                                  <th className="py-1.5 px-2.5 text-right whitespace-nowrap">Value &amp; Units</th>
                                  <th className="py-1.5 px-2.5 text-left whitespace-nowrap">Source, Tag, CIK &amp; Adjustments</th>
                                  <th className="py-1.5 px-2.5 text-right whitespace-nowrap">Period / Filed / Accn</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-[#161f30]">
                                {(dcfModel.valuation_methodology.data_sources || []).map((ds: any, idx: number) => (
                                  <tr key={idx} className="hover:bg-[#131a29]">
                                    <td className="py-1.5 px-2.5">
                                      <div className="font-sans font-semibold text-slate-200">{ds.input}</div>
                                      <span className={`inline-block mt-0.5 px-1 py-0.2 rounded text-[8px] font-bold border ${
                                        ds.type_tag === 'REPORTED'
                                          ? 'bg-emerald-950/60 text-emerald-300 border-emerald-500/30'
                                          : ds.type_tag === 'CALCULATED'
                                          ? 'bg-sky-950/60 text-sky-300 border-sky-500/30'
                                          : ds.type_tag === 'ESTIMATE'
                                          ? 'bg-purple-950/60 text-purple-300 border-purple-500/30'
                                          : 'bg-amber-950/60 text-amber-300 border-amber-500/30'
                                      }`}>
                                        {ds.type_tag || 'REPORTED'}
                                      </span>
                                    </td>
                                    <td className="py-1.5 px-2.5 text-right tabular-nums whitespace-nowrap">
                                      <div className="text-emerald-300 font-semibold">{ds.value}</div>
                                      <div className="text-[9px] text-slate-500">{ds.currency || activeCurrency} · {ds.units || 'exact'}</div>
                                    </td>
                                    <td className="py-1.5 px-2.5 text-slate-400 max-w-[260px]">
                                      <div className="truncate" title={ds.source}>{ds.source}</div>
                                      <div className="text-[9px] text-cyan-300/90 mt-0.5 truncate" title={ds.xbrl_tag || ds.tag_or_series}>{ds.xbrl_tag || ds.tag_or_series}</div>
                                      {ds.adjustments && ds.adjustments !== 'None' && (
                                        <div className="text-[9px] text-amber-300/80 mt-0.5 break-words">Adj: {ds.adjustments}</div>
                                      )}
                                    </td>
                                    <td className="py-1.5 px-2.5 text-right text-slate-400 whitespace-nowrap tabular-nums">
                                      <div className="text-slate-200">{ds.reporting_period || '--'}</div>
                                      <div className="text-[9px] text-slate-500">Filed: {ds.filing_date || ds.as_of || '--'}</div>
                                      <div className="text-[9px] text-slate-500">{ds.accession_number || 'N/A'}</div>
                                    </td>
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
              <div className={`grid grid-cols-1 ${includeDcf ? 'lg:grid-cols-3' : 'lg:grid-cols-2'} gap-5 min-w-0`}>
                {/* EV -> Equity Bridge & Dual Terminal Cross-Check */}
                {includeDcf && (
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2 min-w-0 overflow-hidden">
                    <h3 className="font-bold text-amber-400 font-sans uppercase border-b border-[#1a2233] pb-2">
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
                      <div key={lbl} className="flex items-start justify-between gap-2 py-1 border-b border-[#161f30] last:border-0 min-w-0">
                        <span className="text-slate-400 font-sans min-w-0 break-words">{lbl}</span>
                        <span className="text-slate-200 font-semibold text-right shrink-0 tabular-nums whitespace-nowrap">{val}</span>
                      </div>
                    ))}
                  </div>
                )}

                {/* Market-Specific WACC Build & Historical Drivers */}
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2 min-w-0 overflow-hidden">
                  <h3 className="font-bold text-sky-400 font-sans uppercase border-b border-[#1a2233] pb-2">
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
                    <div key={lbl} className="flex items-start justify-between gap-2 py-1 border-b border-[#161f30] last:border-0 min-w-0">
                      <span className="text-slate-400 font-sans min-w-0 break-words">{lbl}</span>
                      <span className="text-slate-200 font-semibold text-right shrink-0 tabular-nums whitespace-nowrap">{val}</span>
                    </div>
                  ))}
                </div>

                {/* Market Cap Segment, Valuation Comparison & Heuristic Moat Evidence */}
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2.5 min-w-0 overflow-hidden">
                  <div className="flex flex-wrap items-center justify-between border-b border-[#1a2233] pb-2 gap-2 min-w-0">
                    <h3 className="font-bold text-emerald-400 font-sans uppercase truncate">
                      Segment, Valuation &amp; Economic Moat
                    </h3>
                    <span className="px-1.5 py-0.5 rounded text-[8px] font-bold bg-amber-950/60 text-amber-300 border border-amber-500/30 shrink-0">
                      HEURISTIC
                    </span>
                  </div>
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex items-start justify-between gap-2 py-1 border-b border-[#161f30] min-w-0">
                      <span className="text-slate-400 font-sans shrink-0">Market Cap Segment</span>
                      <span className="text-blue-300 font-semibold text-right min-w-0 break-words">
                        {dcfModel.buffet_layers?.market_cap_segment?.label || 'N/A'}
                      </span>
                    </div>
                    {dcfModel.buffet_layers?.market_cap_segment?.basis && (
                      <div className="text-[10px] text-slate-500 break-words">
                        {dcfModel.buffet_layers.market_cap_segment.basis}
                      </div>
                    )}
                    <div className="flex items-start justify-between gap-2 py-1 border-b border-[#161f30] min-w-0">
                      <span className="text-slate-400 font-sans shrink-0">Price vs Base IV</span>
                      <span className={`font-bold text-right min-w-0 break-words ${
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
                    <div className="flex items-start justify-between gap-2 py-1 border-b border-[#161f30] min-w-0">
                      <span className="text-slate-400 font-sans shrink-0">Heuristic Moat Type</span>
                      <span
                        className="text-amber-300 font-semibold text-right min-w-0 break-words"
                        title={`${(dcfModel.buffet_layers?.moat_assessment?.moat_types || [dcfModel.buffet_layers?.layer2?.moat_type || 'None']).join(' · ')} (${dcfModel.moat_analysis?.moat_score ?? 0}/10)`}
                      >
                        {(dcfModel.buffet_layers?.moat_assessment?.moat_types || [dcfModel.buffet_layers?.layer2?.moat_type || 'None']).join(' · ')} ({dcfModel.moat_analysis?.moat_score ?? 0}/10)
                      </span>
                    </div>
                  </div>
                  {dcfModel.buffet_layers?.layer2?.moat_reason && (
                    <div className="text-[10px] text-slate-300 break-words">{dcfModel.buffet_layers.layer2.moat_reason}</div>
                  )}
                  {dcfModel.buffet_layers?.moat_assessment?.evidence && (
                    <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2 text-[10px] space-y-1 min-w-0">
                      <div className="text-[9px] font-bold text-slate-400 uppercase">Quantitative Moat Evidence</div>
                      <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-slate-300 min-w-0">
                        <div className="min-w-0 truncate">ROIC Trend: <strong className="text-slate-100">{dcfModel.buffet_layers.moat_assessment.evidence.roic_trend}</strong></div>
                        <div className="min-w-0 truncate">GM 5Y Std: <strong className="text-slate-100">{dcfModel.buffet_layers.moat_assessment.evidence.gross_margin_std_5y_pct != null ? `${dcfModel.buffet_layers.moat_assessment.evidence.gross_margin_std_5y_pct}%` : 'N/A'}</strong></div>
                        <div className="min-w-0 truncate">R&amp;D Intensity: <strong className="text-slate-100">{dcfModel.buffet_layers.moat_assessment.evidence.rd_intensity_pct != null ? `${dcfModel.buffet_layers.moat_assessment.evidence.rd_intensity_pct}%` : 'N/A'}</strong></div>
                        <div className="min-w-0 truncate">Reinvestment: <strong className="text-slate-100">{dcfModel.buffet_layers.moat_assessment.evidence.reinvestment_rate_pct != null ? `${dcfModel.buffet_layers.moat_assessment.evidence.reinvestment_rate_pct}%` : 'N/A'}</strong></div>
                        <div className="col-span-2 min-w-0 truncate">5Y FCF Conversion: <strong className="text-emerald-300">{dcfModel.buffet_layers.moat_assessment.evidence.fcf_conversion_pct != null ? `${dcfModel.buffet_layers.moat_assessment.evidence.fcf_conversion_pct}%` : 'N/A'}</strong></div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setShowMoatRubric((v) => !v)}
                        className="text-[9px] text-blue-300 hover:underline pt-1 inline-flex items-center gap-1"
                      >
                        {showMoatRubric ? 'Hide Published Moat Heuristic Rubric' : 'View Published Moat Heuristic Rubric'}
                      </button>
                      {showMoatRubric && (
                        <div className="pt-1.5 border-t border-[#161f30] space-y-1 text-[9px] text-slate-400">
                          {(dcfModel.buffet_layers.moat_assessment.rubric || []).map((rb: any) => (
                            <div key={rb.moat_type}>
                              <strong className="text-amber-300">{rb.moat_type}:</strong> {rb.required_evidence}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>

              {/* Phase 3: 4 Separate, Uncombined Ratings (Quality vs Financial Health vs Moat vs Valuation) */}
              {dcfModel.buffet_layers?.separate_ratings && (
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
                    <h3 className="font-bold text-slate-100 uppercase">
                      Independent Assessment Dimensions (Buffett-Style Quality Screen)
                    </h3>
                    <span className="text-[10px] text-slate-400">
                      {dcfModel.buffet_layers.separate_ratings.combined_verdict_note}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
                    {(['business_quality', 'financial_health', 'economic_moat', 'valuation'] as const).map((rk) => {
                      const item = dcfModel.buffet_layers.separate_ratings[rk];
                      if (!item) return null;
                      const badgeCls =
                        item.rating?.startsWith('Strong') || item.rating?.startsWith('Wide') || item.rating === 'Below Base Value'
                          ? 'bg-emerald-950/70 text-emerald-300 border-emerald-500/40'
                          : item.rating?.startsWith('Weak') || item.rating === 'Above Base Value' || item.rating === 'Withheld'
                          ? 'bg-rose-950/70 text-rose-300 border-rose-500/40'
                          : 'bg-amber-950/70 text-amber-300 border-amber-500/40';
                      const evList: string[] = Array.isArray(item.evidence)
                        ? item.evidence
                        : [
                            `Score: ${item.score}/${item.max_score} · Primary: ${item.primary_type}`,
                            item.reason || '',
                          ].filter(Boolean);
                      return (
                        <div key={rk} className="bg-[#0d1220] border border-[#1f293d] rounded p-3 space-y-2">
                          <div className="flex items-start justify-between gap-2">
                            <div className="text-[10px] font-bold text-slate-300 uppercase">{item.label}</div>
                            <span className="text-[8px] px-1 py-0.2 rounded bg-slate-800 text-slate-400 border border-slate-700 shrink-0">
                              {item.type_tag}
                            </span>
                          </div>
                          <div>
                            <span className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold border ${badgeCls}`}>
                              {item.rating}
                            </span>
                          </div>
                          <ul className="space-y-0.5 text-[10px] text-slate-400">
                            {evList.map((e, i) => (
                              <li key={i}>• {e}</li>
                            ))}
                          </ul>
                          {item.non_advisory_note && (
                            <div className="text-[9px] text-slate-500 pt-1 border-t border-[#161f30]">
                              {item.non_advisory_note}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Phase 3: Buffett-Style Quality Screen Layers (Failed Criteria Summary + Layer 1 / 2 / 3) */}
              {dcfModel.buffet_layers && (
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 min-w-0">
                  {/* Layer 1: Hard Filters */}
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2.5 min-w-0 overflow-hidden">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2 min-w-0">
                      <h3 className="font-bold text-blue-400 font-sans uppercase flex items-center gap-1.5 min-w-0">
                        <Shield className="w-4 h-4 shrink-0" />
                        <span className="truncate">Quality Screen: Hard Filters</span>
                      </h3>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold border shrink-0 whitespace-nowrap tabular-nums ${
                        dcfModel.buffet_layers.layer1?.status === 'PASS'
                          ? 'bg-emerald-900/40 text-emerald-400 border-emerald-500/30'
                          : dcfModel.buffet_layers.layer1?.status === 'FAIL'
                          ? 'bg-rose-900/40 text-rose-400 border-rose-500/30'
                          : 'bg-amber-900/40 text-amber-300 border-amber-500/30'
                      }`}>
                        {dcfModel.buffet_layers.layer1?.status} ({dcfModel.buffet_layers.layer1?.counts?.passed}/{dcfModel.buffet_layers.layer1?.counts?.total})
                      </span>
                    </div>
                    {dcfModel.buffet_layers.layer1?.failed_summary && (
                      <div className={`rounded p-2 text-[10px] border break-words ${
                        dcfModel.buffet_layers.layer1.failed_summary.failed_count > 0
                          ? 'bg-rose-950/35 border-rose-500/35 text-rose-200'
                          : dcfModel.buffet_layers.layer1.failed_summary.na_blocking_count > 0
                          ? 'bg-amber-950/35 border-amber-500/35 text-amber-200'
                          : 'bg-emerald-950/25 border-emerald-500/30 text-emerald-200'
                      }`}>
                        <div className="font-bold uppercase text-[9px] mb-0.5">
                          Hard-Filter Failure Summary
                        </div>
                        <div>{dcfModel.buffet_layers.layer1.failed_summary.summary_line}</div>
                      </div>
                    )}
                    <div className="divide-y divide-[#161f30]">
                      {(dcfModel.buffet_layers.layer1?.checks || []).map((c: any) => (
                        <div key={c.key} className="py-1.5 min-w-0">
                          <div className="flex items-start justify-between gap-2.5 min-w-0">
                            <div className="min-w-0 flex-1 break-words">
                              <div className="text-slate-200 font-sans font-medium flex items-center gap-1.5 flex-wrap">
                                <span>{c.label}</span>
                                <span className="text-[8px] font-mono px-1 rounded bg-[#161f30] text-slate-500 border border-[#243049] shrink-0">
                                  {c.tag}
                                </span>
                              </div>
                              {c.note && <div className="text-[10px] text-slate-500 mt-0.5 break-words">{c.note}</div>}
                            </div>
                            <div className="text-right shrink-0 max-w-[54%] min-w-0 flex items-start justify-end gap-1.5">
                              <div className="min-w-0 text-right tabular-nums">
                                <div className="text-slate-100 font-semibold truncate max-w-[130px] sm:max-w-[165px]" title={c.display}>{c.display}</div>
                                {c.threshold && c.threshold !== '-' && (
                                  <div className="text-[9px] text-slate-500 truncate max-w-[130px] sm:max-w-[165px]" title={`vs ${c.threshold}`}>vs {c.threshold}</div>
                                )}
                              </div>
                              <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border shrink-0 whitespace-nowrap ${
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
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2.5 min-w-0 overflow-hidden">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2 min-w-0">
                      <h3 className="font-bold text-amber-400 font-sans uppercase flex items-center gap-1.5 min-w-0">
                        <Layers className="w-4 h-4 shrink-0" />
                        <span className="truncate">Layer 2: Scorecard</span>
                      </h3>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {dcfModel.buffet_layers.layer2?.gated_by_layer1 && (
                          <span className="text-[9px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700 whitespace-nowrap">
                            Gated by L1
                          </span>
                        )}
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold border whitespace-nowrap ${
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
                        <div key={c.key} className="py-1.5 min-w-0">
                          <div className="flex items-start justify-between gap-2.5 min-w-0">
                            <div className="min-w-0 flex-1 break-words">
                              <div className="text-slate-200 font-sans font-medium">{c.label}</div>
                              {c.note && <div className="text-[10px] text-slate-500 mt-0.5 break-words">{c.note}</div>}
                            </div>
                            <div className="text-right shrink-0 max-w-[54%] min-w-0 flex items-start justify-end gap-1.5">
                              <div className="min-w-0 text-right tabular-nums">
                                <div className="text-slate-100 font-semibold truncate max-w-[130px] sm:max-w-[165px]" title={c.display}>{c.display}</div>
                                <div className="text-[9px] text-slate-500 truncate max-w-[130px] sm:max-w-[165px]" title={`vs ${c.threshold}`}>vs {c.threshold}</div>
                              </div>
                              <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border shrink-0 whitespace-nowrap ${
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
                      <div className="pt-2 border-t border-[#1a2233] text-[10px] text-slate-400 space-y-1 break-words min-w-0">
                        <div className="text-slate-300 font-bold">Technical Context ({dcfModel.buffet_layers.layer2.technicals.as_of})</div>
                        <div className="tabular-nums">
                          RSI(14): {dcfModel.buffet_layers.layer2.technicals.rsi14 ?? '--'} ({dcfModel.buffet_layers.layer2.technicals.label}) ·
                          MACD: {dcfModel.buffet_layers.layer2.technicals.macd_state ?? '--'} ·
                          Vol: {dcfModel.buffet_layers.layer2.technicals.volume_trend}
                        </div>
                        <div className="tabular-nums">
                          DMAs: 20D {curSym}{dcfModel.buffet_layers.layer2.technicals.sma20 ?? '--'} · 50D {curSym}{dcfModel.buffet_layers.layer2.technicals.sma50 ?? '--'} · 200D {curSym}{dcfModel.buffet_layers.layer2.technicals.sma200 ?? '--'}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Layer 3: Entry & Exit Signals */}
                  <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-2.5 min-w-0 overflow-hidden">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2 min-w-0">
                      <h3 className="font-bold text-emerald-400 font-sans uppercase flex items-center gap-1.5 min-w-0">
                        <Target className="w-4 h-4 shrink-0" />
                        <span className="truncate">Layer 3: Entry &amp; Exit</span>
                      </h3>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {dcfModel.buffet_layers.layer3?.gated_by_layer2 && (
                          <span className="text-[9px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700 whitespace-nowrap">
                            Gated by L2
                          </span>
                        )}
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold border whitespace-nowrap ${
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
                        <div key={c.key} className="py-1.5 min-w-0">
                          <div className="flex items-start justify-between gap-2.5 min-w-0">
                            <div className="min-w-0 flex-1 break-words">
                              <div className="text-slate-200 font-sans font-medium">{c.label}</div>
                              {c.note && <div className="text-[10px] text-slate-500 mt-0.5 break-words">{c.note}</div>}
                            </div>
                            <div className="text-right shrink-0 max-w-[54%] min-w-0 flex items-start justify-end gap-1.5">
                              <div className="min-w-0 text-right tabular-nums">
                                <div className="text-slate-100 font-semibold truncate max-w-[130px] sm:max-w-[165px]" title={c.display}>{c.display}</div>
                                <div className="text-[9px] text-slate-500 truncate max-w-[130px] sm:max-w-[165px]" title={`vs ${c.threshold}`}>vs {c.threshold}</div>
                              </div>
                              <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border shrink-0 whitespace-nowrap ${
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
                      <div className="pt-2 border-t border-[#1a2233] space-y-1 text-[10px] min-w-0">
                        <div className="flex items-start justify-between gap-2 min-w-0">
                          <span className="text-slate-400 font-sans min-w-0">Entry Ref / Buy Zone Max</span>
                          <span className="text-slate-100 font-semibold text-right shrink-0 tabular-nums whitespace-nowrap">
                            {curSym}{dcfModel.buffet_layers.layer3.levels.entry_reference} / {curSym}{dcfModel.buffet_layers.layer3.levels.buy_zone_max}
                          </span>
                        </div>
                        <div className="flex items-start justify-between gap-2 min-w-0">
                          <span className="text-slate-400 font-sans min-w-0 truncate" title={`Stop-Loss (${dcfModel.buffet_layers.layer3.levels.stop_method})`}>Stop-Loss ({dcfModel.buffet_layers.layer3.levels.stop_method})</span>
                          <span className="text-rose-300 font-semibold text-right shrink-0 tabular-nums whitespace-nowrap">{curSym}{dcfModel.buffet_layers.layer3.levels.stop_loss}</span>
                        </div>
                        <div className="flex items-start justify-between gap-2 min-w-0">
                          <span className="text-slate-400 font-sans min-w-0">Target 1 (0.85x) / Target 2 (1.0x)</span>
                          <span className="text-emerald-300 font-semibold text-right shrink-0 tabular-nums whitespace-nowrap">
                            {curSym}{dcfModel.buffet_layers.layer3.levels.target_1} / {curSym}{dcfModel.buffet_layers.layer3.levels.target_2}
                            {dcfModel.buffet_layers.layer3.levels.risk_reward_t1 ? ` (R:R ${dcfModel.buffet_layers.layer3.levels.risk_reward_t1})` : ''}
                          </span>
                        </div>
                        <div className="text-[9px] text-slate-500 pt-1 break-words">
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

              {/* Phase 7: Automatic 5-Check Identity & Period Reconciliation Gate */}
              {dcfModel.reconciliation_checks && (
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <CheckCircle2 className={`w-4 h-4 ${dcfModel.reconciliation_checks.all_passed ? 'text-emerald-400' : 'text-rose-400'}`} />
                      <h3 className="font-bold text-slate-100 uppercase">
                        Automatic Reconciliation Checks (Identities, Margins &amp; Periods)
                      </h3>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                        dcfModel.reconciliation_checks.all_passed
                          ? 'bg-emerald-950/70 text-emerald-300 border-emerald-500/40'
                          : 'bg-rose-950/70 text-rose-300 border-rose-500/40'
                      }`}>
                        {dcfModel.reconciliation_checks.summary}
                      </span>
                    </div>
                    {dcfModel.restatement_info?.has_amendments && (
                      <span className="text-[10px] px-2 py-0.5 rounded bg-amber-950/60 text-amber-300 border border-amber-500/30">
                        {dcfModel.restatement_info.amendment_count || 0} 10-K/A / 10-Q/A filings · Latest filing selected
                      </span>
                    )}
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
                    {(dcfModel.reconciliation_checks.checks || []).map((chk: any) => (
                      <div
                        key={chk.key}
                        className={`bg-[#0d1220] border rounded p-3 space-y-1.5 ${
                          chk.status === 'PASS'
                            ? 'border-emerald-500/25'
                            : chk.status === 'FAIL'
                            ? 'border-rose-500/45'
                            : 'border-[#1f293d]'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-1.5">
                          <span className="text-[10px] font-bold text-slate-200">{chk.label}</span>
                          <span className={`px-1.5 py-0.2 rounded text-[9px] font-bold border shrink-0 ${
                            chk.status === 'PASS'
                              ? 'bg-emerald-900/40 text-emerald-300 border-emerald-500/30'
                              : chk.status === 'FAIL'
                              ? 'bg-rose-900/40 text-rose-300 border-rose-500/30'
                              : 'bg-slate-800 text-slate-400 border-slate-700'
                          }`}>
                            {chk.status}
                          </span>
                        </div>
                        <div className="text-[10px] text-slate-300 break-words">
                          <span className="text-slate-500">Actual:</span> {chk.actual}
                        </div>
                        <div className="text-[9px] text-slate-400 break-words">{chk.detail}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Phase 4: Transparent 6-Component Research Quality Score */}
              {dcfModel.research_quality_score && (
                <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Shield className="w-4 h-4 text-sky-400" />
                      <h3 className="font-bold text-slate-100 uppercase">
                        Research Quality Score (Component Breakdown)
                      </h3>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                        dcfModel.research_quality_score.tier === 'High'
                          ? 'bg-emerald-950/70 text-emerald-300 border-emerald-500/40'
                          : dcfModel.research_quality_score.tier === 'Moderate'
                          ? 'bg-amber-950/70 text-amber-300 border-amber-500/40'
                          : 'bg-rose-950/70 text-rose-300 border-rose-500/40'
                      }`}>
                        {dcfModel.research_quality_score.total_score} / {dcfModel.research_quality_score.max_score} · {dcfModel.research_quality_score.tier}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowResearchQualityDetails((v) => !v)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[10px] text-blue-300 font-semibold"
                    >
                      {showResearchQualityDetails ? 'Collapse Breakdown' : 'Expand Breakdown'}
                      {showResearchQualityDetails ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    </button>
                  </div>
                  <div className="text-[10px] text-slate-400">
                    {dcfModel.research_quality_score.methodology_note}
                  </div>
                  {showResearchQualityDetails && (
                  <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                    {(dcfModel.research_quality_score.components || []).map((comp: any) => {
                      const pct = comp.max_points > 0 ? Math.min(100, Math.round((comp.points / comp.max_points) * 100)) : 0;
                      const barColor = pct >= 75 ? 'bg-emerald-500' : pct >= 45 ? 'bg-amber-400' : 'bg-rose-500';
                      return (
                        <div key={comp.key} className="bg-[#0d1220] border border-[#1f293d] rounded p-3 space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[10px] font-bold text-slate-200 uppercase">{comp.label}</span>
                            <span className="text-[11px] font-bold text-sky-300 whitespace-nowrap">
                              {comp.points} / {comp.max_points}
                            </span>
                          </div>
                          <div className="w-full h-1.5 bg-[#161f30] rounded-full overflow-hidden">
                            <div className={`h-full ${barColor}`} style={{ width: `${pct}%` }} />
                          </div>
                          <div className="flex items-center justify-between gap-2 text-[10px]">
                            <span className="text-slate-200 font-semibold">{comp.metric_value}</span>
                            <span className="text-[9px] px-1.5 py-0.2 rounded bg-slate-800 text-slate-300 border border-slate-700">
                              {comp.status}
                            </span>
                          </div>
                          <div className="text-[10px] text-slate-400 leading-snug">{comp.detail}</div>
                        </div>
                      );
                    })}
                  </div>
                  )}
                </div>
              )}

              {/* Phase 3: Primary-Filing Thesis Drivers, 10-K Risk Factors & Official Exchange Links */}
              <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <FileText className="w-4 h-4 text-cyan-400" />
                    <h3 className="font-bold text-slate-100 uppercase">
                      Primary-Filing Thesis Drivers &amp; Key Risk Factors
                    </h3>
                    {thesisData?.filing_form && (
                      <span className="px-2 py-0.5 rounded text-[9px] font-bold bg-cyan-950/60 text-cyan-300 border border-cyan-500/30">
                        {thesisData.filing_form} · {thesisData.filing_date || '--'}
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {(thesisData?.official_links || []).map((lnk: any) => (
                      <a
                        key={lnk.url}
                        href={lnk.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[10px] text-blue-300"
                      >
                        {lnk.label} ↗
                      </a>
                    ))}
                    <button
                      type="button"
                      onClick={() => setShowFilingThesis((v) => !v)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[10px] text-blue-300 font-semibold"
                    >
                      {showFilingThesis ? 'Collapse Excerpts' : 'Expand Excerpts'}
                      {showFilingThesis ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    </button>
                  </div>
                </div>

                {showFilingThesis && (thesisLoading ? (
                  <div className="text-xs text-slate-400 py-3">Fetching primary filing disclosures...</div>
                ) : (
                  <div className="space-y-3">
                    {thesisData?.nse_shareholding?.available && (
                      <div className="bg-[#0d1220] border border-[#1f293d] rounded p-2.5 text-[11px] flex flex-wrap gap-4">
                        <span>Promoter Holding: <strong className="text-slate-100">{thesisData.nse_shareholding.promoter_holding_pct}%</strong></span>
                        <span>Promoter Pledged: <strong className={thesisData.nse_shareholding.promoter_pledged_pct === 0 ? 'text-emerald-400' : 'text-amber-300'}>
                          {thesisData.nse_shareholding.promoter_pledged_pct != null ? `${thesisData.nse_shareholding.promoter_pledged_pct}%` : 'See XBRL'}
                        </strong></span>
                        <span className="text-slate-400">As of {thesisData.nse_shareholding.as_of_date} ({thesisData.nse_shareholding.source})</span>
                      </div>
                    )}

                    {(thesisData?.thesis_drivers?.length > 0 || thesisData?.key_risks?.length > 0) ? (
                      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                        <div className="bg-[#0d1220] border border-[#1f293d] rounded p-3 space-y-2">
                          <div className="text-[10px] font-bold text-emerald-400 uppercase">
                            MD&amp;A Value Drivers (Form 10-K Item 7 · REPORTED)
                          </div>
                          <ul className="space-y-1.5 text-[11px] font-sans text-slate-300">
                            {(thesisData.thesis_drivers || []).map((td: any, idx: number) => (
                              <li key={idx} className="leading-snug border-b border-[#161f30] pb-1.5 last:border-0">
                                <div>{td.text}</div>
                                <div className="text-[9px] font-mono text-slate-500 mt-0.5 break-all">
                                  {td.source} · Filed {td.filing_date} · Accn {td.accession_number}
                                </div>
                              </li>
                            ))}
                          </ul>
                        </div>
                        <div className="bg-[#0d1220] border border-[#1f293d] rounded p-3 space-y-2">
                          <div className="text-[10px] font-bold text-rose-400 uppercase">
                            Key Risk Factors (Form 10-K Item 1A · REPORTED)
                          </div>
                          <ul className="space-y-1.5 text-[11px] font-sans text-slate-300">
                            {(thesisData.key_risks || []).map((rk: any, idx: number) => (
                              <li key={idx} className="leading-snug border-b border-[#161f30] pb-1.5 last:border-0">
                                <div>• {rk.title}</div>
                                <div className="text-[9px] font-mono text-slate-500 mt-0.5 break-all">
                                  {rk.source} · Filed {rk.filing_date} · Accn {rk.accession_number}
                                </div>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    ) : (
                      <div className="text-[11px] text-slate-400 bg-[#0d1220] border border-[#1f293d] rounded p-3">
                        {thesisData?.extraction_note || 'Primary filing text excerpts unavailable; use the official filing links above.'}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {/* Linked 5-Year 3-Statement Forecast Table (Visually Shaded as PROJECTED) */}
              {includeDcf && (
              <div className="bg-[#121328] border border-amber-500/35 rounded-lg overflow-hidden shadow">
                <div className="px-4 py-3 bg-[#171733] border-b border-amber-500/30 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="px-2 py-0.5 rounded text-[9px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40 uppercase">
                      Projected Forecast (ASSUMPTION)
                    </span>
                    <h3 className="font-bold text-slate-100 uppercase">Linked 5-Year 3-Statement Forecast ({activeCurrency})</h3>
                  </div>
                  <span className="text-[10px] text-amber-200/80">
                    NOPAT + D&amp;A - (Maint + Growth CapEx) - ΔNWC · WACC {dcfModel.wacc_breakdown?.wacc_pct}%
                  </span>
                </div>
                <div className="md:hidden p-3 space-y-2.5">
                  {(dcfModel.forecast_3statement || []).map((row: any) => (
                    <div key={row.year_label} className="bg-[#171836] border border-amber-500/30 rounded-md p-3 space-y-2">
                      <div className="flex items-center justify-between gap-2 border-b border-amber-500/20 pb-1.5">
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-amber-300 text-xs">{row.year_label}</span>
                          <span className="text-[10px] px-1.5 py-0.2 rounded bg-amber-500/15 text-amber-200 border border-amber-500/30">
                            +{row.growth_pct}% YoY
                          </span>
                        </div>
                        <div className="text-right">
                          <div className="text-xs font-bold text-emerald-300">UFCF: {formatLarge(row.unlevered_fcf)}</div>
                          <div className="text-[9px] text-amber-300">PV: {formatLarge(row.present_value_ufcf)}</div>
                        </div>
                      </div>
                      <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-[10px]">
                        <div className="flex justify-between gap-1"><span className="text-slate-400">Revenue</span><span className="text-slate-100 font-semibold">{formatLarge(row.revenue)}</span></div>
                        <div className="flex justify-between gap-1"><span className="text-slate-400">EBITDA</span><span className="text-slate-200">{formatLarge(row.ebitda)} {row.ebitda_margin_pct != null ? `(${row.ebitda_margin_pct}%)` : ''}</span></div>
                        <div className="flex justify-between gap-1"><span className="text-slate-400">EBIT</span><span className="text-slate-200">{formatLarge(row.ebit)}</span></div>
                        <div className="flex justify-between gap-1"><span className="text-slate-400">NOPAT</span><span className="text-slate-200">{formatLarge(row.nopat)}</span></div>
                        <div className="flex justify-between gap-1"><span className="text-slate-400">D&amp;A</span><span className="text-slate-300">{formatLarge(row.depreciation_amortization)}</span></div>
                        <div className="flex justify-between gap-1"><span className="text-slate-400">ΔNWC</span><span className="text-slate-300">{formatLarge(row.delta_nwc)}</span></div>
                        <div className="flex justify-between gap-1"><span className="text-slate-400">Maint. CapEx</span><span className="text-slate-300">{formatLarge(row.maintenance_capex ?? row.capex)}</span></div>
                        <div className="flex justify-between gap-1"><span className="text-slate-400">Growth CapEx</span><span className="text-cyan-300">{formatLarge(row.growth_capex ?? 0)}</span></div>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full text-left font-mono tabular-nums">
                    <thead className="bg-[#14152d] border-b border-amber-500/25 text-[10px] font-sans text-amber-200/80 uppercase">
                      <tr>
                        <th className="py-2 px-3 text-left whitespace-nowrap">Est. Year</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">Growth</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">Revenue</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">EBITDA (%)</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">EBIT</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">NOPAT</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">D&amp;A</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">Maint. CapEx</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">Growth CapEx</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">ΔNWC</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap text-emerald-300">Unlev. FCF</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap text-amber-300">PV(UFCF)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#222446]">
                      {(dcfModel.forecast_3statement || []).map((row: any) => (
                        <tr key={row.year_label} className="hover:bg-[#191b38]">
                          <td className="py-2 px-3 font-bold text-amber-300">{row.year_label}</td>
                          <td className="py-2 px-3 text-right text-slate-300">{row.growth_pct}%</td>
                          <td className="py-2 px-3 text-right text-slate-100">{formatLarge(row.revenue)}</td>
                          <td className="py-2 px-3 text-right text-slate-200">
                            {formatLarge(row.ebitda)}
                            {row.ebitda_margin_pct != null && (
                              <span className="text-[9px] text-slate-400 ml-1">({row.ebitda_margin_pct}%)</span>
                            )}
                          </td>
                          <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.ebit)}</td>
                          <td className="py-2 px-3 text-right text-slate-200">{formatLarge(row.nopat)}</td>
                          <td className="py-2 px-3 text-right text-slate-400">{formatLarge(row.depreciation_amortization)}</td>
                          <td className="py-2 px-3 text-right text-slate-400">{formatLarge(row.maintenance_capex ?? row.capex)}</td>
                          <td className="py-2 px-3 text-right text-cyan-300/90">{formatLarge(row.growth_capex ?? 0)}</td>
                          <td className="py-2 px-3 text-right text-slate-400">{formatLarge(row.delta_nwc)}</td>
                          <td className="py-2 px-3 text-right font-semibold text-emerald-300">{formatLarge(row.unlevered_fcf)}</td>
                          <td className="py-2 px-3 text-right font-semibold text-amber-300">{formatLarge(row.present_value_ufcf)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              )}

              {/* Historical 3-Statement Source Table (Visually Shaded as HISTORICAL REPORTED) */}
              <div className="bg-[#0e161d] border border-emerald-500/25 rounded-lg overflow-hidden">
                <div className="px-4 py-3 bg-[#0a1117] border-b border-emerald-500/25 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="px-2 py-0.5 rounded text-[9px] font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/35 uppercase">
                        Historical (REPORTED)
                      </span>
                      <h3 className="font-bold text-slate-200 uppercase">Historical 3-Statement Source Table</h3>
                    </div>
                    <span className="text-[10px] text-slate-500">
                      Sourced from primary filings; Balance Sheet equality (&le;0.5%) &amp; Cash Flow reconciliation checks shown
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAuditTags((v) => !v)}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[11px] text-blue-300 font-semibold"
                  >
                    {showAuditTags ? 'Hide Exact Tag Trace' : 'Inspect XBRL / Ind-AS Tags & Accn'}
                    {showAuditTags ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
                <div className="md:hidden p-3 space-y-2.5">
                  {[...(dcfModel.historical_3statement_audit || [])].reverse().map((row: any) => {
                    const yrCheck = (dcfModel.verification_badge?.yearly_checks || []).find(
                      (c: any) => c.fiscal_year === row.fiscal_year
                    );
                    return (
                      <div key={row.fiscal_year} className="bg-[#0b131a] border border-emerald-500/25 rounded-md p-3 space-y-2">
                        <div className="flex items-center justify-between gap-2 border-b border-emerald-500/20 pb-1.5">
                          <div>
                            <span className="font-bold text-blue-400 text-xs">{row.fiscal_year}</span>
                            <span className="ml-2 text-[10px] text-slate-400">Filed {row.filed_date || row.end_date || '--'}</span>
                          </div>
                          <div className="text-[10px]">
                            <span className={yrCheck?.balance_sheet_status === 'PASS' ? 'text-emerald-400' : 'text-amber-300'}>
                              BS:{yrCheck?.balance_sheet_status || '--'}
                            </span>
                            {' · '}
                            <span className={yrCheck?.cash_flow_status === 'PASS' ? 'text-emerald-400' : 'text-amber-300'}>
                              CF:{yrCheck?.cash_flow_status || '--'}
                            </span>
                          </div>
                        </div>
                        <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-[10px]">
                          <div className="flex justify-between gap-1"><span className="text-slate-400">Revenue</span><span className="text-slate-100 font-semibold">{formatLarge(row.revenue)}</span></div>
                          <div className="flex justify-between gap-1"><span className="text-slate-400">EBIT</span><span className="text-slate-200">{formatLarge(row.operating_income)}</span></div>
                          <div className="flex justify-between gap-1"><span className="text-slate-400">Net Inc</span><span className="text-slate-200">{formatLarge(row.net_income)}</span></div>
                          <div className="flex justify-between gap-1"><span className="text-slate-400">ROIC%</span><span className="text-slate-200">{row.roic_pct != null ? `${row.roic_pct}%` : '--'}</span></div>
                          <div className="flex justify-between gap-1"><span className="text-slate-400">Assets</span><span className="text-slate-300">{formatLarge(row.total_assets)}</span></div>
                          <div className="flex justify-between gap-1"><span className="text-slate-400">Equity</span><span className="text-slate-300">{formatLarge(row.stockholders_equity)}</span></div>
                          <div className="flex justify-between gap-1"><span className="text-slate-400">OCF</span><span className="text-slate-200">{formatLarge(row.operating_cash_flow)}</span></div>
                          <div className="flex justify-between gap-1"><span className="text-slate-400">CapEx</span><span className="text-slate-400">{formatLarge(row.capex)}</span></div>
                          <div className="col-span-2 flex justify-between gap-1 pt-0.5 border-t border-[#161f30]">
                            <span className="text-slate-400">Free Cash Flow</span>
                            <span className={`font-semibold ${(row.free_cash_flow || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>{formatLarge(row.free_cash_flow)}</span>
                          </div>
                        </div>
                        {showAuditTags && row.audit_tags && (
                          <div className="bg-[#080c13] rounded p-2 text-[9px] text-slate-400 space-y-0.5 break-all">
                            {Object.entries(row.audit_tags).map(([field, tag]: [string, any]) => (
                              <div key={field}>
                                <span className="text-slate-500">{field}:</span>{' '}
                                <span className="text-cyan-300">{String(tag)}</span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full text-left font-mono tabular-nums">
                    <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] font-sans text-slate-400 uppercase">
                      <tr>
                        <th className="py-2 px-3 text-left whitespace-nowrap">FY</th>
                        <th className="py-2 px-3 text-left whitespace-nowrap">Filed</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">Revenue</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">EBIT</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">Net Inc</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">Assets</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">Equity</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">OCF</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">CapEx</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">FCF</th>
                        <th className="py-2 px-3 text-right whitespace-nowrap">ROIC%</th>
                        <th className="py-2 px-3 text-center whitespace-nowrap">Reconciliation</th>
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
              <>
                <div className="md:hidden space-y-2.5">
                  {lineItems.map((item) => (
                    <div key={item} className="bg-[#0d1220] border border-[#1f293d] rounded-md p-3 space-y-2">
                      <div className="text-xs font-bold text-slate-200 border-b border-[#161f30] pb-1.5 break-words">{item}</div>
                      <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-[10px]">
                        {dates.map((d) => {
                          const val = data[d]?.[item];
                          return (
                            <div key={d} className="flex justify-between gap-2">
                              <span className="text-slate-500">{d}</span>
                              <span className="text-slate-200 font-semibold">{val !== null && val !== undefined ? formatLarge(val) : '--'}</span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="hidden md:block overflow-x-auto">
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
              </>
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

          {/* Active Chain (Mobile Stacked Cards + Desktop Table) */}
          <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4">
            <h3 className="font-bold text-slate-200 text-xs mb-3">Strike Positioning &amp; Open Interest Matrix</h3>
            <div className="md:hidden space-y-2">
              {optAnalytics?.gex_by_strike?.slice(0, 35).map((s) => {
                const isCW = s.strike === optAnalytics.call_wall;
                const isPW = s.strike === optAnalytics.put_wall;
                return (
                  <div
                    key={s.strike}
                    className={`bg-[#0d1220] border rounded-md p-3 space-y-1.5 text-[10px] ${
                      isCW ? 'border-emerald-500/40' : isPW ? 'border-rose-500/40' : 'border-[#1f293d]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 font-bold text-slate-100 text-xs">
                        <span>${s.strike}</span>
                        {isCW && <span className="text-[8px] bg-emerald-500 text-slate-950 px-1 rounded">CW</span>}
                        {isPW && <span className="text-[8px] bg-rose-500 text-white px-1 rounded">PW</span>}
                      </div>
                      <span className={`font-bold ${s.net_gex >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        Net GEX: {s.net_gex > 0 ? `+${s.net_gex.toFixed(2)}` : s.net_gex.toFixed(2)}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-x-4 gap-y-1 pt-1 border-t border-[#161f30]">
                      <div className="flex justify-between"><span className="text-slate-500">Call OI / GEX</span><span className="text-emerald-400">{s.call_oi.toLocaleString()} / {s.call_gex.toFixed(2)}</span></div>
                      <div className="flex justify-between"><span className="text-slate-500">Put OI / GEX</span><span className="text-rose-400">{s.put_oi.toLocaleString()} / {s.put_gex.toFixed(2)}</span></div>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left font-mono tabular-nums">
              <thead className="bg-[#0c101a] border-b border-[#1f293d] text-[10px] font-sans text-slate-400 uppercase">
                <tr>
                  <th className="py-2 px-2 text-right whitespace-nowrap">Call OI</th>
                  <th className="py-2 px-2 text-right whitespace-nowrap">Call GEX</th>
                  <th className="py-2 px-2 text-right bg-[#151d2e] font-bold text-blue-400 whitespace-nowrap">STRIKE</th>
                  <th className="py-2 px-2 text-right whitespace-nowrap">Put GEX</th>
                  <th className="py-2 px-2 text-right whitespace-nowrap">Put OI</th>
                  <th className="py-2 px-2 text-right font-bold whitespace-nowrap">Net GEX</th>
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
                      <td className="py-1.5 px-2 text-right font-bold bg-[#151d2e] text-slate-100 whitespace-nowrap">
                        <span className="inline-flex items-center justify-end gap-1">
                          ${s.strike}
                          {isCW && <span className="text-[8px] bg-emerald-500 text-slate-950 px-1 rounded">CW</span>}
                          {isPW && <span className="text-[8px] bg-rose-500 text-white px-1 rounded">PW</span>}
                        </span>
                      </td>
                      <td className="py-1.5 px-2 text-right text-rose-400">{s.put_gex.toFixed(2)}</td>
                      <td className="py-1.5 px-2 text-right text-slate-300">{s.put_oi.toLocaleString()}</td>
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
        </div>
      )}

      {/* TAB 5: INSIDER TRADES */}
      {activeTab === 'insider' && (
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 font-mono text-xs">
          <h3 className="font-bold text-slate-200 text-xs mb-3">SEC Form 4 Insider Transactions</h3>
          <div className="md:hidden space-y-2.5">
            {insiders.length === 0 ? (
              <div className="text-center py-8 text-slate-500">No recent insider transactions reported.</div>
            ) : (
              insiders.map((item, idx) => {
                const isBuy = String(item['Transaction']).toLowerCase().includes('buy');
                return (
                  <div key={idx} className="bg-[#0d1220] border border-[#1f293d] rounded-md p-3 space-y-1.5 text-[10px]">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-slate-200">{item['Insider Trading']}</div>
                        <div className="text-slate-500">{item['Relationship']} · {item['Date']}</div>
                      </div>
                      <span className={`font-bold shrink-0 ${isBuy ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {item['Transaction']}
                      </span>
                    </div>
                    <div className="grid grid-cols-3 gap-2 pt-1 border-t border-[#161f30]">
                      <div><div className="text-slate-500">Cost</div><div className="text-slate-200">${item['Cost']}</div></div>
                      <div><div className="text-slate-500">Shares</div><div className="text-slate-200">{item['#Shares']}</div></div>
                      <div><div className="text-slate-500">Value</div><div className="text-slate-100 font-semibold">${item['Value ($)']}</div></div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
          <div className="hidden md:block overflow-x-auto">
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
        </div>
      )}

      {/* TAB 6: STOCK NEWS */}
      {activeTab === 'news' && (
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 font-mono text-xs space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2">
            <h3 className="font-bold text-slate-200 text-xs">Headlines Mentioning {ticker.toUpperCase()}</h3>
            <span className="text-[10px] text-slate-400">
              Yahoo Finance · Strict ticker/company-in-headline filter · Tone is descriptive only (not an investment signal)
            </span>
          </div>
          <div className="space-y-2.5">
            {news.length === 0 ? (
              <div className="text-center py-8 text-slate-400 space-y-1">
                <div>No recent Yahoo Finance headlines explicitly name {ticker.toUpperCase()} or its company name.</div>
                <div className="text-[10px] text-slate-500">Unrelated broad-market stories are filtered out automatically.</div>
              </div>
            ) : (
              news.map((item, idx) => (
                <div
                  key={idx}
                  className="p-3 bg-[#141b2a] hover:bg-[#1a2336] rounded border border-[#1f293d] space-y-2 transition-colors"
                >
                  <div>
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium text-slate-200 hover:text-blue-400 flex items-center gap-1.5"
                    >
                      <span>{item.title}</span>
                      <ExternalLink className="w-3 h-3 text-slate-500 shrink-0" />
                    </a>
                    <div className="text-[10px] text-slate-500 mt-1 flex flex-wrap items-center gap-2">
                      <span>{item.source}</span>
                      <span>•</span>
                      <span>{item.date}</span>
                      {item.category && (
                        <>
                          <span>•</span>
                          <span className="text-slate-300">{item.category_theme || item.category}</span>
                        </>
                      )}
                    </div>
                  </div>
                  {(item.news_sentiment || item.fundamental_impact || item.market_reaction) && (
                    <div className="flex flex-wrap items-center gap-1.5 text-[9px]">
                      {item.news_sentiment && (
                        <span className={`px-1.5 py-0.5 rounded border ${
                          item.news_sentiment.label?.includes('Positive')
                            ? 'bg-emerald-950/40 text-emerald-300 border-emerald-500/25'
                            : item.news_sentiment.label?.includes('Negative')
                            ? 'bg-rose-950/40 text-rose-300 border-rose-500/25'
                            : 'bg-slate-800/70 text-slate-300 border-slate-700'
                        }`}>
                          Tone: {item.news_sentiment.label}
                        </span>
                      )}
                      {item.fundamental_impact && (
                        <span className="px-1.5 py-0.5 rounded border bg-sky-950/40 text-sky-300 border-sky-500/25">
                          Impact: {item.fundamental_impact.level}
                        </span>
                      )}
                      {item.market_reaction && (
                        <span className="px-1.5 py-0.5 rounded border bg-[#0d1220] text-slate-300 border-[#243049]">
                          Reaction: {item.market_reaction.status === 'Price Move Cited' ? item.market_reaction.direction : 'None cited'}
                        </span>
                      )}
                    </div>
                  )}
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
