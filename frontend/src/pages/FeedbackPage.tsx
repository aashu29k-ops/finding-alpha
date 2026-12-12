import React, { useEffect, useState, useCallback } from 'react';
import {
  api,
  getApiBaseUrl,
  getDefaultApiBaseUrl,
  setApiBaseUrl,
  getHealthUrl,
  isNativeMobileApp,
} from '../services/api';
import {
  User, MessageSquarePlus, ThumbsUp, Send, Download, CheckCircle2,
  Shield, Sparkles, RefreshCw, AlertCircle, Globe, Smartphone, Wifi
} from 'lucide-react';

interface FeedbackItem {
  id: number;
  name: string;
  email?: string | null;
  category: string;
  title: string;
  message: string;
  page_context?: string | null;
  status: string;
  upvotes: number;
  created_at?: string | null;
}

const CATEGORIES = ['Feature Request', 'Bug Report', 'Data / Valuation', 'UI / UX', 'Other'];

export const FeedbackPage: React.FC = () => {
  const [items, setItems] = useState<FeedbackItem[]>([]);
  const [filterCat, setFilterCat] = useState<string>('ALL');
  const [loading, setLoading] = useState<boolean>(true);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [category, setCategory] = useState<string>('Feature Request');
  const [title, setTitle] = useState<string>('');
  const [message, setMessage] = useState<string>('');
  const [name, setName] = useState<string>('');
  const [email, setEmail] = useState<string>('');

  const [serverInput, setServerInput] = useState<string>(() => getApiBaseUrl());
  const [connStatus, setConnStatus] = useState<'idle' | 'testing' | 'online' | 'offline'>('idle');
  const [connMsg, setConnMsg] = useState<string>('');

  const loadFeedback = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getFeedback(filterCat === 'ALL' ? undefined : filterCat);
      setItems(Array.isArray(res) ? res : []);
    } catch {
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [filterCat]);

  useEffect(() => {
    loadFeedback();
  }, [loadFeedback]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!title.trim() || !message.trim()) {
      setError('Please enter both a short title and description.');
      return;
    }
    setSubmitting(true);
    try {
      await api.submitFeedback({
        category,
        title: title.trim(),
        message: message.trim(),
        name: name.trim() || 'Anonymous',
        email: email.trim() || undefined,
        page_context: '/feedback',
      });
      setTitle('');
      setMessage('');
      setToast('Thank you! Your suggestion has been recorded.');
      setTimeout(() => setToast(null), 4000);
      await loadFeedback();
    } catch (err: any) {
      setError(err?.message || 'Failed to submit suggestion.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleUpvote = async (id: number) => {
    try {
      const updated = await api.upvoteFeedback(id);
      setItems((prev) => prev.map((it) => (it.id === id ? updated : it)));
    } catch {
      // ignore
    }
  };

  const apiBase = getApiBaseUrl();
  const isNativeApk = isNativeMobileApp();

  const handleTestConnection = async () => {
    setConnStatus('testing');
    setConnMsg('');
    const t0 = performance.now();
    try {
      const res = await fetch(getHealthUrl());
      const ms = Math.round(performance.now() - t0);
      if (res.ok) {
        setConnStatus('online');
        setConnMsg(`Connected (${ms} ms) via ${getHealthUrl()}`);
      } else {
        setConnStatus('offline');
        setConnMsg(`Server responded with HTTP ${res.status}`);
      }
    } catch (err: any) {
      setConnStatus('offline');
      setConnMsg(err?.message || 'Unable to reach cloud backend');
    }
  };

  const handleSaveServerUrl = (e: React.FormEvent) => {
    e.preventDefault();
    const active = setApiBaseUrl(serverInput);
    setServerInput(active);
    setToast(`API endpoint updated to ${active}`);
    setTimeout(() => setToast(null), 4000);
    handleTestConnection();
  };

  const handleResetServerUrl = () => {
    const active = setApiBaseUrl('');
    setServerInput(active);
    setToast(`Reset to build default (${getDefaultApiBaseUrl()})`);
    setTimeout(() => setToast(null), 4000);
    handleTestConnection();
  };

  return (
    <div className="p-4 sm:p-6 space-y-6 max-w-6xl mx-auto font-mono">
      {toast && (
        <div className="fixed top-16 right-6 z-50 bg-emerald-600 text-white px-4 py-2 rounded shadow-lg text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" />
          {toast}
        </div>
      )}

      {/* Header */}
      <div className="border-b border-[#1f293d] pb-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-100 flex items-center gap-2">
            <MessageSquarePlus className="w-6 h-6 text-blue-400" />
            SUGGESTIONS, FEEDBACK &amp; CREATOR PROFILE
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Share feature ideas, report data issues, or learn more about the architect behind Finding Alpha.
          </p>
        </div>
        <a
          href={`${apiBase}/feedback/export.csv`}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-xs text-slate-200 self-start"
        >
          <Download className="w-3.5 h-3.5" /> Export Feedback CSV
        </a>
      </div>

      {/* Dedicated About the Owner Card */}
      <div className="bg-gradient-to-br from-[#121929] to-[#0d1220] border border-[#273552] rounded-xl p-5 shadow-lg">
        <div className="flex flex-col sm:flex-row sm:items-center gap-4">
          <div className="w-14 h-14 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center text-white text-xl font-black shrink-0 shadow-lg shadow-blue-500/20">
            AK
          </div>
          <div className="space-y-1.5 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30 font-bold flex items-center gap-1">
                <User className="w-3 h-3" /> ABOUT THE OWNER
              </span>
              <span className="text-[10px] px-2 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/30 flex items-center gap-1">
                <Shield className="w-3 h-3" /> Finding Alpha Platform Architect
              </span>
            </div>
            <h2 className="text-lg sm:text-xl font-bold text-white">Ashutosh Kaushik</h2>
            <p className="text-xs sm:text-sm font-sans text-slate-300 leading-relaxed max-w-3xl">
              &ldquo;Combining analytical thinking with a deep understanding of markets, risk management, and long-term financial goals to build institutional-grade fundamental research tools.&rdquo;
            </p>
          </div>
        </div>
      </div>

      {/* Two-Column Feedback Submission + Community Board */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Left: Submission Form */}
        <form
          onSubmit={handleSubmit}
          className="lg:col-span-2 bg-[#111622] border border-[#1f293d] rounded-xl p-5 space-y-4 h-fit"
        >
          <div className="flex items-center gap-2 border-b border-[#1a2233] pb-2.5">
            <Sparkles className="w-4 h-4 text-amber-400" />
            <h3 className="text-xs font-bold uppercase text-slate-200">Submit Suggestion or Issue</h3>
          </div>

          {error && (
            <div className="p-2.5 rounded bg-rose-950/30 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-[10px] text-slate-400 uppercase mb-1">Category</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full bg-[#0d1220] border border-[#243049] rounded px-3 py-2 text-xs text-slate-200 focus:outline-none focus:border-blue-500"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[10px] text-slate-400 uppercase mb-1">Title *</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Add quarterly NSE shareholding history"
              className="w-full bg-[#0d1220] border border-[#243049] rounded px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <label className="block text-[10px] text-slate-400 uppercase mb-1">Details / Proposal *</label>
            <textarea
              required
              rows={4}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Describe the feature idea, valuation enhancement, or bug reproduction steps..."
              className="w-full bg-[#0d1220] border border-[#243049] rounded px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-[10px] text-slate-400 uppercase mb-1">Your Name (Optional)</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Anonymous"
                className="w-full bg-[#0d1220] border border-[#243049] rounded px-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-[10px] text-slate-400 uppercase mb-1">Email (Optional)</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full bg-[#0d1220] border border-[#243049] rounded px-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2 rounded bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold transition-colors disabled:opacity-50"
          >
            <Send className="w-3.5 h-3.5" />
            {submitting ? 'Submitting...' : 'Submit Feedback'}
          </button>
        </form>

        {/* Right: Community Board */}
        <div className="lg:col-span-3 bg-[#111622] border border-[#1f293d] rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1a2233] pb-2.5">
            <h3 className="text-xs font-bold uppercase text-slate-200">
              Submitted Suggestions ({items.length})
            </h3>
            <div className="flex flex-wrap items-center gap-1">
              {['ALL', ...CATEGORIES].map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setFilterCat(cat)}
                  className={`px-2 py-0.5 rounded text-[10px] border transition-colors ${
                    filterCat === cat
                      ? 'bg-blue-600/20 text-blue-300 border-blue-500/40 font-bold'
                      : 'bg-[#161f30] text-slate-400 border-[#243049] hover:text-slate-200'
                  }`}
                >
                  {cat}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="py-10 text-center text-xs text-slate-400">
              <RefreshCw className="w-5 h-5 animate-spin text-blue-400 mx-auto mb-2" />
              Loading feedback log...
            </div>
          ) : items.length === 0 ? (
            <div className="py-12 text-center text-xs text-slate-500 bg-[#0d1220] border border-[#1a2233] rounded-lg">
              No suggestions submitted yet in this category. Be the first to share an idea!
            </div>
          ) : (
            <div className="space-y-2.5 max-h-[520px] overflow-y-auto pr-1">
              {items.map((it) => (
                <div
                  key={it.id}
                  className="bg-[#0d1220] border border-[#1f293d] rounded-lg p-3.5 flex items-start justify-between gap-3"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 text-[10px]">
                      <span className="px-1.5 py-0.2 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30 font-semibold">
                        {it.category}
                      </span>
                      <span className="px-1.5 py-0.2 rounded bg-emerald-500/10 text-emerald-300 border border-emerald-500/30">
                        {it.status}
                      </span>
                      <span className="text-slate-500">
                        by {it.name} · {it.created_at ? new Date(it.created_at).toLocaleDateString() : 'Today'}
                      </span>
                    </div>
                    <h4 className="text-xs font-bold text-slate-100">{it.title}</h4>
                    <p className="text-xs font-sans text-slate-300 leading-relaxed whitespace-pre-wrap">
                      {it.message}
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() => handleUpvote(it.id)}
                    className="shrink-0 flex flex-col items-center justify-center px-2.5 py-1.5 rounded bg-[#161f30] hover:bg-blue-600/20 border border-[#243049] text-slate-200 transition-colors"
                    title="Upvote suggestion"
                  >
                    <ThumbsUp className="w-3.5 h-3.5 text-blue-400 mb-0.5" />
                    <span className="text-[11px] font-bold">{it.upvotes}</span>
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Cloud Server & Mobile App Connection */}
      <div className="bg-[#111622] border border-[#1f293d] rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1a2233] pb-3">
          <div className="flex items-center gap-2">
            <Globe className="w-4 h-4 text-emerald-400" />
            <h3 className="text-xs font-bold uppercase text-slate-200">
              Cloud Server &amp; Mobile App Connection
            </h3>
          </div>
          <div className="flex items-center gap-2 text-[10px]">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30 font-semibold">
              <Smartphone className="w-3 h-3" />
              {isNativeApk ? 'Android APK' : 'Web / PWA'}
            </span>
            <span className="px-2 py-0.5 rounded bg-[#161f30] text-slate-300 border border-[#243049]">
              Active: {apiBase}
            </span>
          </div>
        </div>

        <form onSubmit={handleSaveServerUrl} className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="text"
            value={serverInput}
            onChange={(e) => setServerInput(e.target.value)}
            placeholder="https://your-finding-alpha.onrender.com"
            className="flex-1 bg-[#0d1220] border border-[#243049] rounded px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={handleTestConnection}
              disabled={connStatus === 'testing'}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-xs text-slate-200 disabled:opacity-50"
            >
              <Wifi className="w-3.5 h-3.5 text-emerald-400" />
              {connStatus === 'testing' ? 'Testing...' : 'Test Connection'}
            </button>
            <button
              type="submit"
              className="px-3 py-2 rounded bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold"
            >
              Save URL
            </button>
            <button
              type="button"
              onClick={handleResetServerUrl}
              className="px-3 py-2 rounded bg-[#161f30] hover:bg-[#1e2a42] border border-[#243049] text-xs text-slate-400 hover:text-slate-200"
            >
              Reset Default
            </button>
          </div>
        </form>

        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
          <span>
            Works on any Wi-Fi or 4G/5G network when pointed to your deployed cloud HTTPS URL (no local laptop required).
          </span>
          {connStatus !== 'idle' && (
            <span
              className={`px-2 py-0.5 rounded border font-semibold ${
                connStatus === 'online'
                  ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                  : connStatus === 'offline'
                  ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
                  : 'bg-blue-500/15 text-blue-300 border-blue-500/30'
              }`}
            >
              {connStatus === 'online' ? 'ONLINE' : connStatus === 'offline' ? 'OFFLINE' : 'CHECKING'} · {connMsg}
            </span>
          )}
        </div>
      </div>
    </div>
  );
};

export default FeedbackPage;
