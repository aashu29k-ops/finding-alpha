import React from 'react';
import { Lock, Shield, ArrowRight } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

interface ProGateProps {
  featureName: string;
  description?: string;
  children: React.ReactNode;
}

export const ProGate: React.FC<ProGateProps> = ({ featureName, description, children }) => {
  const { isPro, authLoading, openLoginModal } = useAuth();
  const navigate = useNavigate();

  if (authLoading) {
    return (
      <div className="p-8 max-w-3xl mx-auto text-center font-mono text-xs text-slate-400">
        Verifying session tier...
      </div>
    );
  }

  if (isPro) {
    return <>{children}</>;
  }

  return (
    <div className="p-4 sm:p-8 max-w-2xl mx-auto">
      <div className="bg-[#0f141e] border border-amber-500/35 rounded-xl p-6 space-y-4 shadow-xl">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-lg bg-amber-500/15 border border-amber-500/35 flex items-center justify-center shrink-0">
            <Lock className="w-5 h-5 text-amber-400" />
          </div>
          <div className="min-w-0">
            <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-[#161f30] border border-[#243049] text-[10px] font-mono text-amber-300 uppercase mb-1.5">
              Base Tier · Public Preview Active
            </div>
            <h1 className="text-lg sm:text-xl font-bold text-slate-100">
              {featureName} requires Pro Access
            </h1>
            <p className="text-xs text-slate-400 mt-1 leading-relaxed">
              {description ||
                'Full equity screeners, Buffett-style quality layers, heuristic moat analytics, 3-statement DCF models, backtesting, options GEX, and watchlists are protected in Pro tier.'}
            </p>
          </div>
        </div>

        <div className="bg-[#080b11] border border-[#1e2738] rounded-lg p-3.5 text-xs font-mono text-slate-400 space-y-1">
          <div className="text-slate-200 font-semibold">Included in Public Base Tier:</div>
          <div>• Market benchmarks &amp; sector rotation overview</div>
          <div>• Sample 5-ticker live price preview (ticker, name, price, daily change)</div>
          <div>• Basic ticker search, price charts &amp; public news wire</div>
        </div>

        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            type="button"
            onClick={openLoginModal}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs transition-colors"
          >
            <Shield className="w-4 h-4" />
            Sign in for full access
          </button>
          <button
            type="button"
            onClick={() => navigate('/')}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#141b28] hover:bg-[#1c2638] border border-[#26334a] text-slate-300 text-xs font-mono transition-colors"
          >
            Back to Base Overview
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
};
