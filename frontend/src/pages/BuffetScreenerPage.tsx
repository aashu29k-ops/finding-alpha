import React, { useEffect, useState, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import {
  Search, Shield, TrendingUp, Globe, AlertCircle, RefreshCw,
  CheckCircle2, XCircle, ChevronDown, ChevronUp, Download, ExternalLink,
  DollarSign, Clock, ArrowUpDown, ChevronLeft, ChevronRight, Zap, Layers, Target
} from 'lucide-react';

// ─── Types ─────────────────────────────────────────────────────────────────

interface LayerCheckItem {
  key: string;
  label: string;
  display: string;
  threshold: string;
  status: 'PASS' | 'FAIL' | 'NA';
  blocking: boolean;
  tag: string;
  note?: string | null;
}

interface LayerCounts {
  passed: number;
  failed: number;
  na: number;
  total: number;
}

interface FilterResult {
  actual?: number | string | null;
  value?: number | null;
  threshold?: number | string | null;
  pass: boolean;
  status?: string;
  label: string;
  note?: string;
}

interface BuffetStock {
  symbol: string;
  ticker: string;
  company_name?: string;
  company?: string;
  market: 'US' | 'IN';
  exchange?: string;
  index_tags?: string[];
  cik_or_isin?: string;
  currency: 'USD' | 'INR';
  currency_symbol: string;
  sector?: string;
  industry?: string;
  is_financial?: boolean;
  price: number | null;
  change_pct?: number | null;
  market_cap: number | null;
  market_cap_segment?: string | null;
  market_cap_segment_basis?: string | null;
  valuation_verdict?: string | null;
  valuation_code?: string | null;
  valuation_label?: string | null;
  price_vs_iv_pct?: number | null;
  pe?: number | null;
  roe?: number | null;
  roce_5y_avg?: number | null;
  roic_10y_avg?: number | null;
  de_ratio?: number | null;
  interest_coverage?: number | null;
  current_ratio?: number | null;
  revenue_cagr_5y?: number | null;
  profit_cagr_5y?: number | null;
  operating_margin?: number | null;
  fcf_margin?: number | null;
  wacc_pct?: number | null;
  risk_free_pct?: number | null;
  beta?: number | null;
  intrinsic_value: number | null;
  intrinsic_value_perpetuity?: number | null;
  intrinsic_value_exit_multiple?: number | null;
  graham_number?: number | null;
  epv_intrinsic_value?: number | null;
  iv_method?: string;
  margin_of_safety_pct: number | null;
  buy_zone_max?: number | null;
  owner_earnings_ttm?: number | null;
  free_cash_flow_ttm?: number | null;
  moat_score: number | null;
  moat_type?: string;
  moat_source?: string;
  moat_source_reason?: string;
  moat_reasons?: string[];
  quality_score?: number | null;
  consistent_positive_fcf?: boolean;
  buffet_pass: boolean;
  filters?: Record<string, FilterResult>;
  layers_available?: boolean;
  pipeline_stage?: number;
  pipeline_label?: string;
  layer1_status?: 'PASS' | 'FAIL' | 'INCOMPLETE' | 'UNVERIFIED';
  layer1_counts?: LayerCounts;
  layer1_checks?: LayerCheckItem[];
  layer2_status?: 'PASS' | 'FAIL' | 'INCOMPLETE' | 'UNVERIFIED';
  layer2_counts?: LayerCounts;
  layer2_checks?: LayerCheckItem[];
  layer3_status?: 'PASS' | 'FAIL' | 'INCOMPLETE' | 'UNVERIFIED';
  layer3_counts?: LayerCounts;
  layer3_checks?: LayerCheckItem[];
  entry_signal?: string;
  entry_reference?: number | null;
  stop_loss?: number | null;
  stop_method?: string | null;
  target_1?: number | null;
  target_2?: number | null;
  risk_reward_t1?: number | null;
  levels_note?: string | null;
  sentiment_label?: string | null;
  rsi14?: number | null;
  technical_label?: string | null;
  pct_from_200dma?: number | null;
  technicals_as_of?: string | null;
  base_period?: string | null;
  cik_label?: string | null;
  latest_accession_number?: string | null;
  eps_ttm?: number | null;
  eps_basis?: string | null;
  eps_period?: string | null;
  eps_type_tag?: string | null;
  cash_definition?: string | null;
  shares_basis?: string | null;
  verdict_withheld?: boolean;
  beta_high_flag?: boolean;
  beta_low_flag?: boolean;
  implied_g_from_exit_pct?: number | null;
  exit_implied_growth_warning?: string | null;
  valuation_range?: {
    bear_iv?: number | null;
    base_iv?: number | null;
    bull_iv?: number | null;
    base_perp_iv?: number | null;
    base_exit_iv?: number | null;
    range_low?: number | null;
    range_high?: number | null;
    market_price?: number | null;
    withheld?: boolean;
  } | null;
  scenarios?: Record<string, { label?: string; iv_blended?: number | null; upside_vs_price_pct?: number | null; assumptions?: any }> | null;
  reverse_dcf?: {
    implied_5y_rev_cagr_pct?: number | null;
    base_5y_rev_cagr_pct?: number | null;
    implied_yr5_ebitda_margin_pct?: number | null;
    base_yr5_ebitda_margin_pct?: number | null;
  } | null;
  sensitivity_grid?: {
    wacc_values_pct?: number[];
    term_g_values_pct?: number[];
    rows?: Array<{ wacc_pct: number; cells: Array<{ term_g_pct: number; iv_per_share: number | null; upside_pct: number | null; is_base_cell?: boolean }> }>;
  } | null;
  layer1_failed_summary?: {
    failed_count?: number;
    na_blocking_count?: number;
    summary_line?: string;
    failed_checks?: Array<{ key: string; label: string; display: string; threshold: string }>;
  } | null;
  separate_ratings?: {
    combined_verdict_note?: string;
    business_quality?: { label: string; rating: string; score: number; max_score: number; evidence: string[]; type_tag: string };
    financial_health?: { label: string; rating: string; score: number; max_score: number; evidence: string[]; type_tag: string };
    economic_moat?: { label: string; rating: string; score: number; max_score: number; is_heuristic?: boolean; primary_type?: string; moat_types?: string[]; reason?: string; type_tag: string };
    valuation?: { label: string; rating: string; verdict_code?: string; mos_pct?: number | null; non_advisory_note?: string; type_tag: string };
  } | null;
  moat_assessment?: {
    is_heuristic?: boolean;
    primary_type?: string;
    moat_types?: string[];
    evidence?: {
      roic_trend?: string;
      gross_margin_std_5y_pct?: number | null;
      rd_intensity_pct?: number | null;
      reinvestment_rate_pct?: number | null;
      fcf_conversion_pct?: number | null;
    };
  } | null;
  research_quality_score?: {
    total_score: number;
    max_score: number;
    tier: string;
    components?: Array<{
      key: string;
      label: string;
      points: number;
      max_points: number;
      status: string;
      metric_value: string;
      detail: string;
    }>;
  } | null;
  year1_revenue_check?: {
    status: string;
    withhold_verdict?: boolean;
    ytd_reported?: number | null;
    quarters_reported?: number | null;
    guided_remaining_q?: number | null;
    implied_floor?: number | null;
    year1_forecast?: number | null;
    yahoo_0y_consensus?: number | null;
    yahoo_0y_analysts?: number | null;
    anchor_basis?: string | null;
    warning?: string | null;
  } | null;
  reconciliation_checks?: {
    all_passed: boolean;
    withhold_verdict: boolean;
    passed_count: number;
    failed_count: number;
    total_checks: number;
    summary: string;
    failed_reasons?: string[];
    checks?: Array<{
      key: string;
      label: string;
      status: string;
      expected: string;
      actual: string;
      variance?: string | null;
      detail: string;
    }>;
  } | null;
  verdict_withhold_reasons?: string[];
  valuation_methodology?: {
    summary_narrative: string;
    method_used: string;
    is_financial_override?: boolean;
    data_sources?: Array<{
      input: string;
      value: string;
      source: string;
      tag_or_series: string;
      as_of: string;
      reporting_period?: string;
      filing_date?: string;
      accession_number?: string;
      cik?: string;
      xbrl_tag?: string;
      currency?: string;
      units?: string;
      type_tag?: string;
      adjustments?: string;
      analyst_count?: number | null;
    }>;
    assumptions?: Array<{ parameter: string; value: string; rule_or_source: string; data_source?: string; tag: string }>;
    steps?: Array<{ step: number; title: string; formula: string; calculation: string; result: string; sources?: string; tag: string }>;
  };
  verification_status?: string;
  filing_source?: string;
  latest_filing_date?: string;
  balance_sheet_check?: string;
  cash_flow_check?: string;
  promoter_holding_pct?: number | null;
  dcf_computed?: boolean;
}

interface ScreenerResponse {
  market: string;
  currency: 'USD' | 'INR';
  currency_symbol: string;
  index_filter: string;
  total_universe_matching: number;
  total_evaluated_in_market: number;
  total_passes_in_market: number;
  stage_counts?: { layer1: number; layer2: number; layer3: number };
  page: number;
  page_size: number;
  total_pages: number;
  data_freshness: string;
  disclaimer: string;
  stocks: BuffetStock[];
}

// ─── Formatting Helpers (Strict USD vs INR Separation) ──────────────────────

const formatMarketCap = (v: number | null | undefined, currency: 'USD' | 'INR', inrUnit: 'Cr' | 'M') => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return 'N/A';
  const n = Number(v);
  if (currency === 'INR') {
    if (inrUnit === 'Cr') {
      const cr = n / 1e7;
      if (Math.abs(cr) >= 100000) return `₹${(cr / 100000).toFixed(2)} L Cr`;
      return `₹${cr.toLocaleString('en-IN', { maximumFractionDigits: 1 })} Cr`;
    }
    return `₹${(n / 1e6).toLocaleString('en-IN', { maximumFractionDigits: 1 })} M`;
  }
  if (Math.abs(n) >= 1e12) return `$${(n / 1e12).toFixed(2)}T`;
  if (Math.abs(n) >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  return `$${n.toLocaleString()}`;
};

const fmtPrice = (v: number | null | undefined, sym: string) =>
  v !== null && v !== undefined && !Number.isNaN(Number(v)) ? `${sym}${Number(v).toFixed(2)}` : 'N/A';

const fmtPct = (v: number | null | undefined) =>
  v !== null && v !== undefined && !Number.isNaN(Number(v)) ? `${Number(v).toFixed(1)}%` : 'N/A';

const fmtNum = (v: number | null | undefined, dec = 2) =>
  v !== null && v !== undefined && !Number.isNaN(Number(v)) ? Number(v).toFixed(dec) : 'N/A';

const MoatBar: React.FC<{ score: number | null; align?: 'center' | 'right' }> = ({ score, align = 'right' }) => {
  if (score === null || score === undefined) return <span className="text-[10px] text-slate-500">N/A</span>;
  const pct = (score / 10) * 100;
  const color = score >= 7 ? 'bg-emerald-500' : score >= 4 ? 'bg-amber-500' : 'bg-rose-500';
  return (
    <div className={`flex items-center ${align === 'center' ? 'justify-center' : 'justify-end'} gap-1.5 whitespace-nowrap`}>
      <div className="w-12 h-1.5 bg-[#1f293d] rounded-full overflow-hidden shrink-0">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className={`text-[11px] font-mono tabular-nums font-bold ${score >= 7 ? 'text-emerald-400' : score >= 4 ? 'text-amber-400' : 'text-rose-400'}`}>
        {score}/10
      </span>
    </div>
  );
};

const VerificationPill: React.FC<{ status?: string }> = ({ status }) => {
  const s = status || 'PENDING_DCF';
  if (s === 'CHECKS_PASSED') {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-emerald-950/60 text-emerald-400 border border-emerald-500/30">
        <CheckCircle2 className="w-2.5 h-2.5" /> CHECKS PASSED
      </span>
    );
  }
  if (s === 'PARTIAL_CHECKS') {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-950/60 text-amber-300 border border-amber-500/30">
        <AlertCircle className="w-2.5 h-2.5" /> PARTIAL CHECKS
      </span>
    );
  }
  if (s === 'CHECK_WARNING') {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-rose-950/60 text-rose-400 border border-rose-500/30">
        <XCircle className="w-2.5 h-2.5" /> CHECK WARN
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-mono bg-[#161f30] text-slate-400 border border-[#243049]">
      <Clock className="w-2.5 h-2.5" /> PENDING DCF
    </span>
  );
};

const StatusPill: React.FC<{ status?: string; label?: string }> = ({ status, label }) => {
  const st = (status || 'NA').toUpperCase();
  if (st === 'PASS') {
    return (
      <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-emerald-900/40 text-emerald-400 border border-emerald-500/30">
        <CheckCircle2 className="w-2.5 h-2.5" /> {label || 'PASS'}
      </span>
    );
  }
  if (st === 'FAIL') {
    return (
      <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-rose-900/40 text-rose-400 border border-rose-500/30">
        <XCircle className="w-2.5 h-2.5" /> {label || 'FAIL'}
      </span>
    );
  }
  if (st === 'INCOMPLETE' || st === 'UNVERIFIED') {
    return (
      <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-900/40 text-amber-300 border border-amber-500/30">
        <AlertCircle className="w-2.5 h-2.5" /> {label || 'INCOMPLETE'}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-mono bg-slate-800/80 text-slate-400 border border-slate-700">
      {label || 'N/A'}
    </span>
  );
};

const SegmentBadge: React.FC<{ segment?: string | null; basis?: string | null }> = ({ segment, basis }) => {
  if (!segment || segment === 'N/A') {
    return <span className="text-[9px] font-mono text-slate-500">Seg: N/A</span>;
  }
  const colorMap: Record<string, string> = {
    'Mega Cap': 'bg-purple-950/60 text-purple-300 border-purple-500/30',
    'Large Cap': 'bg-blue-950/60 text-blue-300 border-blue-500/30',
    'Mid Cap': 'bg-sky-950/60 text-sky-300 border-sky-500/30',
    'Small Cap': 'bg-amber-950/60 text-amber-300 border-amber-500/30',
    'Micro Cap': 'bg-slate-800/80 text-slate-300 border-slate-600/50',
  };
  return (
    <span
      title={basis || segment}
      className={`inline-block px-1.5 py-0.2 rounded text-[9px] font-mono border ${colorMap[segment] || colorMap['Micro Cap']}`}
    >
      {segment}
    </span>
  );
};

const ValuationBadge: React.FC<{ verdict?: string | null; code?: string | null; label?: string | null }> = ({
  verdict, code, label,
}) => {
  const v = (verdict || 'N/A').toUpperCase();
  if (v === 'UNDERVALUED') {
    return (
      <span
        title={label || 'Below Base Intrinsic Value'}
        className="inline-block px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-emerald-950/70 text-emerald-400 border border-emerald-500/40"
      >
        {code === 'DEEP_UNDERVALUED' ? 'BELOW BASE (≥30% MoS)' : 'BELOW BASE VALUE'}
      </span>
    );
  }
  if (v === 'FAIRLY VALUED') {
    return (
      <span
        title={label || 'Fairly valued vs 3-Stmt IV'}
        className="inline-block px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-950/70 text-amber-300 border border-amber-500/40"
      >
        FAIRLY VALUED
      </span>
    );
  }
  if (v === 'OVERVALUED') {
    return (
      <span
        title={label || 'Overvalued vs 3-Stmt IV'}
        className="inline-block px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-rose-950/70 text-rose-400 border border-rose-500/40"
      >
        OVERVALUED
      </span>
    );
  }
  if (v === 'WITHHELD') {
    return (
      <span
        title={label || 'Valuation verdict withheld by Year 1 revenue guardrail'}
        className="inline-block px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-rose-950/80 text-rose-300 border border-rose-500/50"
      >
        WITHHELD
      </span>
    );
  }
  return (
    <span className="inline-block px-1.5 py-0.5 rounded text-[9px] font-mono bg-[#161f30] text-slate-400 border border-[#243049]">
      {label === 'Pending DCF' ? 'PENDING DCF' : 'VALUATION N/A'}
    </span>
  );
};

const LayerSignalPills: React.FC<{ stock: BuffetStock }> = ({ stock }) => {
  if (!stock.dcf_computed || !stock.layers_available) {
    return <span className="text-[10px] font-mono text-slate-500">Click Re-sync / DCF</span>;
  }
  const pillStyle = (st?: string) =>
    st === 'PASS'
      ? 'bg-emerald-900/50 text-emerald-300 border-emerald-500/40'
      : st === 'FAIL'
      ? 'bg-rose-900/50 text-rose-300 border-rose-500/40'
      : 'bg-amber-900/40 text-amber-300 border-amber-500/40';
  return (
    <div className="flex flex-col items-center gap-1">
      <div className="inline-flex items-center gap-1">
        <span
          title={`Layer 1 Hard Filters: ${stock.layer1_status || 'N/A'}`}
          className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold border ${pillStyle(stock.layer1_status)}`}
        >
          L1:{stock.layer1_status === 'PASS' ? '✓' : stock.layer1_status === 'FAIL' ? '✗' : '?'}
        </span>
        <span
          title={`Layer 2 Scorecard: ${stock.layer2_status || 'N/A'}`}
          className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold border ${pillStyle(stock.layer2_status)}`}
        >
          L2:{stock.layer2_status === 'PASS' ? '✓' : stock.layer2_status === 'FAIL' ? '✗' : '?'}
        </span>
        <span
          title={`Layer 3 Entry/Exit: ${stock.layer3_status || 'N/A'} (${stock.entry_signal || ''})`}
          className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold border ${pillStyle(stock.layer3_status)}`}
        >
          L3:{stock.layer3_status === 'PASS' ? '✓' : stock.layer3_status === 'FAIL' ? '✗' : '?'}
        </span>
      </div>
      {stock.entry_signal && (
        <span className={`text-[9px] font-mono ${
          stock.entry_signal === 'ENTRY ZONE'
            ? 'text-emerald-400 font-bold'
            : stock.entry_signal === 'EXIT TRIGGER'
            ? 'text-rose-400 font-bold'
            : 'text-slate-400'
        }`}>
          {stock.entry_signal}
        </span>
      )}
    </div>
  );
};

const CheckListRows: React.FC<{ checks: LayerCheckItem[] }> = ({ checks }) => (
  <div className="divide-y divide-[#1a2233]">
    {checks.map((c) => (
      <div key={c.key} className="py-1.5 text-[11px] font-mono min-w-0">
        <div className="flex items-start justify-between gap-2.5 min-w-0">
          <div className="min-w-0 flex-1 break-words">
            <div className="text-slate-300 font-sans font-medium flex items-center gap-1.5 flex-wrap min-w-0">
              <span className="break-words">{c.label}</span>
              <span className="text-[8px] font-mono px-1 rounded bg-[#161f30] text-slate-500 border border-[#243049] shrink-0">
                {c.tag}
              </span>
            </div>
            {c.note && <div className="text-[9px] text-slate-500 mt-0.5 leading-snug break-words">{c.note}</div>}
          </div>
          <div className="flex items-start justify-end gap-1.5 shrink-0 max-w-[54%] min-w-0">
            <div className="text-right min-w-0">
              <div
                className="text-slate-100 font-semibold tabular-nums truncate max-w-[130px] sm:max-w-[165px]"
                title={c.display || 'N/A'}
              >
                {c.display || 'N/A'}
              </div>
              {c.threshold && c.threshold !== '-' && (
                <div
                  className="text-[9px] text-slate-500 truncate max-w-[130px] sm:max-w-[165px]"
                  title={`vs ${c.threshold}`}
                >
                  vs {c.threshold}
                </div>
              )}
            </div>
            <div className="shrink-0 pt-0.5">
              <StatusPill status={c.status} />
            </div>
          </div>
        </div>
      </div>
    ))}
  </div>
);

// ─── Expanded Detail Panel (Layer 1, Layer 2, Layer 3 + Valuation + Audit) ─

const ExpandedDetail: React.FC<{
  stock: BuffetStock;
  inrUnit: 'Cr' | 'M';
  includeDcf: boolean;
  resyncing: boolean;
  onResync: (sym: string) => void;
  onOpenStock: (sym: string) => void;
}> = ({ stock, inrUnit, includeDcf, resyncing, onResync, onOpenStock }) => {
  const [showMethodDetails, setShowMethodDetails] = useState(false);
  const sym = stock.currency_symbol || (stock.currency === 'INR' ? '₹' : '$');
  const rawL1Checks = stock.layer1_checks || [];
  const l1Checks = includeDcf
    ? rawL1Checks
    : rawL1Checks.map((c) =>
        c.key === 'margin_of_safety'
          ? { ...c, display: 'Excluded (DCF Off)', threshold: 'Toggle DCF On', status: 'NA' as const, note: '3-Statement DCF Model deselected in toolbar' }
          : c
      );
  const l2Checks = stock.layer2_checks || [];
  const rawL3Checks = stock.layer3_checks || [];
  const l3Checks = includeDcf
    ? rawL3Checks
    : rawL3Checks.filter((c) => c.key !== 'entry_valuation');
  const vm = stock.valuation_methodology;

  return (
    <div className="p-4 bg-[#0d1220] border-t border-[#1f293d] space-y-4 overflow-hidden">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 min-w-0">
      {/* Card 1: BUFFET LAYER 1 CHECKS (Hard Filters) */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3 min-w-0 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2 pb-1.5 border-b border-[#1a2233] min-w-0">
          <h4 className="text-xs font-bold text-slate-200 font-sans flex items-center gap-1.5 min-w-0">
            <Shield className="w-3.5 h-3.5 text-blue-400 shrink-0" />
            <span className="truncate" title="LAYER 1: HARD FILTERS">LAYER 1: HARD FILTERS</span>
          </h4>
          <div className="flex items-center gap-1.5 shrink-0">
            {stock.layer1_counts && (
              <span className="text-[10px] font-mono tabular-nums text-slate-400">
                {stock.layer1_counts.passed}/{stock.layer1_counts.total}
              </span>
            )}
            <StatusPill status={stock.layer1_status} />
          </div>
        </div>
        {!stock.layers_available || l1Checks.length === 0 ? (
          <div className="text-[11px] font-mono text-slate-400 py-6 text-center space-y-2">
            <div>
              {stock.dcf_computed
                ? `Cached valuation for ${stock.symbol} needs refresh to populate Layer 1/2/3 checks and Market Cap segment.`
                : `3-Statement DCF not yet computed for ${stock.symbol}.`}
            </div>
            <button
              type="button"
              onClick={() => onResync(stock.symbol)}
              disabled={resyncing}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-300 text-[11px] font-semibold"
            >
            <RefreshCw className={`w-3 h-3 ${resyncing ? 'animate-spin' : ''}`} />
              Re-sync &amp; Compute Layers
            </button>
          </div>
        ) : (
          <div className="space-y-2 min-w-0">
            {stock.layer1_failed_summary && (
              <div className={`rounded px-2.5 py-1.5 text-[10px] font-mono border break-words ${
                (stock.layer1_failed_summary.failed_count || 0) > 0
                  ? 'bg-rose-950/35 border-rose-500/35 text-rose-200'
                  : (stock.layer1_failed_summary.na_blocking_count || 0) > 0
                  ? 'bg-amber-950/35 border-amber-500/35 text-amber-200'
                  : 'bg-emerald-950/25 border-emerald-500/30 text-emerald-200'
              }`}>
                <strong className="uppercase text-[9px] block">Failed Criteria Summary:</strong>
                <span>{stock.layer1_failed_summary.summary_line}</span>
              </div>
            )}
            <CheckListRows checks={l1Checks} />
          </div>
        )}
      </div>

      {/* Card 2: BUFFET LAYER 2 SCORECARD */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3 space-y-3 min-w-0 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-1.5 border-b border-[#1a2233] min-w-0">
          <h4 className="text-xs font-bold text-slate-200 font-sans flex items-center gap-1.5 min-w-0">
            <Layers className="w-3.5 h-3.5 text-amber-400 shrink-0" />
            <span className="truncate" title="LAYER 2: SCORECARD">LAYER 2: SCORECARD</span>
          </h4>
          <div className="flex items-center gap-1.5 shrink-0">
            {stock.layers_available && stock.layer1_status !== 'PASS' && (
              <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700 whitespace-nowrap">
                Gated by L1
              </span>
            )}
            <StatusPill status={stock.layer2_status} />
          </div>
        </div>

        {l2Checks.length > 0 ? (
          <CheckListRows checks={l2Checks} />
        ) : (
          <div className="text-[11px] font-mono text-slate-500 py-4 text-center">
            Run Re-sync to populate Moat Type, 30D Sentiment &amp; Technicals.
          </div>
        )}

        <div className="pt-2 border-t border-[#1a2233] space-y-1.5 text-[10px] font-mono min-w-0">
          <div className="flex items-start justify-between gap-2 min-w-0">
            <span className="text-slate-400 font-sans shrink-0">Market Cap Segment</span>
            <div className="text-right min-w-0">
              <SegmentBadge segment={stock.market_cap_segment} basis={stock.market_cap_segment_basis} />
            </div>
          </div>
          <div className="flex items-center justify-between gap-2 min-w-0">
            <span className="text-slate-400 font-sans shrink-0">Reconciliation Checks</span>
            <div className="shrink-0">
              <VerificationPill status={stock.verification_status} />
            </div>
          </div>
          <div className="flex items-start justify-between gap-2 min-w-0">
            <span className="text-slate-400 font-sans shrink-0">Source / BS / CF</span>
            <span
              className="text-slate-200 text-right min-w-0 break-words"
              title={`${stock.filing_source || 'N/A'} · ${stock.balance_sheet_check || '--'} · ${stock.cash_flow_check || '--'}`}
            >
              {stock.filing_source || 'N/A'} · {stock.balance_sheet_check || '--'} · {stock.cash_flow_check || '--'}
            </span>
          </div>
          {stock.base_period && (
            <div className="flex items-start justify-between gap-2 min-w-0">
              <span className="text-slate-400 font-sans shrink-0">Base / CIK / Accn</span>
              <span
                className="text-slate-200 text-right break-all min-w-0"
                title={`${stock.base_period} · ${stock.cik_label || '--'} · ${stock.latest_accession_number || '--'}`}
              >
                {stock.base_period} · {stock.cik_label || '--'} · {stock.latest_accession_number || '--'}
              </span>
            </div>
          )}
          {(stock.eps_ttm != null || stock.pe != null) && (
            <div className="flex items-start justify-between gap-2 min-w-0">
              <span className="text-slate-400 font-sans min-w-0">EPS / P/E ({stock.eps_basis || 'GAAP'} · {stock.eps_period || 'TTM'})</span>
              <span className="text-slate-200 text-right shrink-0 tabular-nums whitespace-nowrap">
                {fmtPrice(stock.eps_ttm, sym)} · {stock.pe != null ? `${Number(stock.pe).toFixed(1)}x` : 'N/A'}
              </span>
            </div>
          )}
          {stock.cash_definition && (
            <div className="text-slate-400 pt-0.5 break-words min-w-0">
              Cash Basis: <span className="text-slate-300">{stock.cash_definition}</span>
            </div>
          )}
          {stock.shares_basis && (
            <div className="text-slate-400 break-words min-w-0">
              Shares Basis: <span className="text-slate-300">{stock.shares_basis}</span>
            </div>
          )}
          {stock.moat_assessment && (
            <div className="bg-[#0c101a] border border-[#1f293d] rounded p-2 text-[9px] space-y-0.5 text-slate-400 min-w-0 break-words">
              <div className="font-bold text-amber-300 break-words">
                Heuristic Moat: {(stock.moat_assessment.moat_types || [stock.moat_source || 'None']).join(' · ')}
              </div>
              {stock.moat_assessment.evidence && (
                <div className="break-words leading-relaxed">
                  ROIC: {stock.moat_assessment.evidence.roic_trend || 'N/A'} · GM Std: {stock.moat_assessment.evidence.gross_margin_std_5y_pct != null ? `${stock.moat_assessment.evidence.gross_margin_std_5y_pct}%` : 'N/A'} · R&amp;D: {stock.moat_assessment.evidence.rd_intensity_pct != null ? `${stock.moat_assessment.evidence.rd_intensity_pct}%` : 'N/A'} · FCF Conv: {stock.moat_assessment.evidence.fcf_conversion_pct != null ? `${stock.moat_assessment.evidence.fcf_conversion_pct}%` : 'N/A'}
                </div>
              )}
            </div>
          )}
          {stock.separate_ratings && (
            <div className="bg-[#0c101a] border border-[#1f293d] rounded p-2 text-[9px] space-y-1 min-w-0">
              <div className="font-bold text-slate-300 uppercase">Separate Ratings (Not Buy/Sell)</div>
              <div className="grid grid-cols-2 gap-1.5 text-slate-400 min-w-0">
                <div className="min-w-0 truncate" title={stock.separate_ratings.business_quality?.rating}>Quality: <strong className="text-slate-200">{stock.separate_ratings.business_quality?.rating}</strong></div>
                <div className="min-w-0 truncate" title={stock.separate_ratings.financial_health?.rating}>Health: <strong className="text-slate-200">{stock.separate_ratings.financial_health?.rating}</strong></div>
                <div className="min-w-0 truncate" title={stock.separate_ratings.economic_moat?.rating}>Moat (Heur.): <strong className="text-amber-300">{stock.separate_ratings.economic_moat?.rating}</strong></div>
                <div className="min-w-0 truncate" title={stock.separate_ratings.valuation?.rating}>Valuation: <strong className="text-emerald-300">{stock.separate_ratings.valuation?.rating}</strong></div>
              </div>
            </div>
          )}
          {stock.research_quality_score && (
            <div className="bg-[#0c101a] border border-[#1f293d] rounded p-2 text-[9px] space-y-1 min-w-0">
              <div className="flex items-center justify-between gap-2 min-w-0">
                <span className="font-bold text-sky-300 uppercase truncate">Research Quality Score</span>
                <span className="font-bold text-slate-100 shrink-0 tabular-nums">
                  {stock.research_quality_score.total_score}/{stock.research_quality_score.max_score} ({stock.research_quality_score.tier})
                </span>
              </div>
              <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-slate-400 min-w-0">
                {(stock.research_quality_score.components || []).map((c) => (
                  <div key={c.key} className="flex justify-between gap-1 min-w-0" title={c.detail}>
                    <span className="truncate min-w-0">{c.label.split(' (')[0]}:</span>
                    <strong className="text-slate-200 shrink-0 tabular-nums">{c.points}/{c.max_points}</strong>
                  </div>
                ))}
              </div>
            </div>
          )}
          {stock.moat_source_reason && (
            <div className="text-slate-400 pt-1 break-words min-w-0">Moat Note: {stock.moat_source_reason}</div>
          )}
        </div>
      </div>

      {/* Card 3: BUFFET LAYER 3 ENTRY/EXIT + LINKED 3-STMT DCF */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3 flex flex-col justify-between gap-3 min-w-0 overflow-hidden">
        <div className="space-y-3 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-1.5 border-b border-[#1a2233] min-w-0">
            <h4 className="text-xs font-bold text-slate-200 font-sans flex items-center gap-1.5 min-w-0">
              <Target className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
              <span className="truncate" title="LAYER 3: ENTRY / EXIT & DCF">LAYER 3: ENTRY / EXIT &amp; DCF</span>
            </h4>
            <div className="flex items-center gap-1.5 shrink-0">
              {stock.layers_available && (stock.pipeline_stage ?? 0) < 2 && (
                <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700 whitespace-nowrap">
                  Gated by L2
                </span>
              )}
              <StatusPill status={stock.layer3_status} />
            </div>
          </div>

          {includeDcf ? (
            <div className="space-y-2 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-2 bg-[#0c101a] border border-[#1f293d] rounded px-2.5 py-2 font-mono min-w-0">
                <div className="min-w-0 flex-1">
                  <div className="text-[9px] text-slate-500 uppercase truncate" title="Valuation Verdict · Educational research, not investment advice">Valuation Verdict · Educational research</div>
                  <div className="text-[11px] text-slate-200 mt-0.5 break-words">{stock.valuation_label || 'N/A'}</div>
                </div>
                <div className="shrink-0">
                  <ValuationBadge
                    verdict={stock.valuation_verdict}
                    code={stock.valuation_code}
                    label={stock.valuation_label}
                  />
                </div>
              </div>
              {stock.verdict_withheld && (
                <div className="bg-rose-950/40 border border-rose-500/40 rounded px-2.5 py-2 font-mono text-[10px] text-rose-200 space-y-0.5">
                  <div className="font-bold text-rose-300">
                    AUTOMATIC RECONCILIATION / GUARDRAIL FAILED — VERDICT WITHHELD
                  </div>
                  {(stock.verdict_withhold_reasons || []).length > 0 ? (
                    (stock.verdict_withhold_reasons || []).map((r, idx) => (
                      <div key={idx}>• {r}</div>
                    ))
                  ) : (
                    <div>{stock.year1_revenue_check?.warning || 'Automatic verification check or Year 1 revenue guardrail failed.'}</div>
                  )}
                  <div className="text-[9px] text-rose-300/80 pt-0.5">
                    Educational research tool, not investment advice.
                  </div>
                </div>
              )}
              {stock.reconciliation_checks && (
                <div className="bg-[#0c101a] border border-[#1f293d] rounded px-2.5 py-1.5 font-mono text-[9px] space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-slate-400 uppercase font-bold">Phase 7 Identity &amp; Period Checks</span>
                    <span className={stock.reconciliation_checks.all_passed ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
                      {stock.reconciliation_checks.passed_count}/{stock.reconciliation_checks.total_checks} PASS
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {(stock.reconciliation_checks.checks || []).map((c) => (
                      <span
                        key={c.key}
                        title={c.detail}
                        className={`px-1.5 py-0.2 rounded border ${
                          c.status === 'PASS'
                            ? 'bg-emerald-950/40 text-emerald-300 border-emerald-500/30'
                            : c.status === 'FAIL'
                            ? 'bg-rose-950/40 text-rose-300 border-rose-500/30'
                            : 'bg-slate-800 text-slate-400 border-slate-700'
                        }`}
                      >
                        {c.label.split(' ')[0]}:{c.status}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {stock.year1_revenue_check && stock.year1_revenue_check.status === 'PASS' && !stock.verdict_withheld && (
                <div className="bg-emerald-950/25 border border-emerald-500/25 rounded px-2.5 py-1.5 font-mono text-[9px] text-emerald-300">
                  Year 1 Anchor PASS ({stock.year1_revenue_check.anchor_basis || 'YTD + Guidance / Consensus'}):
                  {' '}Yr1 {formatMarketCap(stock.year1_revenue_check.year1_forecast, stock.currency, inrUnit)}
                  {' '}≥ Floor {formatMarketCap(stock.year1_revenue_check.implied_floor, stock.currency, inrUnit)}
                </div>
              )}
            </div>
          ) : (
            <div className="bg-[#0c101a] border border-[#243049] rounded px-2.5 py-2 font-mono text-[10px] text-amber-300">
              3-Statement DCF Model deselected — screening on fundamentals, moat &amp; technical timing only.
            </div>
          )}

          {l3Checks.length > 0 && <CheckListRows checks={l3Checks} />}

          {/* Rule-based Levels & DCF Cross-Check */}
          {includeDcf && (
            <div className="pt-2 border-t border-[#1a2233] space-y-1 text-[11px] font-mono min-w-0">
              <div className="flex items-start justify-between gap-2 min-w-0">
                <span className="text-slate-400 font-sans min-w-0">Entry Ref / Buy Zone Max</span>
                <span className="text-slate-200 text-right shrink-0 tabular-nums whitespace-nowrap">
                  {fmtPrice(stock.entry_reference, sym)} / {fmtPrice(stock.buy_zone_max, sym)}
                </span>
              </div>
              <div className="flex items-start justify-between gap-2 min-w-0">
                <span className="text-slate-400 font-sans min-w-0 truncate" title={`Stop-Loss (${stock.stop_method || 'rule'})`}>Stop-Loss ({stock.stop_method || 'rule'})</span>
                <span className="text-rose-300 text-right shrink-0 tabular-nums whitespace-nowrap">{fmtPrice(stock.stop_loss, sym)}</span>
              </div>
              <div className="flex items-start justify-between gap-2 min-w-0">
                <span className="text-slate-400 font-sans min-w-0">Targets (0.85x / 1.0x IV)</span>
                <span className="text-emerald-300 text-right shrink-0 tabular-nums whitespace-nowrap">
                  {fmtPrice(stock.target_1, sym)} / {fmtPrice(stock.target_2, sym)}
                  {stock.risk_reward_t1 ? ` (R:R ${stock.risk_reward_t1})` : ''}
                </span>
              </div>
              <div className="flex items-start justify-between gap-2 pt-1 border-t border-[#161f30] min-w-0">
                <span className="text-slate-400 font-sans min-w-0">Bear / Base / Bull Range</span>
                <span className="text-amber-300 font-semibold text-right shrink-0 tabular-nums whitespace-nowrap">
                  {stock.valuation_range?.range_low != null && stock.valuation_range?.range_high != null
                    ? `${fmtPrice(stock.valuation_range.range_low, sym)} – ${fmtPrice(stock.valuation_range.range_high, sym)}`
                    : fmtPrice(stock.intrinsic_value, sym)}
                </span>
              </div>
              <div className="flex items-start justify-between gap-2 min-w-0">
                <span className="text-slate-400 font-sans min-w-0">Perp / Exit / Blended IV</span>
                <span className="text-slate-200 text-right shrink-0 tabular-nums whitespace-nowrap">
                  {fmtPrice(stock.intrinsic_value_perpetuity, sym)} / {fmtPrice(stock.intrinsic_value_exit_multiple, sym)} / {fmtPrice(stock.intrinsic_value, sym)}
                </span>
              </div>
              {stock.implied_g_from_exit_pct != null && (
                <div className={`text-[10px] ${stock.exit_implied_growth_warning ? 'text-amber-300' : 'text-slate-400'}`}>
                  Exit-Implied g: {stock.implied_g_from_exit_pct}%
                  {stock.exit_implied_growth_warning ? ' (Exceeds nominal GDP benchmark)' : ''}
                </div>
              )}
              {stock.beta_high_flag && (
                <div className="text-[10px] text-amber-300">
                  WACC Flag: Beta {stock.beta} &gt; 1.50 (higher Cost of Equity sensitivity)
                </div>
              )}
              {stock.beta_low_flag && (
                <div className="text-[10px] text-cyan-300">
                  Low Beta Info: Beta {stock.beta} &lt; 0.50 (low Cost of Equity raises Perpetuity IV sensitivity)
                </div>
              )}
              {stock.reverse_dcf && (
                <div className="text-[10px] text-purple-300/90">
                  Reverse DCF: Market implies {stock.reverse_dcf.implied_5y_rev_cagr_pct != null ? `${stock.reverse_dcf.implied_5y_rev_cagr_pct}% 5Y CAGR` : 'out-of-bounds CAGR'}
                  {' · '}
                  {stock.reverse_dcf.implied_yr5_ebitda_margin_pct != null ? `${stock.reverse_dcf.implied_yr5_ebitda_margin_pct}% Yr5 EBITDA%` : '--'}
                </div>
              )}
              {stock.sensitivity_grid?.rows && (
                <div className="pt-1.5 border-t border-[#161f30]">
                  <div className="text-[9px] text-slate-400 uppercase mb-1">Sensitivity (WACC 8–14% × Term g 2–3%)</div>
                  <div className="md:hidden space-y-1.5">
                    {(stock.sensitivity_grid.rows || []).filter((r) => [8, 10, 12, 14].includes(r.wacc_pct)).map((row) => (
                      <div key={row.wacc_pct} className="bg-[#0c101a] border border-[#1a2233] rounded p-1.5 space-y-1">
                        <div className="text-[9px] font-bold text-slate-300">WACC {row.wacc_pct}%</div>
                        <div className="grid grid-cols-5 gap-1 text-center text-[8px]">
                          {row.cells.map((c) => (
                            <div
                              key={c.term_g_pct}
                              className={`rounded py-0.5 ${
                                c.is_base_cell
                                  ? 'bg-blue-600/30 text-white font-bold'
                                  : (c.upside_pct ?? -1) >= 0
                                  ? 'bg-emerald-950/35 text-emerald-300'
                                  : 'bg-rose-950/35 text-rose-300'
                              }`}
                            >
                              <div className="text-slate-400">{c.term_g_pct}%</div>
                              <div>{c.iv_per_share != null ? `${sym}${Math.round(c.iv_per_share)}` : '--'}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="hidden md:block overflow-x-auto">
                    <table className="w-full text-right text-[9px] tabular-nums">
                      <thead className="text-slate-500">
                        <tr>
                          <th className="text-left pr-1 whitespace-nowrap">W\g</th>
                          {(stock.sensitivity_grid.term_g_values_pct || []).map((g) => (
                            <th key={g} className="px-1 text-right whitespace-nowrap">{g}%</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {(stock.sensitivity_grid.rows || []).filter((r) => [8, 10, 12, 14].includes(r.wacc_pct)).map((row) => (
                          <tr key={row.wacc_pct} className="border-t border-[#161f30]">
                            <td className="text-left text-slate-400 pr-1">{row.wacc_pct}%</td>
                            {row.cells.map((c) => (
                              <td
                                key={c.term_g_pct}
                                className={`px-1 py-0.5 ${
                                  c.is_base_cell
                                    ? 'bg-blue-600/30 text-white font-bold'
                                    : (c.upside_pct ?? -1) >= 0
                                    ? 'text-emerald-300'
                                    : 'text-rose-300'
                                }`}
                              >
                                {c.iv_per_share != null ? `${sym}${Math.round(c.iv_per_share)}` : '--'}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-slate-400">Graham / EPV / Owner Earn</span>
                <span className="text-slate-300">
                  {fmtPrice(stock.graham_number, sym)} / {fmtPrice(stock.epv_intrinsic_value, sym)} / {formatMarketCap(stock.owner_earnings_ttm, stock.currency, inrUnit)}
                </span>
              </div>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 pt-2 border-t border-[#1f293d]">
          <button
            type="button"
            onClick={() => onResync(stock.symbol)}
            disabled={resyncing}
            className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-300 text-[11px] font-mono font-semibold transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${resyncing ? 'animate-spin' : ''}`} />
            {stock.dcf_computed ? 'Re-sync & Recalculate' : 'Compute 3-Stmt DCF'}
          </button>
          <button
            type="button"
            onClick={() => onOpenStock(stock.symbol)}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#2a3854] text-slate-200 text-[11px] font-mono font-semibold transition-colors"
          >
            Source Table <ExternalLink className="w-3 h-3" />
          </button>
        </div>
      </div>
      </div>

      {/* How We Calculated Intrinsic Value · Assumptions & Data Sources */}
      {includeDcf && vm && (
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3.5 space-y-3 font-mono">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-bold text-amber-300 uppercase">
                How Intrinsic Value Was Calculated · Assumptions &amp; Sources
              </span>
              <span className="text-[9px] px-1.5 py-0.5 rounded bg-amber-950/60 text-amber-300 border border-amber-500/30">
                {vm.method_used}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setShowMethodDetails((v) => !v)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[10px] text-blue-300 font-semibold"
            >
              {showMethodDetails ? 'Hide 5-Step Walk & Sources' : 'Show 5-Step Walk, Assumptions & Sources'}
              {showMethodDetails ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            </button>
          </div>

          <p className="text-[11px] font-sans text-slate-200 leading-relaxed bg-[#0c101a] border border-[#1f293d] rounded p-2.5">
            {vm.summary_narrative}
          </p>

          {showMethodDetails && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-2 min-w-0">
                {(vm.steps || []).map((st) => (
                  <div key={st.step} className="bg-[#0c101a] border border-[#1f293d] rounded p-2.5 flex flex-col justify-between gap-1.5 min-w-0 break-words">
                    <div className="space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-[9px] font-bold px-1.5 py-0.2 rounded bg-blue-600/20 text-blue-300 border border-blue-500/30">
                          STEP {st.step}
                        </span>
                        <span className="text-[8px] text-slate-500">{st.tag}</span>
                      </div>
                      <div className="text-[10px] font-bold text-slate-100">{st.title}</div>
                      <div className="text-[9px] text-cyan-300/90">{st.formula}</div>
                      <div className="text-[10px] font-sans text-slate-400 leading-snug">{st.calculation}</div>
                    </div>
                    <div className="pt-1 border-t border-[#182032] space-y-0.5">
                      <div className="text-[10px] font-bold text-amber-300">{st.result}</div>
                      {st.sources && <div className="text-[9px] text-slate-500">Src: {st.sources}</div>}
                    </div>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 min-w-0">
                <div className="bg-[#0c101a] border border-[#1f293d] rounded overflow-hidden min-w-0">
                  <div className="px-2.5 py-1.5 bg-[#090d16] border-b border-[#1f293d] text-[10px] font-bold text-amber-300 uppercase">
                    Model Assumptions
                  </div>
                  <div className="divide-y divide-[#161f30] text-[10px]">
                    {(vm.assumptions || []).map((a, idx) => (
                      <div key={idx} className="px-2.5 py-1.5 flex items-start justify-between gap-2 min-w-0">
                        <div className="min-w-0 flex-1 break-words">
                          <div className="text-slate-200 font-semibold">{a.parameter}</div>
                          <div className="text-[9px] text-slate-400 break-words">{a.rule_or_source}</div>
                          {a.data_source && <div className="text-[9px] text-cyan-300/80 break-words">Src: {a.data_source}</div>}
                        </div>
                        <div className="text-right shrink-0 tabular-nums">
                          <div className="text-amber-300 font-semibold">{a.value}</div>
                          <span className="text-[8px] text-slate-500">{a.tag}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="bg-[#0c101a] border border-[#1f293d] rounded overflow-hidden min-w-0">
                  <div className="px-2.5 py-1.5 bg-[#090d16] border-b border-[#1f293d] text-[10px] font-bold text-emerald-400 uppercase">
                    Data Sources &amp; Provenance (SEC EDGAR / Yahoo Finance)
                  </div>
                  <div className="divide-y divide-[#161f30] text-[10px]">
                    {(vm.data_sources || []).map((ds, idx) => (
                      <div key={idx} className="px-2.5 py-1.5 flex items-start justify-between gap-2 min-w-0">
                        <div className="space-y-0.5 min-w-0 flex-1 break-words">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="text-slate-200 font-semibold">{ds.input}</span>
                            {ds.type_tag && (
                              <span className="px-1 py-0.2 rounded text-[8px] font-bold bg-slate-800 text-slate-300 border border-slate-700">
                                {ds.type_tag}
                              </span>
                            )}
                          </div>
                          <div className="text-[9px] text-slate-400">
                            {ds.source} · {ds.reporting_period || ds.as_of || '--'}
                          </div>
                          <div className="text-[9px] text-cyan-300/90">
                            {ds.xbrl_tag || ds.tag_or_series}
                            {ds.accession_number && ds.accession_number !== 'Not Applicable' && ds.accession_number !== 'Not Available'
                              ? ` · Accn ${ds.accession_number}`
                              : ''}
                            {ds.filing_date && ds.filing_date !== 'Not Applicable' && ds.filing_date !== 'Not Available'
                              ? ` · Filed ${ds.filing_date}`
                              : ''}
                          </div>
                          {ds.adjustments && ds.adjustments !== 'None' && (
                            <div className="text-[9px] text-amber-300/80">Adj: {ds.adjustments}</div>
                          )}
                        </div>
                        <div className="text-right shrink-0">
                          <div className="text-emerald-300 font-semibold">{ds.value}</div>
                          <div className="text-[9px] text-slate-500">
                            {ds.currency || stock.currency} · {ds.units || '--'}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// ─── Main Buffet Screener Page ─────────────────────────────────────────────

const US_INDEX_PILLS = ['ALL', 'S&P 500', 'Nasdaq', 'Dow Jones', 'Russell 2000', 'NYSE'];
const INDIA_INDEX_PILLS = ['ALL', 'NSE', 'BSE'];
const US_SEGMENTS = ['ALL', 'Mega Cap', 'Large Cap', 'Mid Cap', 'Small Cap', 'Micro Cap'];
const INDIA_SEGMENTS = ['ALL', 'Large Cap', 'Mid Cap', 'Small Cap', 'Micro Cap'];

export const BuffetScreenerPage: React.FC = () => {
  const navigate = useNavigate();

  const isDesktopInit = typeof window !== 'undefined' ? window.innerWidth >= 768 : true;

  // Only 2 tabs: US (Whole US Market) & India (NSE + BSE)
  const [activeTab, setActiveTab] = useState<'us' | 'india'>('us');
  const [showMethodologyNote, setShowMethodologyNote] = useState<boolean>(isDesktopInit);
  const [indexFilter, setIndexFilter] = useState<string>('ALL');
  const [segmentFilter, setSegmentFilter] = useState<string>('ALL');
  const [valuationFilter, setValuationFilter] = useState<string>('ALL');
  const [minLayer, setMinLayer] = useState<number>(0);
  const [searchInput, setSearchInput] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [sectorFilter, setSectorFilter] = useState<string>('');
  const [passesOnly, setPassesOnly] = useState<boolean>(false);
  const [evaluatedOnly, setEvaluatedOnly] = useState<boolean>(true);
  const [minMoat, setMinMoat] = useState<number>(0);
  const [sortBy, setSortBy] = useState<string>('smart');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [page, setPage] = useState<number>(1);
  const [inrUnit, setInrUnit] = useState<'Cr' | 'M'>('Cr');
  const [includeDcf, setIncludeDcf] = useState<boolean>(true);

  const [data, setData] = useState<ScreenerResponse | null>(null);
  const [universeStats, setUniverseStats] = useState<any>(null);
  const [buffettIndicator, setBuffettIndicator] = useState<any>(null);
  const [showMacroOverride, setShowMacroOverride] = useState<boolean>(false);
  const [overrideMcap, setOverrideMcap] = useState<string>('');
  const [overrideGdp, setOverrideGdp] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [expandedTicker, setExpandedTicker] = useState<string | null>(null);
  const [resyncingTicker, setResyncingTicker] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Batch background worker state
  const [batchJob, setBatchJob] = useState<any>(null);
  const pollRef = useRef<number | null>(null);

  // Debounce search input
  useEffect(() => {
    const t = setTimeout(() => {
      setSearchQuery(searchInput.trim());
      setPage(1);
    }, 250);
    return () => clearTimeout(t);
  }, [searchInput]);

  // Reset filters on tab switch
  const handleSwitchTab = (tab: 'us' | 'india') => {
    setActiveTab(tab);
    setIndexFilter('ALL');
    setSegmentFilter('ALL');
    setSectorFilter('');
    setPage(1);
    setExpandedTicker(null);
    setShowMacroOverride(false);
    setOverrideMcap('');
    setOverrideGdp('');
  };

  const handleApplyMacroOverride = async (e: React.FormEvent) => {
    e.preventDefault();
    const gdpNum = overrideGdp.trim() ? Number(overrideGdp) : undefined;
    const mcapNum = activeTab === 'india' && overrideMcap.trim() ? Number(overrideMcap) : undefined;
    const bi = await api
      .getBuffettIndicator(activeTab, {
        gdp_trillion: gdpNum && gdpNum > 0 ? gdpNum : undefined,
        mcap_trillion: mcapNum && mcapNum > 0 ? mcapNum : undefined,
      })
      .catch(() => null);
    if (bi) setBuffettIndicator(bi);
  };

  const handleResetMacroOverride = async () => {
    setOverrideMcap('');
    setOverrideGdp('');
    setShowMacroOverride(false);
    const bi = await api.getBuffettIndicator(activeTab).catch(() => null);
    if (bi) setBuffettIndicator(bi);
  };

  const fetchUniverseAndMacro = useCallback(async () => {
    try {
      const [univ, bi] = await Promise.all([
        api.getBuffetUniverse().catch(() => null),
        api.getBuffettIndicator(activeTab).catch(() => null),
      ]);
      if (univ) setUniverseStats(univ);
      if (bi) setBuffettIndicator(bi);
    } catch {
      // ignore
    }
  }, [activeTab]);

  const fetchScreener = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const params: Record<string, any> = {
        index: indexFilter,
        segment: segmentFilter !== 'ALL' ? segmentFilter : undefined,
        valuation: valuationFilter !== 'ALL' ? valuationFilter : undefined,
        min_layer: minLayer,
        search: searchQuery || undefined,
        sector: sectorFilter || undefined,
        passes_only: passesOnly,
        evaluated_only: evaluatedOnly,
        min_moat: minMoat,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 50,
      };
      const res = activeTab === 'us'
        ? await api.getBuffetScreenerUS(params)
        : await api.getBuffetScreenerIndia(params);
      setData(res);
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to load Buffet Screener universe');
    } finally {
      setLoading(false);
    }
  }, [activeTab, indexFilter, segmentFilter, valuationFilter, minLayer, searchQuery, sectorFilter, passesOnly, evaluatedOnly, minMoat, sortBy, sortDir, page]);

  useEffect(() => {
    fetchUniverseAndMacro();
  }, [fetchUniverseAndMacro]);

  useEffect(() => {
    fetchScreener();
  }, [fetchScreener]);

  useEffect(() => {
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    };
  }, []);

  const handleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((prev) => (prev === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortBy(col);
      setSortDir('desc');
    }
    setPage(1);
  };

  const handleResyncTicker = async (symbol: string) => {
    setResyncingTicker(symbol);
    try {
      await api.resyncBuffetTicker(symbol);
      await fetchScreener();
      await fetchUniverseAndMacro();
    } catch (err: any) {
      setErrorMsg(`Failed to compute 3-Statement DCF for ${symbol}: ${err?.message || 'Error'}`);
    } finally {
      setResyncingTicker(null);
    }
  };

  const handleStartBatchSync = async () => {
    try {
      const market = activeTab === 'us' ? 'US' : 'IN';
      const job = await api.startBuffetBatchSync({ market, index: indexFilter, limit: 35, force_refresh: false });
      setBatchJob({ ...job, progress: 0, processed: 0, total: job.limit || 35, current_symbol: 'Starting...' });
      if (pollRef.current) window.clearInterval(pollRef.current);
      pollRef.current = window.setInterval(async () => {
        try {
          const status = await api.getBuffetBatchStatus(job.job_id);
          setBatchJob(status);
          if (status.status === 'completed' || status.status === 'failed') {
            if (pollRef.current) window.clearInterval(pollRef.current);
            pollRef.current = null;
            fetchScreener();
            fetchUniverseAndMacro();
          }
        } catch {
          // ignore transient poll error
        }
      }, 2000);
    } catch (err: any) {
      setErrorMsg(err?.message || 'Could not launch batch worker');
    }
  };

  const handleExportCsv = () => {
    if (!data?.stocks?.length) return;
    const headers = [
      'Symbol', 'Company', 'Market', 'Exchange', 'Indices', 'Currency', 'Price', 'MarketCap',
      'MarketCapSegment', 'WACC%', 'BlendedIV', 'PerpetuityIV', 'ExitMultIV', 'MoS%',
      'PriceVsIV%', 'ValuationVerdict', 'ROE5Y%', 'ROIC5Y%', 'DE', 'MoatScore',
      'Layer1', 'Layer2', 'Layer3', 'PipelineStage', 'EntrySignal',
      'BuffetPass', 'ReconciliationStatus', 'FilingSource',
    ];
    const rows = data.stocks.map((s) => [
      s.symbol,
      `"${(s.company_name || s.company || '').replace(/"/g, '""')}"`,
      s.market,
      s.exchange || '',
      `"${(s.index_tags || []).join('|')}"`,
      s.currency,
      s.price ?? '',
      s.market_cap ?? '',
      `"${s.market_cap_segment || ''}"`,
      s.wacc_pct ?? '',
      s.intrinsic_value ?? '',
      s.intrinsic_value_perpetuity ?? '',
      s.intrinsic_value_exit_multiple ?? '',
      s.margin_of_safety_pct ?? '',
      s.price_vs_iv_pct ?? '',
      `"${s.valuation_verdict || ''}"`,
      s.roe ?? '',
      s.roce_5y_avg ?? '',
      s.de_ratio ?? '',
      s.moat_score ?? '',
      s.layer1_status || '',
      s.layer2_status || '',
      s.layer3_status || '',
      s.pipeline_stage ?? 0,
      `"${s.entry_signal || ''}"`,
      s.buffet_pass ? 'PASS' : 'WATCH',
      s.verification_status || '',
      `"${s.filing_source || ''}"`,
    ]);
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `finding_alpha_buffet_${activeTab}_${indexFilter.replace(/\s+/g, '_')}_p${page}.csv`;
    a.click();
  };

  const stocks = data?.stocks || [];
  const activeCurrency: 'USD' | 'INR' = activeTab === 'india' ? 'INR' : 'USD';
  const curSym = activeTab === 'india' ? '₹' : '$';
  const usTotal = universeStats?.us?.total ?? 10279;
  const inTotal = universeStats?.india?.total ?? 2648;
  const indexPills = activeTab === 'us' ? US_INDEX_PILLS : INDIA_INDEX_PILLS;
  const segmentOptions = activeTab === 'us' ? US_SEGMENTS : INDIA_SEGMENTS;
  const stageCounts = data?.stage_counts || { layer1: 0, layer2: 0, layer3: 0 };

  return (
    <div className="p-3.5 sm:p-6 space-y-5 max-w-[1600px] mx-auto overflow-x-clip">
      {/* Header & Market Tabs */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-[#1f293d] pb-4">
        <div className="min-w-0">
          <h1 className="text-lg sm:text-2xl font-bold text-slate-100 flex items-center gap-2 font-mono">
            <Shield className="w-5 h-5 sm:w-6 sm:h-6 text-amber-400 shrink-0" />
            <span>BUFFETT-STYLE QUALITY SCREEN &amp; 3-STATEMENT DCF ENGINE</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1.5 font-mono">
            Complete US SEC ({usTotal.toLocaleString()} stocks) &amp; India NSE/BSE ({inTotal.toLocaleString()} stocks) · Independent Quality, Health, Heuristic Moat &amp; Valuation Assessments
          </p>
          <div className="mt-1.5">
            <button
              type="button"
              onClick={() => setShowMethodologyNote((v) => !v)}
              className="md:hidden inline-flex items-center gap-1 text-[10px] font-mono text-blue-300 hover:underline"
            >
              {showMethodologyNote ? 'Hide Methodology & Criteria' : 'View Methodology & Criteria'}
              {showMethodologyNote ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            </button>
            {showMethodologyNote && (
              <p className="text-[10px] text-slate-500 mt-1 font-mono leading-relaxed">
                Methodology note: &ldquo;Buffett Indicator&rdquo; below is Total Market Cap ÷ GDP (macro gauge). Company rows use a Buffett-style quality screen (5Y ROE/ROIC &gt;15%, D/E ≤0.5, Int. Cov &gt;4x, 5Y Growth &gt;10%, MoS ≥30% reference); separate dimensions are never combined into buy/sell advice.
              </p>
            )}
          </div>
        </div>

        {/* Strictly ONLY US Tab and India Tab */}
        <div className="grid grid-cols-2 sm:inline-flex items-center gap-2 bg-[#111622] p-1 rounded-lg border border-[#1f293d] w-full lg:w-auto">
          <button
            type="button"
            onClick={() => handleSwitchTab('us')}
            className={`px-3 py-2 rounded-md text-xs font-mono font-bold transition-colors flex items-center justify-center gap-1.5 ${
              activeTab === 'us'
                ? 'bg-blue-600 text-white shadow'
                : 'text-slate-400 hover:text-slate-200 hover:bg-[#161f30]'
            }`}
          >
            <Globe className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">US ({usTotal.toLocaleString()})</span>
          </button>
          <button
            type="button"
            onClick={() => handleSwitchTab('india')}
            className={`px-3 py-2 rounded-md text-xs font-mono font-bold transition-colors flex items-center justify-center gap-1.5 ${
              activeTab === 'india'
                ? 'bg-orange-600 text-white shadow'
                : 'text-slate-400 hover:text-slate-200 hover:bg-[#161f30]'
            }`}
          >
            <span>🇮🇳</span>
            <span className="truncate">India ({inTotal.toLocaleString()})</span>
          </button>
        </div>
      </div>

      {/* Macro Buffett Indicator & Coverage Summary Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 sm:gap-4 font-mono min-w-0">
        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-1.5 min-w-0 overflow-hidden">
          <div className="text-[10px] text-slate-400 uppercase font-sans font-semibold truncate">Universe Match ({indexFilter})</div>
          <div className="text-xl font-bold text-slate-100 mt-1 tabular-nums">
            {(data?.total_universe_matching ?? 0).toLocaleString()}
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5 truncate" title={activeTab === 'us'
              ? `SP500: ${universeStats?.us?.sp500 ?? '--'} · R2K: ${universeStats?.us?.russell2000 ?? '--'} · Nasdaq: ${universeStats?.us?.nasdaq ?? '--'}`
              : `NSE: ${universeStats?.india?.nse ?? '--'} (Deduplicated .NS primary)`}>
            {activeTab === 'us'
              ? `SP500: ${universeStats?.us?.sp500 ?? '--'} · R2K: ${universeStats?.us?.russell2000 ?? '--'} · Nasdaq: ${universeStats?.us?.nasdaq ?? '--'}`
              : `NSE: ${universeStats?.india?.nse ?? '--'} (Deduplicated .NS primary)`}
          </div>
        </div>

        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-1.5 min-w-0 overflow-hidden">
          <div className="text-[10px] text-slate-400 uppercase font-sans font-semibold truncate">3-Stmt DCF Computed</div>
          <div className="text-xl font-bold text-blue-400 mt-1 tabular-nums">
            {(data?.total_evaluated_in_market ?? 0).toLocaleString()}
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5 truncate" title={data?.data_freshness || ''}>
            {data?.data_freshness || (activeTab === 'us' ? 'SEC EDGAR XBRL' : 'Ind-AS yfinance')}
          </div>
        </div>

        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-1.5 min-w-0 overflow-hidden">
          <div className="text-[10px] text-slate-400 uppercase font-sans font-semibold truncate">Buffet Layer 1 / 2 / 3 Funnel</div>
          <div className="text-lg font-bold text-emerald-400 mt-1 flex items-center gap-2 flex-wrap tabular-nums">
            <span>L1: {stageCounts.layer1}</span>
            <span className="text-slate-600">·</span>
            <span className="text-sky-400">L2: {stageCounts.layer2}</span>
            <span className="text-slate-600">·</span>
            <span className="text-amber-300">L3: {stageCounts.layer3}</span>
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5 truncate">
            Strict L1 hard filters → L2 scorecard → L3 entry
          </div>
        </div>

        <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-4 space-y-1.5 min-w-0 overflow-hidden">
          <div className="flex items-start justify-between gap-2 min-w-0">
            <div className="text-[10px] text-slate-400 uppercase font-sans font-semibold flex items-center gap-1.5 flex-wrap min-w-0">
              <span className="truncate">{activeTab === 'india' ? 'India Buffett Indicator (NSE/BSE ÷ GDP)' : 'Macro Buffett Indicator (US)'}</span>
              {buffettIndicator?.type_tag && (
                <span className="px-1 py-0.2 rounded text-[8px] font-mono bg-slate-800 text-slate-300 border border-slate-700">
                  {buffettIndicator.type_tag}
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => setShowMacroOverride((v) => !v)}
              className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-[#161f30] hover:bg-[#1e2a42] text-slate-300 border border-[#243049]"
            >
              {showMacroOverride ? 'Close' : 'Override'}
            </button>
          </div>
          <div className={`text-xl font-bold mt-1 ${
            activeTab === 'india'
              ? (buffettIndicator?.ratio_pct ?? 0) > 130
                ? 'text-rose-400'
                : (buffettIndicator?.ratio_pct ?? 0) >= 105
                ? 'text-amber-300'
                : 'text-emerald-400'
              : (buffettIndicator?.ratio_pct ?? 0) > 160
              ? 'text-rose-400'
              : 'text-amber-300'
          }`}>
            {buffettIndicator?.ratio_pct != null ? `${Number(buffettIndicator.ratio_pct).toFixed(1)}%` : 'Not Available'}
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5 truncate" title={buffettIndicator?.note || buffettIndicator?.gdp_source || ''}>
            {activeTab === 'india'
              ? buffettIndicator?.market_cap_trillion_usd
                ? `${buffettIndicator.signal} · ₹${buffettIndicator.market_cap_lakh_cr} L Cr ($${buffettIndicator.market_cap_trillion_usd}T) ÷ $${buffettIndicator.gdp_trillion_usd}T GDP (${buffettIndicator.gdp_date || '--'})`
                : (buffettIndicator?.signal || 'Official NSE / World Bank macro unavailable')
              : buffettIndicator?.wilshire_5000_trillions
              ? `${buffettIndicator.regime || 'CALCULATED'} · ^W5000 $${buffettIndicator.wilshire_5000_trillions}T ÷ $${buffettIndicator.us_gdp_trillions}T GDP (${buffettIndicator.gdp_date || '--'}) · ${buffettIndicator.gdp_source || ''}`
              : (buffettIndicator?.regime || 'Not Available')}
          </div>
          {showMacroOverride && (
            <form onSubmit={handleApplyMacroOverride} className="mt-2 pt-2 border-t border-[#1a2233] space-y-1.5 font-mono">
              <div className="flex items-center gap-1.5 flex-wrap">
                {activeTab === 'india' && (
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    placeholder="MCap $T"
                    value={overrideMcap}
                    onChange={(e) => setOverrideMcap(e.target.value)}
                    className="w-24 px-2 py-1 rounded bg-[#0c101a] border border-[#243049] text-[10px] text-slate-200"
                  />
                )}
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="GDP $T"
                  value={overrideGdp}
                  onChange={(e) => setOverrideGdp(e.target.value)}
                  className="w-24 px-2 py-1 rounded bg-[#0c101a] border border-[#243049] text-[10px] text-slate-200"
                />
                <button
                  type="submit"
                  className="px-2 py-1 rounded bg-blue-600/25 hover:bg-blue-600/40 border border-blue-500/40 text-[10px] text-blue-300 font-semibold"
                >
                  Apply
                </button>
                <button
                  type="button"
                  onClick={handleResetMacroOverride}
                  className="px-2 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[10px] text-slate-400"
                >
                  Reset Official
                </button>
              </div>
              <div className="text-[9px] text-slate-500">
                Custom inputs are labeled ASSUMPTION. Leave blank &amp; click Reset Official for NSE/World Bank/FRED/Yahoo data.
              </div>
            </form>
          )}
        </div>
      </div>

      {/* Explicit India Buffett Indicator Formula Callout (India Tab Only) */}
      {activeTab === 'india' && (
        <div className="bg-gradient-to-r from-[#131928] to-[#111622] border border-orange-500/30 rounded-lg px-4 py-3 flex flex-col lg:flex-row lg:items-center justify-between gap-2 font-mono">
          <div className="space-y-1">
            <div className="text-[10px] uppercase font-bold text-orange-300 tracking-wider">
              India Buffett Indicator Formula &amp; Macro Valuation Basis
            </div>
            <div className="text-xs sm:text-sm text-slate-100 font-semibold">
              India Buffett Indicator = ( Total Market Capitalization of Indian Listed Companies (BSE/NSE) ÷ India&apos;s Nominal GDP ) × 100
            </div>
          </div>
          <div className="text-[11px] text-slate-300 lg:text-right shrink-0 space-y-0.5">
            <div>
              Numerator: <strong className="text-amber-300">${buffettIndicator?.market_cap_trillion_usd ?? '--'}T</strong> (₹{buffettIndicator?.market_cap_lakh_cr ?? '--'} Lakh Cr, {buffettIndicator?.market_cap_date ?? '--'})
              {' · '}Denominator: <strong className="text-sky-300">${buffettIndicator?.gdp_trillion_usd ?? '--'}T</strong> ({buffettIndicator?.gdp_date ?? '--'})
            </div>
            <div className="text-[10px] text-slate-500">
              Sources: {buffettIndicator?.source_mcap || 'Not Available'} &amp; {buffettIndicator?.source_gdp || 'Not Available'}
            </div>
          </div>
        </div>
      )}

      {/* Index Pills + Search & Filter Toolbar */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg p-3.5 space-y-3 font-mono text-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Index / Exchange Pills */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[10px] text-slate-500 uppercase mr-1">Index/Exchange:</span>
            {indexPills.map((idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => {
                  setIndexFilter(idx);
                  setPage(1);
                }}
                className={`px-2.5 py-1 rounded text-[11px] font-semibold border transition-colors ${
                  indexFilter === idx
                    ? 'bg-blue-600/20 text-blue-300 border-blue-500/50'
                    : 'bg-[#161f30] text-slate-400 border-[#243049] hover:text-slate-200'
                }`}
              >
                {idx === 'ALL' ? (activeTab === 'us' ? 'All US Stocks' : 'All NSE + BSE') : idx}
              </button>
            ))}
          </div>

          {/* Actions: Batch Worker + Currency Toggle (India) + CSV */}
          <div className="flex flex-wrap items-center gap-2">
            {activeTab === 'india' && (
              <div className="flex items-center bg-[#161f30] rounded border border-[#243049] p-0.5 text-[10px]">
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
            )}

            <button
              type="button"
              onClick={handleStartBatchSync}
              disabled={batchJob && (batchJob.status === 'queued' || batchJob.status === 'running')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-[11px] font-bold transition-colors disabled:opacity-50"
            >
              <Zap className="w-3.5 h-3.5" />
              Batch Sync 35 ({indexFilter})
            </button>

            <button
              type="button"
              onClick={handleExportCsv}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-slate-300 text-[11px]"
            >
              <Download className="w-3.5 h-3.5" /> CSV
            </button>
          </div>
        </div>

        {/* Search + Filter Controls Row */}
        <div className="flex flex-wrap items-center gap-3 pt-2 border-t border-[#1a2234]">
          <div className="relative w-full sm:flex-1 sm:min-w-[180px] sm:max-w-xs">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Ticker or company..."
              className="w-full bg-[#0d1220] border border-[#243049] rounded pl-8 pr-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>

          <input
            type="text"
            value={sectorFilter}
            onChange={(e) => {
              setSectorFilter(e.target.value);
              setPage(1);
            }}
            placeholder="Sector..."
            className="w-28 bg-[#0d1220] border border-[#243049] rounded px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
          />

          <div className="flex items-center gap-1 text-[11px] text-slate-400">
            <span>Segment:</span>
            <select
              value={segmentFilter}
              onChange={(e) => {
                setSegmentFilter(e.target.value);
                setPage(1);
              }}
              className="bg-[#0d1220] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
            >
              {segmentOptions.map((seg) => (
                <option key={seg} value={seg}>{seg === 'ALL' ? 'All Caps' : seg}</option>
              ))}
            </select>
          </div>

          {includeDcf && (
            <div className="flex items-center gap-1 text-[11px] text-slate-400">
              <span>Valuation:</span>
              <select
                value={valuationFilter}
                onChange={(e) => {
                  const v = e.target.value;
                  setValuationFilter(v);
                  if (v !== 'ALL') setEvaluatedOnly(true);
                  setPage(1);
                }}
                className="bg-[#0d1220] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
              >
                <option value="ALL">All</option>
                <option value="UNDERVALUED">Undervalued</option>
                <option value="FAIRLY VALUED">Fairly Valued</option>
                <option value="OVERVALUED">Overvalued</option>
              </select>
            </div>
          )}

          <label
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-[11px] font-semibold cursor-pointer select-none transition-colors ${
              includeDcf
                ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                : 'bg-[#161f30] border-[#243049] text-slate-400'
            }`}
            title="Toggle to include or exclude 3-Statement DCF Intrinsic Value & MoS% columns"
          >
            <input
              type="checkbox"
              checked={includeDcf}
              onChange={(e) => {
                const checked = e.target.checked;
                setIncludeDcf(checked);
                if (!checked) setValuationFilter('ALL');
              }}
              className="rounded border-slate-600 bg-[#0d1220] text-amber-500"
            />
            Include 3-Statement DCF Model
          </label>

          <div className="flex items-center gap-1 text-[11px] text-slate-400">
            <span>Layer Gate:</span>
            <select
              value={minLayer}
              onChange={(e) => {
                const lv = Number(e.target.value);
                setMinLayer(lv);
                if (lv > 0) setEvaluatedOnly(true);
                setPage(1);
              }}
              className="bg-[#0d1220] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
            >
              <option value={0}>Any Stage</option>
              <option value={1}>Pass Layer 1</option>
              <option value={2}>Pass Layer 1 + 2</option>
              <option value={3}>Pass Layer 1 + 2 + 3</option>
            </select>
          </div>

          <div className="flex items-center gap-1 text-[11px] text-slate-400">
            <span>Moat:</span>
            <select
              value={minMoat}
              onChange={(e) => {
                setMinMoat(Number(e.target.value));
                if (Number(e.target.value) > 0) setEvaluatedOnly(true);
                setPage(1);
              }}
              className="bg-[#0d1220] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
            >
              <option value={0}>Any</option>
              <option value={5}>5+/10</option>
              <option value={7}>7+/10</option>
              <option value={8}>8+/10</option>
            </select>
          </div>

          <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-300 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={evaluatedOnly}
              onChange={(e) => {
                setEvaluatedOnly(e.target.checked);
                setPage(1);
              }}
              className="rounded border-slate-600 bg-[#0d1220] text-blue-500"
            />
            DCF Computed Only
          </label>

          <label className="inline-flex items-center gap-1.5 text-[11px] text-emerald-300 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={passesOnly}
              onChange={(e) => {
                setPassesOnly(e.target.checked);
                if (e.target.checked) setEvaluatedOnly(true);
                setPage(1);
              }}
              className="rounded border-slate-600 bg-[#0d1220] text-emerald-500"
            />
            L1 Pass Only
          </label>
        </div>

        {/* Batch Worker Progress Bar */}
        {batchJob && (
          <div className="bg-[#0d1220] border border-[#243049] rounded p-2.5 space-y-1.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-slate-300 font-semibold">
                Batch 3-Statement DCF Worker ({batchJob.market} · {batchJob.index || indexFilter}):{' '}
                <span className="text-blue-400">{batchJob.current_symbol}</span>
              </span>
              <span className="text-slate-400">
                {batchJob.processed ?? 0} / {batchJob.total ?? 0} ({batchJob.progress ?? 0}%) · {batchJob.status}
              </span>
            </div>
            <div className="w-full h-1.5 bg-[#1a2233] rounded-full overflow-hidden">
              <div
                className={`h-full transition-all duration-300 ${batchJob.status === 'failed' ? 'bg-rose-500' : 'bg-emerald-500'}`}
                style={{ width: `${Math.min(100, batchJob.progress || 0)}%` }}
              />
            </div>
          </div>
        )}
      </div>

      {errorMsg && (
        <div className="bg-rose-950/30 border border-rose-500/40 rounded-lg px-4 py-2.5 text-xs font-mono text-rose-300 flex items-center justify-between">
          <span>{errorMsg}</span>
          <button onClick={() => setErrorMsg(null)} className="text-rose-400 hover:text-white">Dismiss</button>
        </div>
      )}

      {/* Main Screener Data (Mobile Stacked Cards + Desktop Table) */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-lg overflow-hidden shadow">
        {/* Mobile Stacked Cards */}
        <div className="md:hidden divide-y divide-[#1f293d] font-mono text-xs">
          {loading ? (
            <div className="text-center py-12 px-4 text-slate-400">
              <RefreshCw className="w-6 h-6 animate-spin text-blue-400 mx-auto mb-2" />
              Loading {activeTab === 'us' ? 'US Whole Market' : 'India NSE/BSE'} universe...
            </div>
          ) : stocks.length === 0 ? (
            <div className="text-center py-10 px-4 text-slate-400 space-y-2">
              <div>No matching equities under current filters.</div>
              {(evaluatedOnly || passesOnly || minLayer > 0 || valuationFilter !== 'ALL' || segmentFilter !== 'ALL') && (
                <button
                  type="button"
                  onClick={() => {
                    setEvaluatedOnly(false);
                    setPassesOnly(false);
                    setMinLayer(0);
                    setValuationFilter('ALL');
                    setSegmentFilter('ALL');
                  }}
                  className="px-3 py-1.5 rounded bg-blue-600/20 text-blue-300 border border-blue-500/40 text-xs"
                >
                  Reset Filters
                </button>
              )}
            </div>
          ) : (
            stocks.map((s) => {
              const isExpanded = expandedTicker === s.symbol;
              const mos = s.margin_of_safety_pct;
              const computed = Boolean(s.dcf_computed);
              return (
                <div key={s.symbol} className={`${s.buffet_pass ? 'bg-emerald-950/15' : ''}`}>
                  <div className="p-3.5 space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <button
                            type="button"
                            onClick={() => navigate(`/stock/${encodeURIComponent(s.symbol)}`)}
                            className="font-bold text-sm text-blue-400 hover:underline inline-flex items-center gap-1"
                          >
                            {s.symbol}
                            <ExternalLink className="w-3 h-3 opacity-70" />
                          </button>
                          <SegmentBadge segment={s.market_cap_segment} basis={s.market_cap_segment_basis} />
                        </div>
                        <div className="text-[11px] text-slate-200 truncate mt-0.5">{s.company_name || s.company || '--'}</div>
                        <div className="flex flex-wrap gap-1 mt-1">
                          <span className="text-[9px] text-slate-500">{s.exchange || s.market}</span>
                          {s.sector && <span className="text-[9px] text-slate-500">· {s.sector}</span>}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="text-sm font-bold text-slate-100">{fmtPrice(s.price, curSym)}</div>
                        <div className="text-[10px] text-slate-400">{formatMarketCap(s.market_cap, activeCurrency, inrUnit)}</div>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-x-4 gap-y-2.5 text-[11px] pt-2 border-t border-[#1a2233]">
                      {includeDcf && (
                        <>
                          <div>
                            <div className="text-[9px] text-slate-500 uppercase">3-Stmt Base IV</div>
                            <div className="text-amber-300 font-semibold">{fmtPrice(s.intrinsic_value, curSym)}</div>
                            <div className="mt-0.5">
                              <ValuationBadge verdict={s.valuation_verdict} code={s.valuation_code} label={s.valuation_label} />
                            </div>
                          </div>
                          <div>
                            <div className="text-[9px] text-slate-500 uppercase">MoS % · WACC</div>
                            <div className={`font-bold ${mos == null ? 'text-slate-500' : mos >= 30 ? 'text-emerald-400' : mos >= 0 ? 'text-amber-300' : 'text-rose-400'}`}>
                              {fmtPct(mos)}
                            </div>
                            <div className="text-[10px] text-sky-300">WACC {fmtPct(s.wacc_pct)}</div>
                          </div>
                        </>
                      )}
                      <div>
                        <div className="text-[9px] text-slate-500 uppercase">ROE / 5Y ROIC · D/E</div>
                        <div className="text-slate-200">{computed ? `${fmtPct(s.roe)} / ${fmtPct(s.roce_5y_avg)}` : 'N/A'}</div>
                        <div className={`text-[10px] ${s.de_ratio == null ? 'text-slate-500' : s.de_ratio <= 0.3 ? 'text-emerald-400' : 'text-slate-400'}`}>
                          D/E: {fmtNum(s.de_ratio, 2)}
                        </div>
                      </div>
                      <div>
                        <div className="text-[9px] text-slate-500 uppercase mb-0.5">Moat &amp; Research Qual.</div>
                        <div className="flex items-center gap-2 flex-wrap">
                          <MoatBar score={s.moat_score ?? null} />
                          {s.research_quality_score && (
                            <span className="text-[9px] px-1.5 py-0.2 rounded bg-sky-950/60 text-sky-300 border border-sky-500/30">
                              RQ {s.research_quality_score.total_score}/100
                            </span>
                          )}
                        </div>
                      </div>
                      <div>
                        <div className="text-[9px] text-slate-500 uppercase mb-0.5">Reconciliation</div>
                        <VerificationPill status={s.verification_status} />
                      </div>
                      <div>
                        <div className="text-[9px] text-slate-500 uppercase mb-0.5">Quality Funnel</div>
                        <LayerSignalPills stock={s} />
                      </div>
                    </div>

                    <div className="flex items-center gap-2 pt-2 border-t border-[#1a2233]">
                      <button
                        type="button"
                        onClick={() => navigate(`/stock/${encodeURIComponent(s.symbol)}`)}
                        className="flex-1 py-1.5 px-2.5 rounded bg-[#161f30] hover:bg-emerald-600/20 border border-[#243049] text-emerald-300 text-[10px] font-semibold text-center"
                      >
                        Full View
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResyncTicker(s.symbol)}
                        disabled={resyncingTicker === s.symbol}
                        className="flex-1 py-1.5 px-2.5 rounded bg-[#161f30] hover:bg-blue-600/20 border border-[#243049] text-blue-300 text-[10px] font-semibold disabled:opacity-50 text-center"
                      >
                        {resyncingTicker === s.symbol ? '...' : computed ? 'Re-sync' : 'DCF'}
                      </button>
                      <button
                        type="button"
                        onClick={() => setExpandedTicker(isExpanded ? null : s.symbol)}
                        className="inline-flex items-center justify-center gap-1 py-1.5 px-3 rounded bg-[#161f30] border border-[#243049] text-slate-200 text-[10px] font-semibold"
                      >
                        {isExpanded ? 'Hide' : 'Details'}
                        {isExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </div>
                  {isExpanded && (
                    <ExpandedDetail
                      stock={s}
                      inrUnit={inrUnit}
                      includeDcf={includeDcf}
                      resyncing={resyncingTicker === s.symbol}
                      onResync={handleResyncTicker}
                      onOpenStock={(sym) => navigate(`/stock/${encodeURIComponent(sym)}`)}
                    />
                  )}
                </div>
              );
            })
          )}
        </div>

        <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-left text-xs font-mono tabular-nums">
            <thead className="bg-[#0c101a] border-b border-[#1f293d] text-slate-400 font-sans uppercase text-[10px] tracking-wider">
              <tr>
                <th className="py-2.5 px-3 text-left whitespace-nowrap cursor-pointer hover:text-slate-200" onClick={() => handleSort('symbol')}>
                  Ticker <ArrowUpDown className="inline w-2.5 h-2.5" />
                </th>
                <th className="py-2.5 px-3 text-left whitespace-nowrap">Company / Indices</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap cursor-pointer hover:text-slate-200" onClick={() => handleSort('price')}>
                  Price ({curSym})
                </th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap cursor-pointer hover:text-slate-200" onClick={() => handleSort('market_cap')}>
                  MCap / Segment
                </th>
                {includeDcf && (
                  <>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap cursor-pointer hover:text-slate-200" onClick={() => handleSort('wacc_pct')}>
                      WACC%
                    </th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap cursor-pointer hover:text-slate-200" onClick={() => handleSort('intrinsic_value')}>
                      3-Stmt IV / Verdict
                    </th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap cursor-pointer hover:text-slate-200" onClick={() => handleSort('margin_of_safety_pct')}>
                      MoS%
                    </th>
                  </>
                )}
                <th className="py-2.5 px-3 text-right whitespace-nowrap">ROE / ROIC</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">D/E</th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap cursor-pointer hover:text-slate-200" onClick={() => handleSort('moat_score')}>
                  Moat
                </th>
                <th className="py-2.5 px-3 text-center whitespace-nowrap">Reconciliation</th>
                <th className="py-2.5 px-3 text-center whitespace-nowrap">Layers (L1 · L2 · L3)</th>
                <th className="py-2.5 px-3 text-center whitespace-nowrap">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1a2233]">
              {loading ? (
                <tr>
                  <td colSpan={includeDcf ? 13 : 10} className="text-center py-14 text-slate-400 font-mono">
                    <RefreshCw className="w-6 h-6 animate-spin text-blue-400 mx-auto mb-2" />
                    Loading {activeTab === 'us' ? 'US Whole Market (SEC/Nasdaq/Russell 2000)' : 'India NSE/BSE'} universe...
                  </td>
                </tr>
              ) : stocks.length === 0 ? (
                <tr>
                  <td colSpan={includeDcf ? 13 : 10} className="text-center py-12 text-slate-400 font-mono space-y-2">
                    <div>No matching equities under current filters.</div>
                    {(evaluatedOnly || passesOnly || minLayer > 0 || valuationFilter !== 'ALL' || segmentFilter !== 'ALL') && (
                      <button
                        type="button"
                        onClick={() => {
                          setEvaluatedOnly(false);
                          setPassesOnly(false);
                          setMinLayer(0);
                          setValuationFilter('ALL');
                          setSegmentFilter('ALL');
                        }}
                        className="px-3 py-1 rounded bg-blue-600/20 text-blue-300 border border-blue-500/40 text-xs"
                      >
                        Reset Filters &amp; Show All Universe Tickers
                      </button>
                    )}
                  </td>
                </tr>
              ) : (
                stocks.map((s) => {
                  const isExpanded = expandedTicker === s.symbol;
                  const mos = s.margin_of_safety_pct;
                  const computed = Boolean(s.dcf_computed);
                  return (
                    <React.Fragment key={s.symbol}>
                      <tr
                        onClick={() => setExpandedTicker(isExpanded ? null : s.symbol)}
                        className={`hover:bg-[#161f30] transition-colors cursor-pointer ${s.buffet_pass ? 'bg-emerald-950/15' : ''}`}
                      >
                        <td className="py-2.5 px-3 whitespace-nowrap">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              navigate(`/stock/${encodeURIComponent(s.symbol)}`);
                            }}
                            className="font-bold text-blue-400 hover:underline flex items-center gap-1"
                          >
                            {s.symbol}
                            <ExternalLink className="w-3 h-3 opacity-60" />
                          </button>
                          <div className="text-[9px] text-slate-500">{s.exchange || s.market}</div>
                        </td>
                        <td className="py-2.5 px-3 max-w-[180px] font-sans">
                          <div className="text-slate-200 truncate" title={s.company_name || s.company || '--'}>{s.company_name || s.company || '--'}</div>
                          <div className="flex flex-wrap gap-1 mt-0.5">
                            {s.sector && <span className="text-[9px] text-slate-500 truncate max-w-[100px]" title={s.sector}>{s.sector}</span>}
                            {(s.index_tags || []).slice(0, 2).map((t) => (
                              <span key={t} className="text-[9px] font-mono px-1 rounded bg-[#1a2233] text-slate-400">
                                {t}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-100 font-semibold whitespace-nowrap">
                          {fmtPrice(s.price, curSym)}
                        </td>
                        <td className="py-2.5 px-3 text-right whitespace-nowrap">
                          <div className="text-slate-200">{formatMarketCap(s.market_cap, activeCurrency, inrUnit)}</div>
                          <div className="mt-0.5">
                            <SegmentBadge segment={s.market_cap_segment} basis={s.market_cap_segment_basis} />
                          </div>
                        </td>
                        {includeDcf && (
                          <>
                            <td className="py-2.5 px-3 text-right text-sky-300">
                              {fmtPct(s.wacc_pct)}
                            </td>
                            <td className="py-2.5 px-3 text-right whitespace-nowrap">
                              <div className="text-amber-300 font-semibold">{fmtPrice(s.intrinsic_value, curSym)}</div>
                              <div className="mt-0.5">
                                <ValuationBadge
                                  verdict={s.valuation_verdict}
                                  code={s.valuation_code}
                                  label={s.valuation_label}
                                />
                              </div>
                            </td>
                            <td className={`py-2.5 px-3 text-right font-bold whitespace-nowrap ${
                              mos == null ? 'text-slate-500' : mos >= 30 ? 'text-emerald-400' : mos >= 0 ? 'text-amber-300' : 'text-rose-400'
                            }`}>
                              {fmtPct(mos)}
                            </td>
                          </>
                        )}
                        <td className="py-2.5 px-3 text-right whitespace-nowrap text-slate-300">
                          {computed ? `${fmtPct(s.roe)} / ${fmtPct(s.roce_5y_avg)}` : 'N/A'}
                        </td>
                        <td className={`py-2.5 px-3 text-right ${
                          s.de_ratio == null ? 'text-slate-500' : s.de_ratio <= 0.3 ? 'text-emerald-400' : 'text-slate-300'
                        }`}>
                          {fmtNum(s.de_ratio, 2)}
                        </td>
                        <td className="py-2.5 px-3 text-right whitespace-nowrap">
                          <MoatBar score={s.moat_score ?? null} align="right" />
                        </td>
                        <td className="py-2.5 px-3 text-center whitespace-nowrap">
                          <VerificationPill status={s.verification_status} />
                        </td>
                        <td className="py-2.5 px-3 text-center whitespace-nowrap">
                          <LayerSignalPills stock={s} />
                        </td>
                        <td className="py-2.5 px-3 text-center whitespace-nowrap">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                navigate(`/stock/${encodeURIComponent(s.symbol)}`);
                              }}
                              title="Open Full Chart, Ratios & Latest News"
                              className="px-2 py-1 rounded bg-[#161f30] hover:bg-emerald-600/20 border border-[#243049] text-emerald-300 text-[10px] font-semibold"
                            >
                              Full View
                            </button>
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                handleResyncTicker(s.symbol);
                              }}
                              disabled={resyncingTicker === s.symbol}
                              title={computed ? 'Re-sync & Recalculate 3-Statement DCF + Layers' : 'Compute 3-Statement DCF + Layers'}
                              className="px-2 py-1 rounded bg-[#161f30] hover:bg-blue-600/20 border border-[#243049] text-blue-300 text-[10px] font-semibold disabled:opacity-50"
                            >
                              {resyncingTicker === s.symbol ? '...' : computed ? 'Re-sync' : 'DCF'}
                            </button>
                            {isExpanded ? <ChevronUp className="w-3.5 h-3.5 text-slate-400" /> : <ChevronDown className="w-3.5 h-3.5 text-slate-400" />}
                          </div>
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr>
                          <td colSpan={includeDcf ? 13 : 10} className="p-0">
                            <ExpandedDetail
                              stock={s}
                              inrUnit={inrUnit}
                              includeDcf={includeDcf}
                              resyncing={resyncingTicker === s.symbol}
                              onResync={handleResyncTicker}
                              onOpenStock={(sym) => navigate(`/stock/${encodeURIComponent(sym)}`)}
                            />
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Bar */}
        {data && data.total_pages > 1 && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 px-4 py-2.5 bg-[#0c101a] border-t border-[#1f293d] text-xs font-mono text-slate-400">
            <span>
              Page {data.page} of {data.total_pages} · Showing {stocks.length} of {data.total_universe_matching.toLocaleString()} matching
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#161f30] border border-[#243049] disabled:opacity-40 hover:text-white"
              >
                <ChevronLeft className="w-3.5 h-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#161f30] border border-[#243049] disabled:opacity-40 hover:text-white"
              >
                Next <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Footer Disclaimer */}
      <div className="text-[10px] text-slate-500 font-mono text-center py-2 border-t border-[#1f293d]">
        {data?.disclaimer || 'Educational research tool. Not investment advice. Do your own research.'} · US strictly in USD ($) via SEC EDGAR XBRL · India strictly in INR (₹) via Ind-AS.
      </div>
    </div>
  );
};

export default BuffetScreenerPage;
