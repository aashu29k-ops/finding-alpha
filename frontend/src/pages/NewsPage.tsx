import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { NewsItem } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { MarketBriefCard } from '../components/MarketBriefCard';
import { Newspaper, Search, ExternalLink, RefreshCw, Filter } from 'lucide-react';

export const NewsPage: React.FC = () => {
  const [articles, setArticles] = useState<NewsItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedSource, setSelectedSource] = useState('ALL');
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

  const filteredArticles = articles.filter((a) => {
    const matchesSource = selectedSource === 'ALL' || a.source === selectedSource;
    const matchesSearch =
      !searchTerm ||
      a.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (a.summary && a.summary.toLowerCase().includes(searchTerm.toLowerCase()));
    return matchesSource && matchesSearch;
  });

  return (
    <div className="p-4 sm:p-6 space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1f293d] pb-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white flex items-center gap-2">
            <Newspaper className="w-5 h-5 text-blue-400" />
            Global Financial Wire & Intelligence
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Aggregated institutional financial feeds across WSJ, Reuters, CNBC, MarketWatch & Bloomberg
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

      {/* In a Nutshell Executive Market Brief (Daily 24h | Weekly 7d) */}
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

        {/* Source Dropdown / Chips */}
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0 font-mono text-xs">
          <span className="text-slate-400 text-[11px] mr-1 flex items-center gap-1">
            <Filter className="w-3 h-3" />
            SOURCE:
          </span>
          <select
            value={selectedSource}
            onChange={(e) => setSelectedSource(e.target.value)}
            className="bg-[#161f30] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:border-blue-500"
          >
            {sources.map((s) => (
              <option key={s} value={s}>
                {s}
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
              className="bg-[#111622] hover:bg-[#141b2a] border border-[#1f293d] hover:border-blue-500/40 p-4 rounded-lg flex flex-col justify-between transition-all group"
            >
              <div>
                <div className="flex items-center justify-between text-[11px] font-mono text-slate-400 mb-1.5">
                  <span className="text-blue-400 font-semibold bg-blue-500/10 px-2 py-0.5 rounded border border-blue-500/20">
                    {article.source}
                  </span>
                  <span>{article.published ? new Date(article.published).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''}</span>
                </div>

                <a
                  href={article.url}
                  target="_blank"
                  rel="noreferrer"
                  className="font-semibold text-slate-100 group-hover:text-blue-400 text-sm leading-snug transition-colors line-clamp-2"
                >
                  {article.title}
                </a>

                {article.summary && (
                  <p className="text-xs text-slate-400 mt-2 line-clamp-2 leading-relaxed">
                    {article.summary.replace(/<[^>]*>?/gm, '')}
                  </p>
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
