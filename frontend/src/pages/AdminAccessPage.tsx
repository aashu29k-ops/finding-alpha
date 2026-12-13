import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Check,
  Copy,
  Download,
  KeyRound,
  Lock,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UserCheck,
  UserPlus,
  UserX,
  Users,
} from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';

interface InvitedUser {
  id: number;
  email: string;
  name?: string | null;
  role: string;
  is_active: boolean;
  is_expired: boolean;
  status: 'ACTIVE' | 'REVOKED' | 'EXPIRED';
  expires_at?: string | null;
  notes?: string | null;
  created_at?: string | null;
  last_login_at?: string | null;
  last_seen_at?: string | null;
  last_ip?: string | null;
  login_count: number;
}

interface RecentActor {
  email: string;
  role: string;
  tier: string;
  ip_address: string;
  device_label: string;
  last_seen?: string | null;
  last_path: string;
  last_event_type: string;
  events_24h: number;
}

interface AccessEvent {
  id: number;
  timestamp: string;
  event_type: string;
  email: string;
  role: string;
  tier: string;
  ip_address: string;
  device_label: string;
  method: string;
  path: string;
  status_code?: number | null;
  detail: string;
}

function generateStrongPassword(len = 14): string {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%';
  const arr = new Uint32Array(len);
  window.crypto.getRandomValues(arr);
  return Array.from(arr, (n) => chars[n % chars.length]).join('');
}

function fmtRelative(iso?: string | null): string {
  if (!iso) return 'Never';
  const dt = new Date(iso);
  if (isNaN(dt.getTime())) return iso;
  const diffSec = Math.max(0, Math.floor((Date.now() - dt.getTime()) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return dt.toLocaleString();
}

export const AdminAccessPage: React.FC = () => {
  const { isOwner, openLoginModal } = useAuth();
  const [activeTab, setActiveTab] = useState<'activity' | 'users'>('activity');

  const [activityData, setActivityData] = useState<any>(null);
  const [usersData, setUsersData] = useState<{ owner?: any; users: InvitedUser[] }>({ users: [] });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Activity filters
  const [eventFilter, setEventFilter] = useState<string>('ALL');
  const [actorFilter, setActorFilter] = useState<string>('ALL');
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [autoRefresh, setAutoRefresh] = useState<boolean>(true);

  // Invite / Create user form state
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteName, setInviteName] = useState('');
  const [invitePassword, setInvitePassword] = useState(() => generateStrongPassword());
  const [inviteExpiryDays, setInviteExpiryDays] = useState<string>('');
  const [inviteNotes, setInviteNotes] = useState('');
  const [submittingInvite, setSubmittingInvite] = useState(false);
  const [createdCredentials, setCreatedCredentials] = useState<{ email: string; password: string } | null>(null);
  const [copiedCreds, setCopiedCreds] = useState(false);

  // Password reset prompt state
  const [resetUserId, setResetUserId] = useState<number | null>(null);
  const [resetPasswordVal, setResetPasswordVal] = useState('');

  const loadAll = useCallback(async () => {
    if (!isOwner) return;
    setLoading(true);
    setError(null);
    try {
      const [act, usr] = await Promise.all([
        api.getAdminActivity({
          event_type: eventFilter,
          actor: actorFilter,
          search: searchTerm.trim(),
          limit: 150,
        }),
        api.getAdminUsers(),
      ]);
      setActivityData(act);
      setUsersData(usr);
    } catch (err: any) {
      setError(err?.message || 'Unable to load owner activity & user data.');
    } finally {
      setLoading(false);
    }
  }, [isOwner, eventFilter, actorFilter, searchTerm]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!isOwner || !autoRefresh) return;
    const id = window.setInterval(loadAll, 20000);
    return () => window.clearInterval(id);
  }, [isOwner, autoRefresh, loadAll]);

  if (!isOwner) {
    return (
      <div className="p-4 sm:p-8 max-w-xl mx-auto">
        <div className="bg-[#0f141e] border border-amber-500/35 rounded-xl p-6 space-y-4">
          <div className="flex items-center gap-3">
            <Lock className="w-6 h-6 text-amber-400 shrink-0" />
            <div>
              <h1 className="text-lg font-bold text-slate-100">Owner Access Only</h1>
              <p className="text-xs text-slate-400">
                User access management and visitor audit logs are restricted to the primary dashboard owner.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={openLoginModal}
            className="px-4 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs"
          >
            Sign in as Owner
          </button>
        </div>
      </div>
    );
  }

  const handleGrantAccess = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmittingInvite(true);
    try {
      const created = await api.createAdminUser({
        email: inviteEmail.trim(),
        name: inviteName.trim() || undefined,
        password: invitePassword,
        expires_in_days: inviteExpiryDays ? Number(inviteExpiryDays) : undefined,
        notes: inviteNotes.trim() || undefined,
      });
      setCreatedCredentials({ email: created.email, password: invitePassword });
      setCopiedCreds(false);
      setInviteEmail('');
      setInviteName('');
      setInvitePassword(generateStrongPassword());
      setInviteExpiryDays('');
      setInviteNotes('');
      await loadAll();
    } catch (err: any) {
      setError(err?.message || 'Failed to grant Pro access');
    } finally {
      setSubmittingInvite(false);
    }
  };

  const handleToggleActive = async (u: InvitedUser) => {
    setError(null);
    try {
      await api.updateAdminUser(u.id, { is_active: !u.is_active });
      await loadAll();
    } catch (err: any) {
      setError(err?.message || 'Failed to update user status');
    }
  };

  const handleSaveResetPassword = async (userId: number) => {
    if (resetPasswordVal.trim().length < 6) {
      setError('New password must be at least 6 characters.');
      return;
    }
    setError(null);
    try {
      const updated = await api.updateAdminUser(userId, { new_password: resetPasswordVal.trim() });
      setCreatedCredentials({ email: updated.email, password: resetPasswordVal.trim() });
      setResetUserId(null);
      setResetPasswordVal('');
      await loadAll();
    } catch (err: any) {
      setError(err?.message || 'Password reset failed');
    }
  };

  const handleDeleteUser = async (u: InvitedUser) => {
    if (!window.confirm(`Permanently remove ${u.email} from authorized Pro users?`)) return;
    setError(null);
    try {
      await api.deleteAdminUser(u.id);
      await loadAll();
    } catch (err: any) {
      setError(err?.message || 'Failed to remove user');
    }
  };

  const copyShareCreds = async () => {
    if (!createdCredentials) return;
    const text = `Finding Alpha Pro Access\nURL: ${window.location.origin}\nEmail: ${createdCredentials.email}\nPassword: ${createdCredentials.password}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopiedCreds(true);
      window.setTimeout(() => setCopiedCreds(false), 2500);
    } catch {
      // ignore clipboard restrictions
    }
  };

  const summary = activityData?.summary || {};
  const recentActors: RecentActor[] = activityData?.recent_actors || [];
  const events: AccessEvent[] = activityData?.events || [];

  return (
    <div className="p-3.5 sm:p-6 space-y-5 max-w-[1600px] mx-auto overflow-x-clip">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-[#1e2738] pb-4">
        <div className="min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold text-slate-100 flex items-center gap-2">
            <ShieldCheck className="w-6 h-6 text-amber-400 shrink-0" />
            <span>Owner Access Control &amp; Visitor Activity Monitor</span>
          </h1>
          <p className="text-xs font-mono text-slate-400 mt-1">
            Grant or revoke Pro credentials, track signed-in members &amp; public visitors, and inspect IP/device access logs
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <label className="inline-flex items-center gap-1.5 text-xs font-mono text-slate-300 bg-[#0f141e] border border-[#1e2738] px-2.5 py-1.5 rounded cursor-pointer">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
              className="rounded border-slate-600 bg-[#080b11] text-amber-500"
            />
            Auto 20s
          </label>
          <button
            type="button"
            onClick={loadAll}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#141b28] hover:bg-[#1b2436] border border-[#26334a] text-xs font-mono text-slate-200 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-amber-400' : ''}`} />
            Refresh
          </button>
          <a
            href={api.getAdminActivityExportUrl()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#141b28] hover:bg-[#1b2436] border border-[#26334a] text-xs font-mono text-amber-300"
          >
            <Download className="w-3.5 h-3.5" />
            Export Logs CSV
          </a>
        </div>
      </div>

      {/* 4 Live KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5 font-mono min-w-0">
        <div className="bg-[#0f141e] border border-[#1e2738] rounded-lg p-4 min-w-0">
          <div className="text-[10px] font-sans uppercase text-slate-400 truncate">Active Now (15m)</div>
          <div className="text-2xl font-bold text-emerald-400 mt-1 tabular-nums">{summary.active_now_15m ?? 0}</div>
          <div className="text-[10px] text-slate-500 mt-0.5 truncate">Distinct users / IPs</div>
        </div>
        <div className="bg-[#0f141e] border border-[#1e2738] rounded-lg p-4 min-w-0">
          <div className="text-[10px] font-sans uppercase text-slate-400 truncate">Signed-In Users (24h)</div>
          <div className="text-2xl font-bold text-amber-300 mt-1 tabular-nums">{summary.signed_in_24h ?? 0}</div>
          <div className="text-[10px] text-slate-500 mt-0.5 truncate">{summary.active_members_count ?? 0} invited members active</div>
        </div>
        <div className="bg-[#0f141e] border border-[#1e2738] rounded-lg p-4 min-w-0">
          <div className="text-[10px] font-sans uppercase text-slate-400 truncate">Unique IPs (24h)</div>
          <div className="text-2xl font-bold text-sky-400 mt-1 tabular-nums">{summary.unique_ips_24h ?? 0}</div>
          <div className="text-[10px] text-slate-500 mt-0.5 truncate">{summary.total_events_24h ?? 0} total events logged</div>
        </div>
        <div className="bg-[#0f141e] border border-[#1e2738] rounded-lg p-4 min-w-0">
          <div className="text-[10px] font-sans uppercase text-slate-400 truncate">Failed Logins (24h)</div>
          <div className={`text-2xl font-bold mt-1 tabular-nums ${(summary.failed_logins_24h ?? 0) > 0 ? 'text-rose-400' : 'text-slate-200'}`}>
            {summary.failed_logins_24h ?? 0}
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5 truncate">Rate limited after 10 fails</div>
        </div>
      </div>

      {/* Section Tabs */}
      <div className="flex items-center gap-2 border-b border-[#1e2738] pb-2 font-mono text-xs">
        <button
          type="button"
          onClick={() => setActiveTab('activity')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md border font-semibold transition-colors ${
            activeTab === 'activity'
              ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
              : 'bg-[#0f141e] text-slate-400 border-[#1e2738] hover:text-slate-200'
          }`}
        >
          <Activity className="w-4 h-4" />
          Who Is Accessing ({recentActors.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('users')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md border font-semibold transition-colors ${
            activeTab === 'users'
              ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
              : 'bg-[#0f141e] text-slate-400 border-[#1e2738] hover:text-slate-200'
          }`}
        >
          <Users className="w-4 h-4" />
          Grant &amp; Manage Access ({usersData.users.length})
        </button>
      </div>

      {error && (
        <div className="bg-rose-950/35 border border-rose-500/40 rounded-lg px-4 py-2.5 text-xs font-mono text-rose-200">
          {error}
        </div>
      )}

      {activeTab === 'activity' ? (
        <div className="space-y-5">
          {/* Active & Recent Visitors / Users Summary */}
          <div className="bg-[#0f141e] border border-[#1e2738] rounded-lg overflow-hidden">
            <div className="px-4 py-2.5 bg-[#090c13] border-b border-[#1e2738] flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xs font-bold uppercase tracking-wider text-amber-400">
                Recent Visitors &amp; Signed-In Users (Last 24 Hours)
              </h2>
              <span className="text-[10px] font-mono text-slate-500">
                Grouped by email + IP address
              </span>
            </div>

            {/* Mobile Stacked Cards */}
            <div className="md:hidden divide-y divide-[#1a2233] font-mono text-xs">
              {recentActors.length === 0 ? (
                <div className="p-6 text-center text-slate-500">No recorded visitors yet in the last 24h.</div>
              ) : (
                recentActors.map((a, idx) => (
                  <div key={`${a.email}-${a.ip_address}-${idx}`} className="p-3.5 space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="font-bold text-slate-100 truncate" title={a.email}>
                          {a.email === 'anonymous' ? 'Public Visitor (Base)' : a.email}
                        </div>
                        <div className="text-[10px] text-slate-400">{a.ip_address} · {a.device_label}</div>
                      </div>
                      <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border shrink-0 ${
                        a.role === 'owner'
                          ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                          : a.role === 'member'
                          ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
                          : 'bg-slate-800 text-slate-300 border-slate-600'
                      }`}>
                        {a.role.toUpperCase()}
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[10px] text-slate-400 pt-1 border-t border-[#161f30]">
                      <span className="truncate" title={a.last_path}>Last: {a.last_path}</span>
                      <span className="shrink-0 tabular-nums">{fmtRelative(a.last_seen)} · {a.events_24h} hits</span>
                    </div>
                  </div>
                ))
              )}
            </div>

            {/* Desktop Table */}
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left text-xs font-mono tabular-nums">
                <thead className="bg-[#090c13] border-b border-[#1e2738] text-[10px] font-sans text-slate-400 uppercase">
                  <tr>
                    <th className="py-2 px-3 text-left whitespace-nowrap">User / Visitor</th>
                    <th className="py-2 px-3 text-center whitespace-nowrap">Role / Tier</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">IP Address</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Device / Browser</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Last Route</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">24h Hits</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">Last Seen</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1a2233]">
                  {recentActors.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-slate-500">
                        No visitors recorded yet in the last 24 hours.
                      </td>
                    </tr>
                  ) : (
                    recentActors.map((a, idx) => (
                      <tr key={`${a.email}-${a.ip_address}-${idx}`} className="hover:bg-[#141b2b]">
                        <td className="py-2 px-3 font-sans text-slate-100 max-w-[220px] truncate" title={a.email}>
                          {a.email === 'anonymous' ? (
                            <span className="text-slate-400">Public Visitor (Not Signed In)</span>
                          ) : (
                            <span className="font-semibold text-amber-200">{a.email}</span>
                          )}
                        </td>
                        <td className="py-2 px-3 text-center whitespace-nowrap">
                          <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                            a.role === 'owner'
                              ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                              : a.role === 'member'
                              ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
                              : 'bg-slate-800 text-slate-300 border-slate-600'
                          }`}>
                            {a.role.toUpperCase()}
                          </span>
                        </td>
                        <td className="py-2 px-3 text-slate-300 whitespace-nowrap">{a.ip_address}</td>
                        <td className="py-2 px-3 font-sans text-slate-400 max-w-[180px] truncate" title={a.device_label}>
                          {a.device_label}
                        </td>
                        <td className="py-2 px-3 text-sky-300 max-w-[240px] truncate" title={a.last_path}>
                          {a.last_path}
                        </td>
                        <td className="py-2 px-3 text-right text-slate-200 whitespace-nowrap">{a.events_24h}</td>
                        <td className="py-2 px-3 text-right text-slate-400 whitespace-nowrap">{fmtRelative(a.last_seen)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Audit Event Stream */}
          <div className="bg-[#0f141e] border border-[#1e2738] rounded-lg overflow-hidden">
            <div className="px-4 py-3 bg-[#090c13] border-b border-[#1e2738] flex flex-wrap items-center justify-between gap-2.5">
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Detailed Access &amp; Security Audit Log ({events.length})
              </h2>
              <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Search email, IP, path..."
                  className="bg-[#080b11] border border-[#243049] rounded px-2.5 py-1 text-xs text-slate-200 placeholder-slate-500 w-44 focus:outline-none focus:border-amber-500"
                />
                <select
                  value={eventFilter}
                  onChange={(e) => setEventFilter(e.target.value)}
                  className="bg-[#080b11] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
                >
                  <option value="ALL">All Events</option>
                  <option value="login_success">Successful Logins</option>
                  <option value="login_failed">Failed Logins</option>
                  <option value="page_view">Page Views</option>
                  <option value="api_access">API Requests</option>
                  <option value="admin_action">Admin Actions</option>
                  <option value="logout">Logouts</option>
                </select>
                <select
                  value={actorFilter}
                  onChange={(e) => setActorFilter(e.target.value)}
                  className="bg-[#080b11] border border-[#243049] rounded px-2 py-1 text-xs text-slate-200"
                >
                  <option value="ALL">All Actors</option>
                  <option value="signed_in">Signed-In Users Only</option>
                  <option value="anonymous">Anonymous Visitors Only</option>
                </select>
              </div>
            </div>

            <div className="hidden md:block overflow-x-auto max-h-[460px]">
              <table className="w-full text-left text-[11px] font-mono tabular-nums">
                <thead className="bg-[#090c13] border-b border-[#1e2738] text-[10px] font-sans text-slate-400 uppercase sticky top-0">
                  <tr>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Time</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Event</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Email / Actor</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">IP</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Device</th>
                    <th className="py-2 px-3 text-left whitespace-nowrap">Route / Action</th>
                    <th className="py-2 px-3 text-right whitespace-nowrap">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1a2233]">
                  {events.map((ev) => (
                    <tr key={ev.id} className="hover:bg-[#141b2b]">
                      <td className="py-1.5 px-3 text-slate-400 whitespace-nowrap" title={ev.timestamp}>
                        {fmtRelative(ev.timestamp)}
                      </td>
                      <td className="py-1.5 px-3 whitespace-nowrap">
                        <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                          ev.event_type === 'login_failed' || (ev.status_code && ev.status_code >= 400)
                            ? 'bg-rose-950/60 text-rose-300 border-rose-500/40'
                            : ev.event_type === 'login_success' || ev.event_type === 'admin_action'
                            ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                            : 'bg-[#161f30] text-slate-300 border-[#243049]'
                        }`}>
                          {ev.event_type}
                        </span>
                      </td>
                      <td className="py-1.5 px-3 font-sans text-slate-200 max-w-[190px] truncate" title={ev.email}>
                        {ev.email}
                      </td>
                      <td className="py-1.5 px-3 text-slate-400 whitespace-nowrap">{ev.ip_address}</td>
                      <td className="py-1.5 px-3 font-sans text-slate-400 max-w-[150px] truncate" title={ev.device_label}>
                        {ev.device_label}
                      </td>
                      <td className="py-1.5 px-3 text-sky-300 max-w-[260px] truncate" title={`${ev.path} — ${ev.detail}`}>
                        {ev.method} {ev.path}
                      </td>
                      <td className={`py-1.5 px-3 text-right whitespace-nowrap ${
                        (ev.status_code ?? 200) >= 400 ? 'text-rose-400 font-bold' : 'text-emerald-400'
                      }`}>
                        {ev.status_code ?? '--'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile Event List */}
            <div className="md:hidden divide-y divide-[#1a2233] font-mono text-xs max-h-[460px] overflow-y-auto">
              {events.map((ev) => (
                <div key={ev.id} className="p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                      ev.event_type === 'login_failed' || (ev.status_code && ev.status_code >= 400)
                        ? 'bg-rose-950/60 text-rose-300 border-rose-500/40'
                        : 'bg-[#161f30] text-amber-300 border-[#243049]'
                    }`}>
                      {ev.event_type}
                    </span>
                    <span className="text-[10px] text-slate-400">{fmtRelative(ev.timestamp)}</span>
                  </div>
                  <div className="text-slate-200 font-semibold truncate">{ev.email} · {ev.ip_address}</div>
                  <div className="text-[10px] text-sky-300 truncate">{ev.method} {ev.path} ({ev.status_code ?? '--'})</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
          {/* Grant Pro Access Form */}
          <div className="bg-[#0f141e] border border-[#1e2738] rounded-lg p-4 space-y-4">
            <div className="flex items-center gap-2 border-b border-[#1e2738] pb-2.5">
              <UserPlus className="w-4 h-4 text-amber-400" />
              <h2 className="text-sm font-bold text-slate-100">Grant Pro Access to User</h2>
            </div>

            {createdCredentials && (
              <div className="rounded-lg bg-emerald-950/40 border border-emerald-500/40 p-3 space-y-2 text-xs font-mono">
                <div className="font-bold text-emerald-300">Access Ready — Share Credentials Safely</div>
                <div className="text-slate-200 break-all">
                  Email: <strong>{createdCredentials.email}</strong>
                  <br />
                  Password: <strong>{createdCredentials.password}</strong>
                </div>
                <button
                  type="button"
                  onClick={copyShareCreds}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-emerald-600/25 hover:bg-emerald-600/40 border border-emerald-500/40 text-emerald-200 text-[11px]"
                >
                  {copiedCreds ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                  {copiedCreds ? 'Copied!' : 'Copy Invite Details'}
                </button>
              </div>
            )}

            <form onSubmit={handleGrantAccess} className="space-y-3 text-xs">
              <div>
                <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">User Email *</label>
                <input
                  type="email"
                  required
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="colleague@example.com"
                  className="w-full bg-[#080b11] border border-[#243049] rounded px-3 py-2 text-slate-100 font-mono focus:outline-none focus:border-amber-500"
                />
              </div>
              <div>
                <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Display Name</label>
                <input
                  type="text"
                  value={inviteName}
                  onChange={(e) => setInviteName(e.target.value)}
                  placeholder="Optional name"
                  className="w-full bg-[#080b11] border border-[#243049] rounded px-3 py-2 text-slate-100 focus:outline-none focus:border-amber-500"
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="text-[10px] font-mono uppercase text-slate-400">Password *</label>
                  <button
                    type="button"
                    onClick={() => setInvitePassword(generateStrongPassword())}
                    className="text-[10px] font-mono text-amber-400 hover:underline"
                  >
                    Generate Strong
                  </button>
                </div>
                <input
                  type="text"
                  required
                  minLength={6}
                  value={invitePassword}
                  onChange={(e) => setInvitePassword(e.target.value)}
                  className="w-full bg-[#080b11] border border-[#243049] rounded px-3 py-2 text-slate-100 font-mono focus:outline-none focus:border-amber-500"
                />
              </div>
              <div>
                <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Access Expiration</label>
                <select
                  value={inviteExpiryDays}
                  onChange={(e) => setInviteExpiryDays(e.target.value)}
                  className="w-full bg-[#080b11] border border-[#243049] rounded px-3 py-2 text-slate-100 font-mono"
                >
                  <option value="">No expiration (Until revoked)</option>
                  <option value="7">7 Days</option>
                  <option value="30">30 Days</option>
                  <option value="90">90 Days</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Notes</label>
                <input
                  type="text"
                  value={inviteNotes}
                  onChange={(e) => setInviteNotes(e.target.value)}
                  placeholder="e.g. Friend / Analyst review"
                  className="w-full bg-[#080b11] border border-[#243049] rounded px-3 py-2 text-slate-100 focus:outline-none focus:border-amber-500"
                />
              </div>
              <button
                type="submit"
                disabled={submittingInvite}
                className="w-full py-2.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs uppercase tracking-wider disabled:opacity-50"
              >
                {submittingInvite ? 'Creating User...' : 'Grant Pro Access'}
              </button>
            </form>
          </div>

          {/* Authorized Users List */}
          <div className="lg:col-span-2 bg-[#0f141e] border border-[#1e2738] rounded-lg overflow-hidden">
            <div className="px-4 py-2.5 bg-[#090c13] border-b border-[#1e2738] flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Authorized Pro Accounts
              </h2>
              {usersData.owner && (
                <span className="text-[11px] font-mono text-amber-300">
                  Owner: {usersData.owner.email}
                </span>
              )}
            </div>

            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left text-xs font-mono tabular-nums">
                <thead className="bg-[#090c13] border-b border-[#1e2738] text-[10px] font-sans text-slate-400 uppercase">
                  <tr>
                    <th className="py-2.5 px-3 text-left whitespace-nowrap">User Email</th>
                    <th className="py-2.5 px-3 text-center whitespace-nowrap">Status</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">Logins</th>
                    <th className="py-2.5 px-3 text-left whitespace-nowrap">Last IP</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">Last Seen</th>
                    <th className="py-2.5 px-3 text-center whitespace-nowrap">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1a2233]">
                  {usersData.owner && (
                    <tr className="bg-amber-500/5">
                      <td className="py-2.5 px-3 font-sans">
                        <div className="font-bold text-amber-300">{usersData.owner.email}</div>
                        <div className="text-[10px] text-slate-400">Primary Owner (Env-Backed)</div>
                      </td>
                      <td className="py-2.5 px-3 text-center">
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">
                          OWNER
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-400">--</td>
                      <td className="py-2.5 px-3 text-slate-400">--</td>
                      <td className="py-2.5 px-3 text-right text-slate-400">Active</td>
                      <td className="py-2.5 px-3 text-center text-[10px] text-slate-500">Protected</td>
                    </tr>
                  )}
                  {usersData.users.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-slate-500">
                        No invited users yet. Use the form on the left to grant Pro access to someone.
                      </td>
                    </tr>
                  ) : (
                    usersData.users.map((u) => (
                      <React.Fragment key={u.id}>
                        <tr className="hover:bg-[#141b2b]">
                          <td className="py-2.5 px-3 font-sans max-w-[230px]">
                            <div className="font-semibold text-slate-100 truncate" title={u.email}>{u.email}</div>
                            <div className="text-[10px] text-slate-400 truncate" title={u.notes || u.name || ''}>
                              {u.name || 'Member'}{u.notes ? ` · ${u.notes}` : ''}
                            </div>
                          </td>
                          <td className="py-2.5 px-3 text-center whitespace-nowrap">
                            <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                              u.status === 'ACTIVE'
                                ? 'bg-emerald-950/60 text-emerald-300 border-emerald-500/40'
                                : u.status === 'REVOKED'
                                ? 'bg-rose-950/60 text-rose-300 border-rose-500/40'
                                : 'bg-amber-950/60 text-amber-300 border-amber-500/40'
                            }`}>
                              {u.status}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-right text-slate-200 whitespace-nowrap">{u.login_count}</td>
                          <td className="py-2.5 px-3 text-slate-400 whitespace-nowrap">{u.last_ip || '--'}</td>
                          <td className="py-2.5 px-3 text-right text-slate-400 whitespace-nowrap">{fmtRelative(u.last_seen_at)}</td>
                          <td className="py-2.5 px-3 text-center whitespace-nowrap">
                            <div className="inline-flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() => handleToggleActive(u)}
                                className={`inline-flex items-center gap-1 px-2 py-1 rounded border text-[10px] font-semibold ${
                                  u.is_active
                                    ? 'bg-rose-950/40 border-rose-500/40 text-rose-300 hover:bg-rose-900/50'
                                    : 'bg-emerald-950/40 border-emerald-500/40 text-emerald-300 hover:bg-emerald-900/50'
                                }`}
                                title={u.is_active ? 'Revoke access immediately' : 'Restore access'}
                              >
                                {u.is_active ? <UserX className="w-3 h-3" /> : <UserCheck className="w-3 h-3" />}
                                {u.is_active ? 'Revoke' : 'Restore'}
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setResetUserId(resetUserId === u.id ? null : u.id);
                                  setResetPasswordVal(generateStrongPassword());
                                }}
                                className="p-1.5 rounded bg-[#161f30] border border-[#243049] text-amber-300 hover:text-white"
                                title="Reset password"
                              >
                                <KeyRound className="w-3 h-3" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDeleteUser(u)}
                                className="p-1.5 rounded bg-[#161f30] border border-[#243049] text-slate-400 hover:text-rose-400"
                                title="Delete user"
                              >
                                <Trash2 className="w-3 h-3" />
                              </button>
                            </div>
                          </td>
                        </tr>
                        {resetUserId === u.id && (
                          <tr className="bg-[#0b0f17]">
                            <td colSpan={6} className="px-3 py-2.5">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-[11px] text-slate-400">New password for {u.email}:</span>
                                <input
                                  type="text"
                                  value={resetPasswordVal}
                                  onChange={(e) => setResetPasswordVal(e.target.value)}
                                  className="bg-[#080b11] border border-[#243049] rounded px-2 py-1 text-xs text-slate-100 w-56"
                                />
                                <button
                                  type="button"
                                  onClick={() => handleSaveResetPassword(u.id)}
                                  className="px-2.5 py-1 rounded bg-amber-500 text-slate-950 font-bold text-[11px]"
                                >
                                  Save &amp; Kick Existing Sessions
                                </button>
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* Mobile User Cards */}
            <div className="md:hidden divide-y divide-[#1a2233] p-2 space-y-2 font-mono text-xs">
              {usersData.users.map((u) => (
                <div key={u.id} className="p-2.5 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-bold text-slate-100 truncate">{u.email}</div>
                      <div className="text-[10px] text-slate-400">
                        {u.login_count} logins · {u.last_ip || '--'} · {fmtRelative(u.last_seen_at)}
                      </div>
                    </div>
                    <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-[#161f30] text-amber-300 border border-[#243049] shrink-0">
                      {u.status}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleToggleActive(u)}
                      className="flex-1 py-1.5 rounded bg-[#161f30] border border-[#243049] text-slate-200 text-[11px]"
                    >
                      {u.is_active ? 'Revoke Access' : 'Restore Access'}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteUser(u)}
                      className="px-3 py-1.5 rounded bg-[#161f30] border border-[#243049] text-rose-400 text-[11px]"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
