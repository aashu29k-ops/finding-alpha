import React, { useEffect, useState } from 'react';
import {
  Share2,
  X,
  Copy,
  Check,
  MessageCircle,
  Send,
  Mail,
  Globe,
  Smartphone,
} from 'lucide-react';
import {
  copyToClipboard,
  getPublicOrigin,
  getPublicShareUrl,
  supportsNativeShare,
  triggerNativeShare,
} from '../utils/share';

interface ShareModalProps {
  isOpen: boolean;
  onClose: () => void;
  title?: string;
  text?: string;
  path?: string;
}

export const ShareModal: React.FC<ShareModalProps> = ({
  isOpen,
  onClose,
  title,
  text,
  path,
}) => {
  const [mode, setMode] = useState<'page' | 'app'>('page');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setCopied(false);
      setMode('page');
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const pageUrl = getPublicShareUrl(path);
  const appUrl = getPublicOrigin();
  const activeUrl = mode === 'page' ? pageUrl : appUrl;
  const activeTitle =
    mode === 'page' && title
      ? title
      : 'Finding Alpha — US & India Equity Research Terminal';
  const activeText =
    mode === 'page' && text
      ? text
      : 'Check out Finding Alpha: US & India Buffett-style quality screen, 3-Statement DCF Intrinsic Value, Options GEX & Market Brief.';

  const fullMessage = `${activeText}\n${activeUrl}`;
  const nativeAvailable = supportsNativeShare();

  const handleCopy = async () => {
    const ok = await copyToClipboard(activeUrl);
    if (ok) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    }
  };

  const handleNative = async () => {
    const status = await triggerNativeShare({
      title: activeTitle,
      text: activeText,
      url: activeUrl,
    });
    if (status === 'native') {
      onClose();
    }
  };

  const whatsappUrl = `https://wa.me/?text=${encodeURIComponent(fullMessage)}`;
  const telegramUrl = `https://t.me/share/url?url=${encodeURIComponent(activeUrl)}&text=${encodeURIComponent(activeText)}`;
  const twitterUrl = `https://twitter.com/intent/tweet?text=${encodeURIComponent(activeText)}&url=${encodeURIComponent(activeUrl)}`;
  const emailUrl = `mailto:?subject=${encodeURIComponent(activeTitle)}&body=${encodeURIComponent(fullMessage)}`;

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div
        className="fixed inset-0 bg-black/70 backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="relative w-full sm:max-w-md bg-[#0e1422] border border-[#26344f] rounded-t-2xl sm:rounded-xl p-5 pb-6 pb-safe shadow-2xl space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#1f293d] pb-3">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-lg bg-blue-600/20 border border-blue-500/30 flex items-center justify-center">
              <Share2 className="w-4 h-4 text-blue-400" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-100">Share Finding Alpha</h3>
              <p className="text-[10px] font-mono text-slate-400">
                Share research links or the live app
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg bg-[#161f30] text-slate-400 hover:text-white"
            aria-label="Close share dialog"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Toggle Page vs Whole App */}
        <div className="grid grid-cols-2 gap-1.5 bg-[#090d16] p-1 rounded-lg border border-[#1f293d] text-xs font-mono">
          <button
            type="button"
            onClick={() => setMode('page')}
            className={`py-1.5 rounded-md font-semibold transition-colors ${
              mode === 'page'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            This Page
          </button>
          <button
            type="button"
            onClick={() => setMode('app')}
            className={`py-1.5 rounded-md font-semibold transition-colors ${
              mode === 'app'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Finding Alpha App
          </button>
        </div>

        {/* URL Box + Copy */}
        <div className="space-y-1.5">
          <div className="text-[10px] font-mono text-slate-400 uppercase">Shareable Cloud Link</div>
          <div className="flex items-center gap-2 bg-[#090d16] border border-[#243049] rounded-lg p-1.5 pl-3">
            <Globe className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
            <input
              type="text"
              readOnly
              value={activeUrl}
              onFocus={(e) => e.currentTarget.select()}
              className="flex-1 bg-transparent text-xs font-mono text-slate-200 focus:outline-none min-w-0"
            />
            <button
              type="button"
              onClick={handleCopy}
              className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-mono font-bold transition-colors shrink-0 ${
                copied
                  ? 'bg-emerald-600 text-white'
                  : 'bg-[#1a253b] hover:bg-[#233252] text-blue-300 border border-blue-500/30'
              }`}
            >
              {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
        </div>

        {/* Native OS Share Button (Android APK / Mobile Browsers) */}
        {nativeAvailable && (
          <button
            type="button"
            onClick={handleNative}
            className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs font-bold shadow-lg shadow-blue-600/20"
          >
            <Smartphone className="w-4 h-4" />
            Share via Phone Apps (WhatsApp, Gmail, More)
          </button>
        )}

        {/* Quick App Links */}
        <div className="grid grid-cols-4 gap-2 pt-1">
          <a
            href={whatsappUrl}
            target="_blank"
            rel="noreferrer"
            className="flex flex-col items-center justify-center gap-1 py-2.5 rounded-lg bg-[#131a29] hover:bg-emerald-950/50 border border-[#222e46] hover:border-emerald-500/40 text-[10px] font-mono text-emerald-300 transition-colors"
          >
            <MessageCircle className="w-4 h-4" />
            WhatsApp
          </a>
          <a
            href={telegramUrl}
            target="_blank"
            rel="noreferrer"
            className="flex flex-col items-center justify-center gap-1 py-2.5 rounded-lg bg-[#131a29] hover:bg-sky-950/50 border border-[#222e46] hover:border-sky-500/40 text-[10px] font-mono text-sky-300 transition-colors"
          >
            <Send className="w-4 h-4" />
            Telegram
          </a>
          <a
            href={twitterUrl}
            target="_blank"
            rel="noreferrer"
            className="flex flex-col items-center justify-center gap-1 py-2.5 rounded-lg bg-[#131a29] hover:bg-blue-950/50 border border-[#222e46] hover:border-blue-500/40 text-[10px] font-mono text-slate-200 transition-colors"
          >
            <Share2 className="w-4 h-4" />
            X / Post
          </a>
          <a
            href={emailUrl}
            className="flex flex-col items-center justify-center gap-1 py-2.5 rounded-lg bg-[#131a29] hover:bg-amber-950/50 border border-[#222e46] hover:border-amber-500/40 text-[10px] font-mono text-amber-300 transition-colors"
          >
            <Mail className="w-4 h-4" />
            Email
          </a>
        </div>
      </div>
    </div>
  );
};
