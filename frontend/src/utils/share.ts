import { getApiBaseUrl } from '../services/api';

const FALLBACK_CLOUD_ORIGIN = 'https://finding-alpha.onrender.com';

export function getPublicOrigin(): string {
  const apiBase = getApiBaseUrl();
  if (apiBase.startsWith('http://') || apiBase.startsWith('https://')) {
    try {
      const parsed = new URL(apiBase);
      if (parsed.hostname !== 'localhost' && parsed.hostname !== '127.0.0.1') {
        return parsed.origin;
      }
    } catch {
      // ignore invalid URL
    }
  }
  try {
    const loc = window.location;
    if (
      (loc.protocol === 'https:' || loc.protocol === 'http:') &&
      loc.hostname !== 'localhost' &&
      loc.hostname !== '127.0.0.1'
    ) {
      return loc.origin;
    }
  } catch {
    // ignore location errors
  }
  return FALLBACK_CLOUD_ORIGIN;
}

export function getPublicShareUrl(path?: string): string {
  const origin = getPublicOrigin();
  if (path !== undefined) {
    const clean = path.startsWith('/') ? path : `/${path}`;
    return `${origin}${clean}`;
  }
  try {
    const current = `${window.location.pathname || '/'}${window.location.search || ''}`;
    return `${origin}${current.startsWith('/') ? current : `/${current}`}`;
  } catch {
    return origin;
  }
}

export function supportsNativeShare(): boolean {
  try {
    if (typeof (window as any)?.AndroidShare?.share === 'function') return true;
    if (typeof navigator !== 'undefined' && typeof navigator.share === 'function') return true;
  } catch {
    // ignore
  }
  return false;
}

export async function triggerNativeShare(payload: {
  title: string;
  text: string;
  url: string;
}): Promise<'native' | 'unsupported' | 'cancelled'> {
  try {
    const androidBridge = (window as any)?.AndroidShare;
    if (androidBridge && typeof androidBridge.share === 'function') {
      const ok = androidBridge.share(payload.title, payload.text, payload.url);
      if (ok !== false) return 'native';
    }
  } catch {
    // fall through to Web Share API
  }

  try {
    if (typeof navigator !== 'undefined' && typeof navigator.share === 'function') {
      await navigator.share({
        title: payload.title,
        text: payload.text,
        url: payload.url,
      });
      return 'native';
    }
  } catch (err: any) {
    if (err?.name === 'AbortError') return 'cancelled';
  }

  return 'unsupported';
}

export async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator?.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fallback below
  }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}
