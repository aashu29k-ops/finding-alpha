import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { NewsItem } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { MarketBriefCard } from '../components/MarketBriefCard';
import { Newspaper, Search, ExternalLink, RefreshCw, Filter } from 'lucide-react';

export const NewsPage: React.FC = () => {
  const navigate = useNavigate();
  const [articles, setArticles] = useState<NewsItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedSource, setSelectedSource] = useState('ALL');
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [lastUpdated, setLastUpdated] = useState<string>('');

  const loadNews = async () => {
    setLoading(true);
    try {
      const data = await api.getGlobalNews(undefined, 150);
      setArticles(data);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadNews();
  }, []);

  const sources = ['ALL', ...Array.from(new Set(articles.map((a) => a.source).filter(Boolean)))];
  const categories = ['ALL', ...Array.from(new Set(articles.map((a) => a.category).filter(Boolean) as string[]))];

  const filteredArticles = articles.filter((a) => {
    const matchesSource = selectedSource === 'ALL' || a.source === selectedSource;
    const matchesCategory = selectedCategory === 'ALL' || a.category === selectedCategory;
    const matchesSearch =
      !searchTerm ||
      a.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (a.summary && a.summary.toLowerCase().includes(searchTerm.toLowerCase()));
    return matchesSource && matchesCategory && matchesSearch;
  });

  return (
    <div className="p-3.5 sm:p-6 space-y-6 max-w-7xl mx-auto overflow-x-clip">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <Newspaper className="w-5 h-5 text-blue-400" />
            Global Financial Wire &amp; Market Brief
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Financial RSS + Yahoo Finance feeds · Strict ticker-in-headline matching &amp; separated tone, fundamental impact, and market reaction
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status="LIVE" timestamp={lastUpdated} />
          <button
            onClick={loadNews}
            disabled={loading}
            className="flex items-center gap-1.5 text-xs font-mono bg-[#161f30] hover:bg-[#202c44] text-slate-300 px-3 py-1.5 rounded border border-[#263550] transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            REFRESH
          </button>
        </div>
      </div>

      {/* In a Nutshell Executive Market Brief (Public + Pro) */}
      <MarketBriefCard />

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 bg-[#111622] p-4 rounded-lg border border-[#1f293d]">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Filter news by keyword (e.g. Fed, Inflation, AI, Earnings)..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full bg-[#161f30] border border-[#243049] rounded-md pl-9 pr-4 py-1.5 text-xs text-slate-200 placeholder-slate-500 font-mono focus:outline-none focus:border-blue-500"
          />
        </div>

        {/* Source & Category Filters */}
        <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
          <span className="text-slate-400 text-[11px] mr-1 flex items-center gap-1">
            <Filter className="w-3 h-3" />
            FILTERS:
          </span>
          <select
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500"
          >
            {categories.map((c) => (
              <option key={c} value={c}>
                {c === 'ALL' ? 'All Categories' : c}
              </option>
            ))}
          </select>
          <select
            value={selectedSource}
            onChange={(e) => setSelectedSource(e.target.value)}
            className="bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500"
          >
            {sources.map((s) => (
              <option key={s} value={s}>
                {s === 'ALL' ? 'All Sources' : s}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Articles Feed */}
      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-24 bg-[#111622] border border-[#1f293d] rounded-lg animate-pulse" />
          ))}
        </div>
      ) : filteredArticles.length === 0 ? (
        <div className="text-center py-16 text-slate-500 font-mono text-xs bg-[#111622] rounded-lg border border-[#1f293d]">
          No news articles match your filter criteria.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {filteredArticles.map((article, idx) => (
            <div
              key={idx}
              className="bg-[#111622] hover:bg-[#141b2a] border border-[#1f293d] hover:border-blue-500/40 p-4 rounded-lg flex flex-col justify-between transition-all group min-w-0 overflow-hidden"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center justify-between gap-1.5 text-[11px] font-mono text-slate-400 mb-1.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-blue-400 font-semibold bg-blue-500/10 px-2 py-0.5 rounded border border-blue-500/20">
                      {article.source}
                    </span>
                    {article.category && (
                      <span className="px-1.5 py-0.5 rounded bg-[#161f30] text-slate-300 border border-[#243049] text-[10px]">
                        {article.category_theme && article.category_theme !== article.category
                          ? `${article.category} · ${article.category_theme}`
                          : article.category}
                      </span>
                    )}
                    {(article.ticker_tags || []).map((tk) => (
                      <button
                        key={tk}
                        type="button"
                        onClick={() => navigate(`/stock/${encodeURIComponent(tk)}`)}
                        className="px-1.5 py-0.5 rounded bg-indigo-950/60 text-indigo-300 border border-indigo-500/30 text-[10px] font-bold hover:bg-indigo-900/60"
                      >
                        {tk}
                      </button>
                    ))}
                  </div>
                  <span>{article.published ? new Date(article.published).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''}</span>
                </div>

                <a
                  href={article.url}
                  target="_blank"
                  rel="noreferrer"
                  title={article.title}
                  className="font-sans font-semibold text-slate-100 group-hover:text-blue-400 text-sm leading-snug transition-colors line-clamp-2 break-words"
                >
                  {article.title}
                </a>

                {article.summary && (
                  <p className="text-xs text-slate-400 mt-2 line-clamp-2 leading-relaxed">
                    {article.summary.replace(/<[^>]*>?/gm, '')}
                  </p>
                )}

                {(article.news_sentiment || article.fundamental_impact || article.market_reaction) && (
                  <div className="flex flex-wrap items-center gap-1.5 mt-2.5 font-mono text-[9px]">
                    {article.news_sentiment && (
                      <span className={`px-1.5 py-0.5 rounded border ${
                        article.news_sentiment.label.includes('Positive')
                          ? 'bg-emerald-950/40 text-emerald-300 border-emerald-500/25'
                          : article.news_sentiment.label.includes('Negative')
                          ? 'bg-rose-950/40 text-rose-300 border-rose-500/25'
                          : 'bg-slate-800/70 text-slate-300 border-slate-700'
                      }`}>
                        Tone: {article.news_sentiment.label}
                      </span>
                    )}
                    {article.fundamental_impact && (
                      <span className={`px-1.5 py-0.5 rounded border ${
                        article.fundamental_impact.level === 'Direct Fundamental'
                          ? 'bg-sky-950/50 text-sky-300 border-sky-500/30'
                          : article.fundamental_impact.level === 'Macro / Indirect'
                          ? 'bg-amber-950/40 text-amber-300 border-amber-500/25'
                          : 'bg-slate-800/70 text-slate-400 border-slate-700'
                      }`}>
                        Impact: {article.fundamental_impact.level}
                      </span>
                    )}
                    {article.market_reaction && (
                      <span className="px-1.5 py-0.5 rounded border bg-[#141c2c] text-slate-300 border-[#243049]">
                        Reaction: {article.market_reaction.status === 'Price Move Cited' ? article.market_reaction.direction : 'None cited'}
                      </span>
                    )}
                  </div>
                )}
              </div>

              <div className="mt-3 pt-2 border-t border-[#1a2233] flex items-center justify-between text-[10px] font-mono text-slate-500">
                <span>{article.published ? new Date(article.published).toLocaleDateString() : 'Real-time wire'}</span>
                <a
                  href={article.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-slate-400 hover:text-blue-400 flex items-center gap-1"
                >
                  Read Source <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
