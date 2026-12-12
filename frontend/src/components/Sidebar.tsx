import React, { useEffect, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Filter,
  Flame,
  Bookmark,
  Layers,
  Newspaper,
  Shield,
  History,
  MessageSquarePlus,
  Menu,
  X,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Share2,
} from 'lucide-react';
import { getSavedZoom, stepZoom, resetZoom, ZOOM_EVENT_NAME } from '../utils/zoom';
import { getPublicShareUrl, triggerNativeShare } from '../utils/share';
import { ShareModal } from './ShareModal';

const NAV_ITEMS = [
  { path: '/', label: 'Overview', icon: LayoutDashboard },
  { path: '/screener', label: 'Screener', icon: Filter },
  { path: '/buffet', label: 'Buffet Screen', icon: Shield },
  { path: '/backtest', label: 'Backtest Agent', icon: History },
  { path: '/heatmap', label: 'Heatmap', icon: Flame },
  { path: '/watchlist', label: 'Watchlists', icon: Bookmark },
  { path: '/options', label: 'Options Flow', icon: Layers },
  { path: '/news', label: 'Market Wire', icon: Newspaper },
  { path: '/feedback', label: 'Suggestions', icon: MessageSquarePlus },
];

const MOBILE_PRIMARY_PATHS = ['/', '/buffet', '/screener', '/watchlist'];

export const Sidebar: React.FC = () => {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [zoomPct, setZoomPct] = useState<number>(() => getSavedZoom());
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onZoomChange = (ev: Event) => {
      const detail = (ev as CustomEvent<number>).detail;
      if (typeof detail === 'number') setZoomPct(detail);
    };
    window.addEventListener(ZOOM_EVENT_NAME, onZoomChange);
    return () => window.removeEventListener(ZOOM_EVENT_NAME, onZoomChange);
  }, []);

  const primaryItems = NAV_ITEMS.filter((it) => MOBILE_PRIMARY_PATHS.includes(it.path));
  const secondaryItems = NAV_ITEMS.filter((it) => !MOBILE_PRIMARY_PATHS.includes(it.path));
  const isSecondaryActive = secondaryItems.some((it) => it.path === location.pathname);

  return (
    <>
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex flex-col w-56 shrink-0 border-r border-[#1f293d] bg-[#0c101a] py-4">
        <div className="px-3 mb-2 text-[10px] font-mono uppercase text-slate-500 font-semibold tracking-wider">
          TERMINAL NAVIGATION
        </div>
        <nav className="flex-1 space-y-1 px-2">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isBuffet = item.path === '/buffet';
            return (
              <NavLink
                key={item.path}
                to={item.path}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2 rounded-md text-xs font-medium transition-colors ${
                    isActive
                      ? isBuffet
                        ? 'bg-amber-600/15 text-amber-400 border border-amber-500/30'
                        : 'bg-blue-600/15 text-blue-400 border border-blue-500/30'
                      : isBuffet
                      ? 'text-amber-500/70 hover:text-amber-300 hover:bg-amber-900/10'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-[#141b2a]'
                  }`
                }
              >
                <Icon className="w-4 h-4" />
                <span>{item.label}</span>
                {isBuffet && <span className="ml-auto text-[9px] font-mono text-amber-600 bg-amber-900/30 px-1 rounded">NEW</span>}
              </NavLink>
            );
          })}
        </nav>

        {/* System & Owner Info */}
        <div className="px-4 pt-4 border-t border-[#1f293d] text-[11px] text-slate-500 font-mono space-y-1.5">
          <div className="flex items-center justify-between">
            <span>DATA ENGINE</span>
            <span className="text-emerald-400">ALPHA CORE</span>
          </div>
          <div className="flex items-center justify-between">
            <span>VERSION</span>
            <span>2.0.0</span>
          </div>
          <NavLink
            to="/feedback"
            className="block pt-1 text-[10px] text-blue-400 hover:text-blue-300 hover:underline truncate"
          >
            Built by Ashutosh Kaushik
          </NavLink>
        </div>
      </aside>

      {/* Mobile Slide-up More Drawer */}
      {drawerOpen && (
        <div className="md:hidden fixed inset-0 z-50 flex flex-col justify-end">
          <div
            className="fixed inset-0 bg-black/65 backdrop-blur-sm"
            onClick={() => setDrawerOpen(false)}
          />
          <div className="relative bg-[#0e1422] border-t border-[#26344f] rounded-t-2xl p-4 pb-6 pb-safe shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-[#1f293d] pb-3">
              <div>
                <div className="text-xs font-mono font-bold text-slate-100 uppercase tracking-wider">
                  More Terminal Tools
                </div>
                <div className="text-[10px] text-slate-400 font-mono">
                  Pinch anywhere or tap +/- below to resize screen
                </div>
              </div>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                className="p-2 rounded-lg bg-[#161f30] text-slate-300 hover:text-white"
                aria-label="Close menu"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Secondary Pages Grid */}
            <div className="grid grid-cols-2 gap-2.5">
              {secondaryItems.map((item) => {
                const Icon = item.icon;
                const active = location.pathname === item.path;
                return (
                  <button
                    key={item.path}
                    type="button"
                    onClick={() => {
                      navigate(item.path);
                      setDrawerOpen(false);
                    }}
                    className={`flex items-center gap-2.5 p-3 rounded-xl border text-left text-xs font-semibold transition-colors ${
                      active
                        ? 'bg-blue-600/20 border-blue-500/40 text-blue-300'
                        : 'bg-[#131a29] border-[#222e46] text-slate-200 hover:bg-[#192338]'
                    }`}
                  >
                    <Icon className="w-4 h-4 text-blue-400 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Mobile Display Zoom Controls */}
            <div className="bg-[#111725] border border-[#222e46] rounded-xl p-3 flex items-center justify-between gap-2">
              <div className="text-[11px] font-mono text-slate-300">
                Display Zoom <span className="text-blue-400 font-bold">({zoomPct}%)</span>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setZoomPct(stepZoom(-1))}
                  disabled={zoomPct <= 75}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#1a2336] border border-[#2a3854] text-xs text-slate-200 disabled:opacity-35"
                >
                  <ZoomOut className="w-3.5 h-3.5" /> Out
                </button>
                <button
                  type="button"
                  onClick={() => setZoomPct(stepZoom(1))}
                  disabled={zoomPct >= 150}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#1a2336] border border-[#2a3854] text-xs text-slate-200 disabled:opacity-35"
                >
                  <ZoomIn className="w-3.5 h-3.5" /> In
                </button>
                <button
                  type="button"
                  onClick={() => setZoomPct(resetZoom())}
                  className="p-1.5 rounded-lg bg-[#1a2336] border border-[#2a3854] text-slate-300"
                  title="Reset 100%"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <button
              type="button"
              onClick={async () => {
                setDrawerOpen(false);
                const status = await triggerNativeShare({
                  title: 'Finding Alpha — Equity Research Terminal',
                  text: 'Explore US & India Buffet Screener, 3-Statement DCF Valuation, Options GEX & Market Brief on Finding Alpha:',
                  url: getPublicShareUrl(),
                });
                if (status === 'unsupported') {
                  setShareOpen(true);
                }
              }}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold transition-colors"
            >
              <Share2 className="w-4 h-4" />
              Share Finding Alpha App / Page
            </button>

            <div className="flex items-center justify-between text-[10px] font-mono text-slate-500 pt-1">
              <span>ENGINE: ALPHA CORE · v2.0.0</span>
              <span>Ashutosh Kaushik</span>
            </div>
          </div>
        </div>
      )}

      {/* Clean 5-Tab Mobile Bottom Navigation Bar */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 bg-[#0c101a]/95 backdrop-blur border-t border-[#1f293d] flex items-center justify-around z-40 px-1 pt-1.5 pb-1.5 pb-safe">
        {primaryItems.map((item) => {
          const Icon = item.icon;
          const isBuffet = item.path === '/buffet';
          return (
            <NavLink
              key={item.path}
              to={item.path}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center flex-1 py-1 rounded-lg text-[10px] font-medium transition-colors ${
                  isActive
                    ? isBuffet ? 'text-amber-400' : 'text-blue-400'
                    : isBuffet ? 'text-amber-500/80' : 'text-slate-400'
                }`
              }
            >
              <Icon className="w-5 h-5 mb-0.5" />
              <span className="truncate max-w-[68px] text-center">{item.label === 'Buffet Screen' ? 'Buffet' : item.label}</span>
            </NavLink>
          );
        })}
        <button
          type="button"
          onClick={() => setDrawerOpen((v) => !v)}
          className={`flex flex-col items-center justify-center flex-1 py-1 rounded-lg text-[10px] font-medium transition-colors ${
            drawerOpen || isSecondaryActive ? 'text-blue-400' : 'text-slate-400'
          }`}
        >
          <Menu className="w-5 h-5 mb-0.5" />
          <span>More</span>
        </button>
      </nav>
      <ShareModal isOpen={shareOpen} onClose={() => setShareOpen(false)} />
    </>
  );
};
