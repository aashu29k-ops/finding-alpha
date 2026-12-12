import React from 'react';
import { NavLink } from 'react-router-dom';
import { 
  LayoutDashboard, 
  Filter, 
  LineChart, 
  Flame, 
  Bookmark, 
  Layers, 
  Newspaper,
  Compass,
  Shield,
  History,
  MessageSquarePlus
} from 'lucide-react';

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

export const Sidebar: React.FC = () => {
  return (
    <>
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex flex-col w-56 border-r border-[#1f293d] bg-[#0c101a] py-4">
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

      {/* Mobile Bottom Navigation Bar */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 h-16 bg-[#0c101a] border-t border-[#1f293d] flex items-center justify-around z-40 px-1 pb-safe overflow-x-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isBuffet = item.path === '/buffet';
          return (
            <NavLink
              key={item.path}
              to={item.path}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center flex-1 min-w-[52px] py-1 text-[9px] font-medium transition-colors ${
                  isActive
                    ? isBuffet ? 'text-amber-400' : 'text-blue-400'
                    : isBuffet ? 'text-amber-600/70' : 'text-slate-400'
                }`
              }
            >
              <Icon className="w-4 h-4 mb-0.5" />
              <span className="truncate max-w-[50px] text-center">{item.label}</span>
            </NavLink>
          );
        })}
      </nav>
    </>
  );
};
