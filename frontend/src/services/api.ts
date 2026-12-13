const API_STORAGE_KEY = 'finding_alpha_api_url';

export function normalizeApiBase(raw: string): string {
  const trimmed = (raw || '').trim().replace(/\/+$/, '');
  if (!trimmed) return '';
  if ((trimmed.startsWith('http://') || trimmed.startsWith('https://')) && !trimmed.endsWith('/api')) {
    return `${trimmed}/api`;
  }
  return trimmed;
}

export function getDefaultApiBaseUrl(): string {
  const envUrl = normalizeApiBase((import.meta as any).env?.VITE_API_BASE_URL || '');
  return envUrl || '/api';
}

export function getApiBaseUrl(): string {
  try {
    const saved = window.localStorage.getItem(API_STORAGE_KEY);
    const normalized = normalizeApiBase(saved || '');
    if (normalized) return normalized;
  } catch {
    // ignore storage errors
  }
  return getDefaultApiBaseUrl();
}

export function setApiBaseUrl(raw: string): string {
  const normalized = normalizeApiBase(raw);
  try {
    if (normalized) {
      window.localStorage.setItem(API_STORAGE_KEY, normalized);
    } else {
      window.localStorage.removeItem(API_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
  return getApiBaseUrl();
}

export function getHealthUrl(): string {
  const base = getApiBaseUrl();
  if (base.startsWith('http://') || base.startsWith('https://')) {
    return base.endsWith('/api') ? `${base.slice(0, -4)}/health` : `${base}/health`;
  }
  return '/health';
}

export function isNativeMobileApp(): boolean {
  try {
    return Boolean((window as any)?.Capacitor?.isNativePlatform?.());
  } catch {
    return false;
  }
}

export async function fetchJson<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const apiBase = getApiBaseUrl();
  const url = `${apiBase}${endpoint.startsWith('/') ? endpoint : `/${endpoint}`}`;
  const res = await fetch(url, {
    ...options,
    credentials: 'include',
  });
  if (!res.ok) {
    let msg = `API Error: ${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) msg = String(body.detail);
    } catch {
      // ignore non-json error bodies
    }
    const err = new Error(msg) as Error & { status?: number };
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export const api = {
  // Authentication & Access Tiers
  getAuthMe: () =>
    fetchJson<{
      authenticated: boolean;
      tier: 'base' | 'pro';
      role: 'owner' | 'member' | null;
      email: string | null;
      name: string | null;
      auth_configured: boolean;
    }>('/auth/me'),
  login: (email: string, password: string) =>
    fetchJson<{
      authenticated: boolean;
      tier: 'pro';
      role: 'owner' | 'member';
      email: string;
      name?: string | null;
    }>('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    }),
  logout: () =>
    fetchJson<{ authenticated: boolean; tier: 'base'; role: null; email: null; name: null }>('/auth/logout', {
      method: 'POST',
    }),
  trackPageView: (path: string) =>
    fetchJson<{ ok: boolean }>('/auth/track', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path }),
    }),
  getBasePreview: () => fetchJson<any>('/base/preview'),

  // Owner Admin: User Access Control & Visitor Audit Logs
  getAdminUsers: () => fetchJson<any>('/admin/users'),
  createAdminUser: (payload: {
    email: string;
    name?: string;
    password: string;
    expires_in_days?: number;
    notes?: string;
  }) =>
    fetchJson<any>('/admin/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateAdminUser: (
    userId: number,
    payload: {
      name?: string;
      is_active?: boolean;
      notes?: string;
      expires_in_days?: number;
      clear_expiry?: boolean;
      new_password?: string;
    }
  ) =>
    fetchJson<any>(`/admin/users/${userId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteAdminUser: (userId: number) =>
    fetchJson<any>(`/admin/users/${userId}`, { method: 'DELETE' }),
  getAdminActivity: (params: { event_type?: string; actor?: string; search?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.event_type) query.set('event_type', params.event_type);
    if (params.actor) query.set('actor', params.actor);
    if (params.search) query.set('search', params.search);
    if (params.limit) query.set('limit', String(params.limit));
    return fetchJson<any>(`/admin/activity?${query.toString()}`);
  },
  getAdminActivityExportUrl: () => `${getApiBaseUrl()}/admin/activity/export.csv`,

  // Market
  getMarketOverview: () => fetchJson<any[]>('/market/overview'),
  getSectors: () => fetchJson<any[]>('/market/sectors'),
  getSectorStocks: (sector: string) => fetchJson<{ sector: string; tickers: string[] }>(`/sectors/${sector}/stocks`),

  // Stock
  getQuote: (ticker: string) => fetchJson<any>(`/stock/${ticker}/quote`),
  getFundamentals: (ticker: string) => fetchJson<any>(`/stock/${ticker}/fundamentals`),
  getHistory: (ticker: string, period = '1y', interval = '1d') =>
    fetchJson<any[]>(`/stock/${ticker}/history?period=${period}&interval=${interval}`),
  getFinancials: (ticker: string) => fetchJson<any>(`/stock/${ticker}/financials`),
  getStockNews: (ticker: string) => fetchJson<any[]>(`/stock/${ticker}/news`),
  getStockInsider: (ticker: string) => fetchJson<any[]>(`/stock/${ticker}/insider`),

  // Screener
  getScreenerPresets: () => fetchJson<string[]>('/screener/presets'),
  getScreenerResults: (params: Record<string, any>) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        query.append(k, String(v));
      }
    });
    return fetchJson<any[]>(`/screener/results?${query.toString()}`);
  },

  // Watchlists
  getWatchlists: () => fetchJson<any[]>('/watchlist/'),
  createWatchlist: (name: string) =>
    fetchJson<any>('/watchlist/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),
  deleteWatchlist: (id: number) => fetchJson<any>(`/watchlist/${id}`, { method: 'DELETE' }),
  renameWatchlist: (id: number, name: string) =>
    fetchJson<any>(`/watchlist/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),
  getWatchlistItems: (id: number) => fetchJson<any[]>(`/watchlist/${id}/items`),
  addToWatchlist: (id: number, ticker: string) =>
    fetchJson<any>(`/watchlist/${id}/items`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ticker }),
    }),
  removeFromWatchlist: (id: number, ticker: string) =>
    fetchJson<any>(`/watchlist/${id}/items/${ticker}`, { method: 'DELETE' }),

  // Options
  getOptionsChain: (ticker: string, expiration?: string) => {
    const ep = expiration ? `?expiration=${expiration}` : '';
    return fetchJson<any>(`/options/${ticker}${ep}`);
  },

  // News
  getGlobalNews: (ticker?: string, limit = 100) => {
    const query = ticker ? `?ticker=${ticker}&limit=${limit}` : `?limit=${limit}`;
    return fetchJson<any[]>(`/news/${query}`);
  },
  getNewsBrief: (timeframe: 'daily' | 'weekly' = 'daily', forceRefresh = false) =>
    fetchJson<any>(`/news/brief?timeframe=${timeframe}&force_refresh=${forceRefresh}`),

  // Unified Multi-Market Tickers (US 10k+ & India 2.6k+)
  searchTickers: (q: string, market = 'ALL', index?: string, limit = 20) => {
    const query = new URLSearchParams({ q, market, limit: String(limit) });
    if (index && index !== 'ALL') query.set('index', index);
    return fetchJson<any[]>(`/tickers/search?${query.toString()}`);
  },
  getTickerStats: () => fetchJson<any>('/tickers/stats'),
  syncTickerUniverse: () =>
    fetchJson<any>('/buffet/universe/sync', { method: 'POST' }),

  // Buffet Screener (US Whole Market + India NSE/BSE, 3-Statement DCF)
  getBuffetScreenerUS: (params: Record<string, any> = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') query.append(k, String(v));
    });
    return fetchJson<any>(`/buffet/screener/us?${query.toString()}`);
  },
  getBuffetScreenerIndia: (params: Record<string, any> = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') query.append(k, String(v));
    });
    return fetchJson<any>(`/buffet/screener/india?${query.toString()}`);
  },
  getBuffetValuation: (ticker: string, paramsOrMarket: Record<string, any> | string = {}) => {
    if (typeof paramsOrMarket === 'string') {
      return fetchJson<any>(`/buffet/valuation/${encodeURIComponent(ticker)}?market=${paramsOrMarket}`);
    }
    const query = new URLSearchParams();
    Object.entries(paramsOrMarket).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') query.append(k, String(v));
    });
    const qs = query.toString();
    return fetchJson<any>(`/buffet/valuation/${encodeURIComponent(ticker)}${qs ? `?${qs}` : ''}`);
  },
  resyncBuffetTicker: (ticker: string) =>
    fetchJson<any>(`/buffet/resync/${encodeURIComponent(ticker)}`, { method: 'POST' }),
  getFilingThesis: (ticker: string, forceRefresh = false) =>
    fetchJson<any>(`/buffet/thesis/${encodeURIComponent(ticker)}${forceRefresh ? '?force_refresh=true' : ''}`),
  startBuffetBatchSync: (params: { market?: string; index?: string; limit?: number; force_refresh?: boolean } = {}) => {
    const query = new URLSearchParams();
    if (params.market) query.set('market', params.market);
    if (params.index) query.set('index', params.index);
    if (params.limit) query.set('limit', String(params.limit));
    if (params.force_refresh) query.set('force_refresh', 'true');
    return fetchJson<any>(`/buffet/batch/sync?${query.toString()}`, { method: 'POST' });
  },
  getBuffetBatchStatus: (jobId: string) =>
    fetchJson<any>(`/buffet/batch/${encodeURIComponent(jobId)}`),
  getBuffetConfig: (market = 'us') =>
    fetchJson<any>(`/buffet/config?market=${market}`),
  getBuffettIndicator: (
    market: 'us' | 'india' = 'us',
    overrides?: { gdp_trillion?: number; mcap_trillion?: number },
  ) => {
    const query = new URLSearchParams({ market });
    if (overrides?.gdp_trillion != null && overrides.gdp_trillion > 0) {
      query.append('gdp_trillion', String(overrides.gdp_trillion));
    }
    if (overrides?.mcap_trillion != null && overrides.mcap_trillion > 0) {
      query.append('mcap_trillion', String(overrides.mcap_trillion));
    }
    return fetchJson<any>(`/buffet/buffett-indicator?${query.toString()}`);
  },
  getBuffetUniverse: () =>
    fetchJson<any>('/buffet/universe'),

  // SEC EDGAR Fundamentals & 3-Statement Valuation
  getMacroBuffettIndicator: () =>
    fetchJson<any>('/sec/macro/buffett-indicator'),
  getSecAnalysis: (ticker: string, params: Record<string, any> = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') query.append(k, String(v));
    });
    const qs = query.toString();
    return fetchJson<any>(`/sec/${encodeURIComponent(ticker)}/analysis${qs ? `?${qs}` : ''}`);
  },
  getThreeStatementDcf: (ticker: string, params: Record<string, any> = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') query.append(k, String(v));
    });
    const qs = query.toString();
    return fetchJson<any>(`/sec/${encodeURIComponent(ticker)}/three-statement${qs ? `?${qs}` : ''}`);
  },
  resyncSecTicker: (ticker: string) =>
    fetchJson<any>(`/sec/${encodeURIComponent(ticker)}/resync`, { method: 'POST' }),
  getSecScreener: (params: Record<string, any> = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') query.append(k, String(v));
    });
    return fetchJson<any>(`/sec/screener?${query.toString()}`);
  },

  // Historical Backtesting Agent
  getBacktestPresets: () => fetchJson<any>('/backtest/presets'),
  startBacktest: (payload: Record<string, any>) =>
    fetchJson<any>('/backtest/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getBacktestJob: (jobId: string) => fetchJson<any>(`/backtest/jobs/${jobId}`),
  getBacktestJobs: () => fetchJson<any[]>('/backtest/jobs'),

  // User Suggestions & Feedback
  getFeedback: (category?: string) => {
    const qs = category && category !== 'ALL' ? `?category=${encodeURIComponent(category)}` : '';
    return fetchJson<any[]>(`/feedback/${qs}`);
  },
  submitFeedback: (payload: { name?: string; email?: string; category: string; title: string; message: string; page_context?: string }) =>
    fetchJson<any>('/feedback/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  upvoteFeedback: (id: number) =>
    fetchJson<any>(`/feedback/${id}/upvote`, { method: 'POST' }),
};
