export type DataFreshness = 'LIVE' | 'DELAYED' | 'EOD';

export interface MarketIndex {
  name: string;
  symbol: string;
  price: number | null;
  change: number | null;
  change_pct: number | null;
  direction: 'up' | 'down' | 'neutral';
  data_freshness?: DataFreshness;
}

export interface SectorPerf {
  sector: string;
  etf: string;
  price?: number | null;
  change_pct: number | null;
}

export interface StockQuote {
  ticker: string;
  company?: string;
  currency?: string;
  change?: number | null;
  price: number | null;
  prev_close?: number | null;
  change_pct?: string | number | null;
  market_cap?: number | null;
  enterprise_value?: number | null;
  volume?: number | null;
  avg_volume?: number | null;
  pe?: string | number | null;
  forward_pe?: string | number | null;
  peg?: string | number | null;
  ps?: string | number | null;
  pb?: string | number | null;
  ev_ebitda?: string | number | null;
  roe?: string | number | null;
  roa?: string | number | null;
  roic?: string | number | null;
  gross_margin?: string | number | null;
  oper_margin?: string | number | null;
  profit_margin?: string | number | null;
  current_ratio?: string | number | null;
  quick_ratio?: string | number | null;
  debt_eq?: string | number | null;
  dividend_ttm?: string | number | null;
  dividend_est?: string | number | null;
  rsi_14?: string | number | null;
  sma20?: string | number | null;
  sma50?: string | number | null;
  sma200?: string | number | null;
  w52_high?: string | null;
  w52_low?: string | null;
  beta?: string | number | null;
  eps_ttm?: string | number | null;
  cash_sh?: string | number | null;
  book_sh?: string | number | null;
  short_float?: string | number | null;
  sector?: string;
  industry?: string;
  country?: string;
  exchange?: string;
  website?: string;
  description?: string;
  target_price?: number | null;
  recom?: string | null;
  data_source?: string;
  data_freshness?: DataFreshness;
  last_updated?: string;
}

export interface OHLCVBar {
  Date: string;
  Open: number;
  High: number;
  Low: number;
  Close: number;
  Volume: number;
}

export interface Watchlist {
  id: number;
  name: string;
  created_at: string;
}

export interface NewsItem {
  source: string;
  title: string;
  url: string;
  summary?: string;
  published?: string;
  date?: string;
  category?: string;
  category_theme?: string;
  ticker_tags?: string[];
  news_sentiment?: { label: string; type_tag?: string; is_investment_signal?: boolean };
  fundamental_impact?: { level: string; reason?: string; type_tag?: string };
  market_reaction?: { status: string; direction?: string; type_tag?: string };
}

export interface OptionContract {
  contractSymbol?: string;
  strike?: number;
  lastPrice?: number;
  bid?: number;
  ask?: number;
  change?: number;
  percentChange?: number;
  volume?: number;
  openInterest?: number;
  impliedVolatility?: number;
  delta?: number;
  gamma?: number;
  theta?: number;
  vega?: number;
}

export interface StrikeGexItem {
  strike: number;
  net_gex: number;
  call_gex: number;
  put_gex: number;
  call_oi: number;
  put_oi: number;
  call_vol?: number;
  put_vol?: number;
}

export interface OptionsAnalytics {
  current_price: number;
  call_wall: number | null;
  call_wall_gex: number;
  put_wall: number | null;
  put_wall_gex: number;
  net_gex: number;
  net_dollar_gex?: number;
  total_vega: number;
  total_theta: number;
  total_call_oi: number;
  total_put_oi: number;
  put_call_ratio: number;
  zero_gamma: number | null;
  gex_by_strike: StrikeGexItem[];
  full_strikes_count?: number;
  expirations_analyzed?: number;
}

export interface OptionsData {
  ticker: string;
  mode?: 'all' | 'single';
  expirations: string[];
  selected_expiration: string;
  calls: OptionContract[];
  puts: OptionContract[];
  analytics?: OptionsAnalytics;
  data_freshness?: DataFreshness;
  last_updated?: string;
  error?: string;
}
