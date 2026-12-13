import React, { useState } from 'react';
import { Lock, ShieldCheck, X, AlertCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export const LoginModal: React.FC = () => {
  const { loginModalOpen, closeLoginModal, login, authConfigured } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!loginModalOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      setPassword('');
    } catch (err: any) {
      setError(err?.message || 'Invalid credentials or sign-in unavailable.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#0f141e] border border-amber-500/35 rounded-xl shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3.5 bg-[#090c13] border-b border-[#1e2738]">
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 rounded bg-gradient-to-tr from-amber-500 to-orange-600 flex items-center justify-center font-bold text-slate-950 text-xs">
              <Lock className="w-3.5 h-3.5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-slate-100">Sign in to Finding Alpha Pro</h2>
              <p className="text-[10px] font-mono text-amber-400/90 uppercase">Owner Session · httpOnly Cookie Auth</p>
            </div>
          </div>
          <button
            type="button"
            onClick={closeLoginModal}
            className="p-1.5 rounded text-slate-400 hover:text-white hover:bg-[#192234]"
            aria-label="Close sign-in modal"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {!authConfigured && (
            <div className="rounded-lg bg-amber-950/40 border border-amber-500/40 p-3 text-xs text-amber-200 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <div>
                Pro authentication environment variables (<code className="font-mono">PRO_OWNER_EMAIL</code>,{' '}
                <code className="font-mono">PRO_PASSWORD_HASH</code>) are not configured on this server yet.
              </div>
            </div>
          )}

          {error && (
            <div className="rounded-lg bg-rose-950/40 border border-rose-500/40 px-3 py-2 text-xs text-rose-200 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="fa-login-email" className="block text-[11px] font-mono uppercase text-slate-400">
              Owner Email
            </label>
            <input
              id="fa-login-email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@example.com"
              className="w-full bg-[#080b11] border border-[#243049] focus:border-amber-500 rounded-lg px-3 py-2 text-sm font-mono text-slate-100 placeholder-slate-600 focus:outline-none"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="fa-login-password" className="block text-[11px] font-mono uppercase text-slate-400">
              Password
            </label>
            <input
              id="fa-login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••••••"
              className="w-full bg-[#080b11] border border-[#243049] focus:border-amber-500 rounded-lg px-3 py-2 text-sm font-mono text-slate-100 placeholder-slate-600 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 px-4 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs uppercase tracking-wider flex items-center justify-center gap-2 transition-colors disabled:opacity-50"
          >
            <ShieldCheck className="w-4 h-4" />
            {submitting ? 'Verifying Session...' : 'Sign in for Full Pro Access'}
          </button>

          <p className="text-[10px] font-mono text-slate-500 text-center">
            Public Base tier remains accessible without signing in. Pro valuation, DCF &amp; screener endpoints enforce server-side session verification.
          </p>
        </form>
      </div>
    </div>
  );
};
