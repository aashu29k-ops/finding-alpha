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

interface NewsSentimentDim {
  label: string;
  pos_hits?: number;
  neg_hits?: number;
  type_tag?: string;
  is_investment_signal?: boolean;
}

interface FundamentalImpactDim {
  level: string;
  reason?: string;
  type_tag?: string;
}

interface MarketReactionDim {
  status: string;
  direction?: string;
  type_tag?: string;
}

interface WatchlistAlert {
  tickers: string[];
  badge: string;
  title: string;
  source: string;
  url: string;
  relative_time: string;
  news_sentiment?: NewsSentimentDim;
  fundamental_impact?: FundamentalImpactDim;
  market_reaction?: MarketReactionDim;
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
  category?: string;
  category_theme?: string;
  is_watchlist_hit?: boolean;
  screen_badges?: string[];
  news_sentiment?: NewsSentimentDim;
  fundamental_impact?: FundamentalImpactDim;
  market_reaction?: MarketReactionDim;
}

interface NewsBriefResponse {
  timeframe: 'daily' | 'weekly';
  window_label: string;
  cache_ttl_hours: number;
  article_count: number;
  executive_summary: {
    sentiment: string;
    news_sentiment?: {
      label: string;
      positive_headlines: number;
      negative_headlines: number;
      neutral_headlines: number;
      total_headlines: number;
      basis?: string;
      type_tag?: string;
      is_investment_signal?: boolean;
      note?: string;
    };
    fundamental_impact?: {
      label: string;
      direct_fundamental_count: number;
      macro_indirect_count: number;
      commentary_only_count: number;
      type_tag?: string;
      note?: string;
    };
    market_reaction?: {
      label: string;
      indices_summary?: string;
      as_of_date?: string | null;
      prev_close_date?: string | null;
      source?: string;
      type_tag?: string;
      note?: string;
    };
    market_pulse: string;
    catalysts: Catalyst[];
    sector_highlights: string;
    watchlist_alerts: WatchlistAlert[];
    summarizer_engine?: string;
    disclaimer?: string;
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

  const newsTone = brief?.executive_summary?.news_sentiment;
  const fundImpact = brief?.executive_summary?.fundamental_impact;
  const mktReaction = brief?.executive_summary?.market_reaction;

  const toneLabel = newsTone?.label || brief?.executive_summary?.sentiment || 'Neutral / Mixed Tone';
  const toneStyle =
    toneLabel.includes('Positive') || toneLabel === 'Bullish'
      ? 'bg-emerald-950/60 text-emerald-300 border-emerald-500/40'
      : toneLabel.includes('Negative') || toneLabel === 'Bearish'
      ? 'bg-rose-950/60 text-rose-300 border-rose-500/40'
      : 'bg-amber-950/60 text-amber-300 border-amber-500/40';

  const ToneIcon =
    toneLabel.includes('Positive') || toneLabel === 'Bullish'
      ? TrendingUp
      : toneLabel.includes('Negative') || toneLabel === 'Bearish'
      ? TrendingDown
      : Minus;

  const mktLabel = mktReaction?.label || 'Mixed Index Dispersion';
  const mktStyle =
    mktLabel.includes('Higher')
      ? 'text-emerald-400'
      : mktLabel.includes('Lower')
      ? 'text-rose-400'
      : 'text-amber-300';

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
          <div className="bg-gradient-to-br from-[#131b2c] to-[#0e1422] border border-[#2a3958] rounded-lg p-4 space-y-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 flex-wrap">
                <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${toneStyle}`}>
                  <ToneIcon className="w-3.5 h-3.5" />
                  HEADLINE TONE: {toneLabel.toUpperCase()}
                </span>
                <span className="text-[9px] px-2 py-0.5 rounded bg-slate-800/90 text-slate-300 border border-slate-700 font-bold">
                  NOT AN INVESTMENT SIGNAL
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

            {/* Separated 3 Dimensions: News Sentiment vs Fundamental Impact vs Market Reaction */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1 min-w-0">
              <div className="bg-[#0b101b] border border-[#1f293d] rounded-md p-3 space-y-1 min-w-0 overflow-hidden">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[9px] text-slate-400 uppercase font-bold">1. News Sentiment (Tone)</span>
                  <span className="text-[8px] px-1 rounded bg-slate-800 text-slate-400 border border-slate-700">
                    {newsTone?.type_tag || 'CALCULATED'}
                  </span>
                </div>
                <div className="text-xs font-bold text-slate-100">{toneLabel}</div>
                <div className="text-[10px] text-slate-400">
                  {newsTone
                    ? `${newsTone.positive_headlines} positive · ${newsTone.negative_headlines} negative · ${newsTone.neutral_headlines} neutral headlines`
                    : 'Headline tone counts'}
                </div>
                <div className="text-[9px] text-amber-300/90 pt-0.5">
                  {newsTone?.note || 'Descriptive headline tone only — not an investment signal.'}
                </div>
              </div>

              <div className="bg-[#0b101b] border border-[#1f293d] rounded-md p-3 space-y-1 min-w-0 overflow-hidden">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[9px] text-slate-400 uppercase font-bold">2. Fundamental Impact</span>
                  <span className="text-[8px] px-1 rounded bg-slate-800 text-slate-400 border border-slate-700">
                    {fundImpact?.type_tag || 'CALCULATED'}
                  </span>
                </div>
                <div className="text-xs font-bold text-sky-300">{fundImpact?.label || 'Mixed'}</div>
                <div className="text-[10px] text-slate-400">
                  {fundImpact
                    ? `${fundImpact.direct_fundamental_count} direct · ${fundImpact.macro_indirect_count} macro · ${fundImpact.commentary_only_count} commentary`
                    : 'Filing / earnings linkage'}
                </div>
                <div className="text-[9px] text-slate-500 pt-0.5">
                  {fundImpact?.note || 'Confirm revenue, cash flow, and guidance impact in primary filings.'}
                </div>
              </div>

              <div className="bg-[#0b101b] border border-[#1f293d] rounded-md p-3 space-y-1 min-w-0 overflow-hidden">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[9px] text-slate-400 uppercase font-bold">3. Market Reaction</span>
                  <span className="text-[8px] px-1 rounded bg-slate-800 text-slate-400 border border-slate-700">
                    {mktReaction?.type_tag || 'REPORTED'}
                  </span>
                </div>
                <div className={`text-xs font-bold ${mktStyle}`}>{mktLabel}</div>
                <div className="text-[10px] text-slate-300">
                  {mktReaction?.indices_summary || 'Live benchmark closes'}
                </div>
                <div className="text-[9px] text-slate-500 pt-0.5">
                  {mktReaction?.as_of_date ? `As of ${mktReaction.as_of_date} · ` : ''}
                  {mktReaction?.source || 'Yahoo Finance'}
                </div>
              </div>
            </div>

            {/* Catalysts & Sector Highlights Grid */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 pt-2 border-t border-[#22304a]">
              {/* Top 3-5 Macro & Market Catalysts */}
              <div className="lg:col-span-2 space-y-1.5 min-w-0">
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
              <div className="space-y-3 bg-[#0c101a]/70 border border-[#1f293d] rounded-md p-3 min-w-0 overflow-hidden">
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
                            title={al.title}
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
                {['ALL', 'Watchlist / Screened', 'Macro / Economy', 'Sector Movers', 'Broad Market', 'Geopolitical / General'].map((cat) => (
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

            <div className="max-h-80 overflow-y-auto border border-[#1f293d] rounded-lg divide-y divide-[#1a2234] bg-[#0d1220]">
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
                    <div className="min-w-0 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className="text-blue-400 font-bold">{h.source}</span>
                        <span className="text-slate-500">• {h.relative_time}</span>
                        <span className={`px-1.5 py-0.2 rounded border text-[9px] ${
                          h.relevance === 'Watchlist / Screened'
                            ? 'bg-emerald-950/60 text-emerald-300 border-emerald-500/30'
                            : h.relevance === 'Macro / Economy'
                            ? 'bg-amber-950/60 text-amber-300 border-amber-500/30'
                            : h.relevance === 'Geopolitical / General'
                            ? 'bg-slate-800/80 text-slate-300 border-slate-600/40'
                            : 'bg-[#161f30] text-slate-400 border-[#243049]'
                        }`}>
                          {h.category_theme && h.category_theme !== h.relevance ? `${h.relevance} · ${h.category_theme}` : h.relevance}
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
                      <div className="flex flex-wrap items-center gap-1.5 text-[9px]">
                        {h.news_sentiment && (
                          <span className={`px-1.5 py-0.2 rounded border ${
                            h.news_sentiment.label.includes('Positive')
                              ? 'bg-emerald-950/40 text-emerald-300 border-emerald-500/25'
                              : h.news_sentiment.label.includes('Negative')
                              ? 'bg-rose-950/40 text-rose-300 border-rose-500/25'
                              : 'bg-slate-800/70 text-slate-300 border-slate-700'
                          }`}>
                            Tone: {h.news_sentiment.label}
                          </span>
                        )}
                        {h.fundamental_impact && (
                          <span className={`px-1.5 py-0.2 rounded border ${
                            h.fundamental_impact.level === 'Direct Fundamental'
                              ? 'bg-sky-950/50 text-sky-300 border-sky-500/30'
                              : h.fundamental_impact.level === 'Macro / Indirect'
                              ? 'bg-amber-950/40 text-amber-300 border-amber-500/25'
                              : 'bg-slate-800/70 text-slate-400 border-slate-700'
                          }`}>
                            Impact: {h.fundamental_impact.level}
                          </span>
                        )}
                        {h.market_reaction && (
                          <span className="px-1.5 py-0.2 rounded border bg-[#141c2c] text-slate-300 border-[#243049]">
                            Reaction: {h.market_reaction.status === 'Price Move Cited' ? h.market_reaction.direction : 'None cited'}
                          </span>
                        )}
                      </div>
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
            <div className="text-[10px] text-slate-500 pt-1">
              {brief.executive_summary.disclaimer || 'Educational research tool, not investment advice. News sentiment is headline tone only — not an investment signal.'}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
};

export default MarketBriefCard;
