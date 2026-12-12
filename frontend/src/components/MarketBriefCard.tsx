import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import {
  Sparkles, RefreshCw, ExternalLink, Clock, TrendingUp, TrendingDown, Minus, Bell
} from 'lucide-react';

interface Catalyst {
  lead_in: string;
  text: string;
  url: string;
}

interface WatchlistAlert {
  tickers: string[];
  badge: string;
  title: string;
  source: string;
  url: string;
  relative_time: string;
}

interface BriefHeadline {
  source: string;
  title: string;
  url: string;
  summary?: string;
  published?: string;
  relative_time: string;
  ticker_tags?: string[];
  relevance: string;
  is_watchlist_hit?: boolean;
  screen_badges?: string[];
}

interface NewsBriefResponse {
  timeframe: 'daily' | 'weekly';
  window_label: string;
  cache_ttl_hours: number;
  article_count: number;
  executive_summary: {
    sentiment: 'Bullish' | 'Bearish' | 'Mixed';
    market_pulse: string;
    catalysts: Catalyst[];
    sector_highlights: string;
    watchlist_alerts: WatchlistAlert[];
    summarizer_engine?: string;
  };
  headlines: BriefHeadline[];
  last_updated: string;
}

export const MarketBriefCard: React.FC = () => {
  const navigate = useNavigate();
  const [timeframe, setTimeframe] = useState<'daily' | 'weekly'>('daily');
  const [relevanceFilter, setRelevanceFilter] = useState<string>('ALL');
  const [brief, setBrief] = useState<NewsBriefResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadBrief = useCallback(async (tf: 'daily' | 'weekly', force = false) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getNewsBrief(tf, force);
      setBrief(res);
    } catch (err: any) {
      setError(err?.message || 'Unable to generate Market Brief right now.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadBrief(timeframe, false);
  }, [timeframe, loadBrief]);

  const sentiment = brief?.executive_summary?.sentiment || 'Mixed';
  const sentimentStyle =
    sentiment === 'Bullish'
      ? 'bg-emerald-950/60 text-emerald-400 border-emerald-500/40'
      : sentiment === 'Bearish'
      ? 'bg-rose-950/60 text-rose-400 border-rose-500/40'
      : 'bg-amber-950/60 text-amber-300 border-amber-500/40';

  const SentimentIcon =
    sentiment === 'Bullish' ? TrendingUp : sentiment === 'Bearish' ? TrendingDown : Minus;

  const filteredHeadlines = (brief?.headlines || []).filter((h) =>
    relevanceFilter === 'ALL' ? true : h.relevance === relevanceFilter
  );

  const formattedUpdated = brief?.last_updated
    ? new Date(brief.last_updated.endsWith('Z') ? brief.last_updated : `${brief.last_updated}Z`).toLocaleString()
    : '--';

  return (
    <div className="bg-[#111622] border border-[#1f293d] rounded-xl overflow-hidden shadow-lg font-mono">
      {/* Header Bar with Segmented Toggle + Refresh */}
      <div className="px-4 py-3 bg-[#0c101a] border-b border-[#1f293d] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 flex-wrap">
          <div className="flex items-center gap-1.5 text-amber-300 font-bold text-sm">
            <Sparkles className="w-4 h-4" />
            <span>MARKET BRIEF · IN A NUTSHELL</span>
          </div>
          {brief && (
            <span className="text-[10px] px-2 py-0.5 rounded bg-[#161f30] text-slate-400 border border-[#243049]">
              {brief.window_label} · {brief.article_count} deduped stories · Cache {brief.cache_ttl_hours}h
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Segmented Daily | Weekly Toggle */}
          <div className="inline-flex bg-[#161f30] p-0.5 rounded-md border border-[#243049] text-xs">
            <button
              type="button"
              onClick={() => setTimeframe('daily')}
              className={`px-3 py-1 rounded font-bold transition-colors ${
                timeframe === 'daily'
                  ? 'bg-blue-600 text-white shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Daily (24h)
            </button>
            <button
              type="button"
              onClick={() => setTimeframe('weekly')}
              className={`px-3 py-1 rounded font-bold transition-colors ${
                timeframe === 'weekly'
                  ? 'bg-blue-600 text-white shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Weekly (7d)
            </button>
          </div>

          <button
            type="button"
            onClick={() => loadBrief(timeframe, true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-[11px] text-slate-200 disabled:opacity-50"
            title="Bypass cache and refresh summary"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-blue-400' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 text-xs text-rose-400 bg-rose-950/20 border-b border-rose-500/20">
          {error}
        </div>
      )}

      {loading && !brief ? (
        <div className="p-10 text-center text-xs text-slate-400">
          <RefreshCw className="w-5 h-5 animate-spin text-blue-400 mx-auto mb-2" />
          Synthesizing {timeframe === 'daily' ? '24-hour' : '7-day'} macro catalysts &amp; watchlist alerts...
        </div>
      ) : brief ? (
        <div className="p-4 space-y-4">
          {/* Highlighted Executive Summary Callout Box */}
          <div className="bg-gradient-to-br from-[#131b2c] to-[#0e1422] border border-[#2a3958] rounded-lg p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${sentimentStyle}`}>
                  <SentimentIcon className="w-3.5 h-3.5" />
                  SENTIMENT: {sentiment.toUpperCase()}
                </span>
                <span className="text-[10px] text-slate-500">
                  {brief.executive_summary.summarizer_engine}
                </span>
              </div>
              <span className="text-[10px] text-slate-400 flex items-center gap-1">
                <Clock className="w-3 h-3" /> Last updated: {formattedUpdated}
              </span>
            </div>

            {/* Market Pulse (1-2 sentences) */}
            <p className="text-xs sm:text-sm text-slate-100 leading-relaxed font-sans font-medium">
              {brief.executive_summary.market_pulse}
            </p>

            {/* Catalysts & Sector Highlights Grid */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 pt-2 border-t border-[#22304a]">
              {/* Top 3-5 Macro & Market Catalysts */}
              <div className="lg:col-span-2 space-y-1.5">
                <div className="text-[10px] text-amber-300 font-bold uppercase tracking-wider">
                  Top Macro &amp; Market Catalysts
                </div>
                <ul className="space-y-1.5 text-xs font-sans">
                  {(brief.executive_summary.catalysts || []).map((c, idx) => (
                    <li key={idx} className="flex items-start gap-2 text-slate-300">
                      <span className="text-blue-400 font-bold mt-0.5">•</span>
                      <span>
                        <strong className="text-slate-100">{c.lead_in}:</strong>{' '}
                        <a
                          href={c.url}
                          target="_blank"
                          rel="noreferrer"
                          className="hover:text-blue-300 hover:underline"
                        >
                          {c.text}
                        </a>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Sector Rotation & Screened/Watchlist Alerts */}
              <div className="space-y-3 bg-[#0c101a]/70 border border-[#1f293d] rounded-md p-3">
                <div>
                  <div className="text-[10px] text-sky-400 font-bold uppercase tracking-wider mb-1">
                    Sector &amp; Mover Pulse
                  </div>
                  <p className="text-[11px] font-sans text-slate-300 leading-snug">
                    {brief.executive_summary.sector_highlights}
                  </p>
                </div>

                <div>
                  <div className="text-[10px] text-emerald-400 font-bold uppercase tracking-wider mb-1 flex items-center gap-1">
                    <Bell className="w-3 h-3" /> Watchlist &amp; Screened Alerts
                  </div>
                  {(brief.executive_summary.watchlist_alerts || []).length === 0 ? (
                    <p className="text-[11px] text-slate-500">
                      No direct watchlist or Buffet-screened ticker catalysts in this window.
                    </p>
                  ) : (
                    <div className="space-y-1.5">
                      {brief.executive_summary.watchlist_alerts.slice(0, 4).map((al, i) => (
                        <div key={i} className="text-[11px] border-b border-[#192234] last:border-0 pb-1 last:pb-0">
                          <div className="flex flex-wrap items-center gap-1 mb-0.5">
                            {al.tickers.map((tk) => (
                              <button
                                key={tk}
                                type="button"
                                onClick={() => navigate(`/stock/${encodeURIComponent(tk)}`)}
                                className="px-1.5 py-0.2 rounded bg-blue-600/20 text-blue-300 border border-blue-500/30 text-[9px] font-bold hover:bg-blue-600/30"
                              >
                                {tk}
                              </button>
                            ))}
                            <span className="text-[9px] text-emerald-400">{al.badge}</span>
                            <span className="text-[9px] text-slate-500 ml-auto">{al.relative_time}</span>
                          </div>
                          <a
                            href={al.url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-slate-300 hover:text-white line-clamp-1 font-sans"
                          >
                            {al.title}
                          </a>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Scrollable Top Source Headlines List with Relevance Filter */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-bold text-slate-300 uppercase">
                Top Source Headlines ({filteredHeadlines.length})
              </span>
              <div className="flex flex-wrap items-center gap-1 text-[10px]">
                {['ALL', 'Watchlist / Screened', 'Macro / Economy', 'Sector Movers', 'Broad Market'].map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setRelevanceFilter(cat)}
                    className={`px-2 py-0.5 rounded border transition-colors ${
                      relevanceFilter === cat
                        ? 'bg-blue-600/20 text-blue-300 border-blue-500/40 font-bold'
                        : 'bg-[#161f30] text-slate-400 border-[#243049] hover:text-slate-200'
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            </div>

            <div className="max-h-72 overflow-y-auto border border-[#1f293d] rounded-lg divide-y divide-[#1a2234] bg-[#0d1220]">
              {filteredHeadlines.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-500">
                  No stories in category &ldquo;{relevanceFilter}&rdquo; during this window.
                </div>
              ) : (
                filteredHeadlines.map((h, i) => (
                  <div
                    key={`${h.url}-${i}`}
                    className="px-3 py-2.5 hover:bg-[#131b2c] transition-colors flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className="text-blue-400 font-bold">{h.source}</span>
                        <span className="text-slate-500">• {h.relative_time}</span>
                        <span className={`px-1.5 py-0.2 rounded border text-[9px] ${
                          h.relevance === 'Watchlist / Screened'
                            ? 'bg-emerald-950/60 text-emerald-300 border-emerald-500/30'
                            : h.relevance === 'Macro / Economy'
                            ? 'bg-amber-950/60 text-amber-300 border-amber-500/30'
                            : 'bg-[#161f30] text-slate-400 border-[#243049]'
                        }`}>
                          {h.relevance}
                        </span>
                        {(h.ticker_tags || []).map((tk) => (
                          <button
                            key={tk}
                            type="button"
                            onClick={() => navigate(`/stock/${encodeURIComponent(tk)}`)}
                            className="px-1.5 py-0.2 rounded bg-indigo-950/60 text-indigo-300 border border-indigo-500/30 text-[9px] font-bold hover:bg-indigo-900/60"
                          >
                            {tk}
                          </button>
                        ))}
                      </div>
                      <a
                        href={h.url}
                        target="_blank"
                        rel="noreferrer"
                        className="block text-xs font-sans text-slate-200 hover:text-blue-300 font-medium leading-snug"
                      >
                        {h.title}
                      </a>
                    </div>
                    <a
                      href={h.url}
                      target="_blank"
                      rel="noreferrer"
                      className="shrink-0 inline-flex items-center gap-1 text-[10px] text-slate-400 hover:text-blue-300"
                    >
                      Read <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
};

export default MarketBriefCard;
