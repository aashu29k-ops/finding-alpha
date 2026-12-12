import React from 'react';
import { DataFreshness } from '../types';

interface Props {
  status?: DataFreshness | string;
  timestamp?: string;
  className?: string;
}

export const StatusBadge: React.FC<Props> = ({ status = 'DELAYED', timestamp, className = '' }) => {
  let badgeColor = 'bg-amber-500/10 text-amber-400 border-amber-500/20';
  let dotColor = 'bg-amber-400';
  let label = 'DELAYED ~15M';

  if (status === 'LIVE') {
    badgeColor = 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20';
    dotColor = 'bg-emerald-400 animate-pulse';
    label = 'LIVE';
  } else if (status === 'EOD') {
    badgeColor = 'bg-blue-500/10 text-blue-400 border-blue-500/20';
    dotColor = 'bg-blue-400';
    label = 'EOD';
  }

  const formattedTime = timestamp
    ? new Date(timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : null;

  return (
    <div className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[10px] font-mono font-medium border ${badgeColor} ${className}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${dotColor}`} />
      <span>{label}</span>
      {formattedTime && <span className="opacity-60 text-[9px] border-l border-slate-700 pl-1.5 ml-0.5">{formattedTime}</span>}
    </div>
  );
};
