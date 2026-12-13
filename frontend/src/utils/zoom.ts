export const ZOOM_LEVELS = [75, 85, 95, 100, 110, 125, 140, 150] as const;
const ZOOM_STORAGE_KEY = 'finding_alpha_zoom_pct';
export const ZOOM_EVENT_NAME = 'finding-alpha-zoom-change';

export function isMobileViewport(): boolean {
  try {
    return window.matchMedia('(max-width: 767px)').matches;
  } catch {
    return false;
  }
}

export function getSavedZoom(): number {
  try {
    const raw = window.localStorage.getItem(ZOOM_STORAGE_KEY);
    const parsed = raw ? Number(raw) : 100;
    if (Number.isFinite(parsed) && parsed >= 70 && parsed <= 160) {
      return parsed;
    }
  } catch {
    // ignore storage errors
  }
  return 100;
}

export function applyZoom(pct: number): number {
  const clamped = Math.max(75, Math.min(150, Math.round(pct)));
  try {
    const effective = isMobileViewport() ? 100 : clamped;
    document.documentElement.style.fontSize = `${(effective / 100) * 16}px`;
    window.localStorage.setItem(ZOOM_STORAGE_KEY, String(clamped));
    window.dispatchEvent(new CustomEvent(ZOOM_EVENT_NAME, { detail: clamped }));
  } catch {
    // ignore DOM/storage errors
  }
  return clamped;
}

export function initResponsiveZoom(): void {
  const sync = () => {
    try {
      const effective = isMobileViewport() ? 100 : getSavedZoom();
      document.documentElement.style.fontSize = `${(effective / 100) * 16}px`;
    } catch {
      // ignore DOM errors
    }
  };
  sync();
  try {
    const mq = window.matchMedia('(min-width: 768px)');
    if (typeof mq.addEventListener === 'function') {
      mq.addEventListener('change', sync);
    }
  } catch {
    // ignore matchMedia errors
  }
}

export function stepZoom(delta: -1 | 1): number {
  const cur = getSavedZoom();
  if (delta > 0) {
    const next = ZOOM_LEVELS.find((lvl) => lvl > cur);
    return applyZoom(next ?? ZOOM_LEVELS[ZOOM_LEVELS.length - 1]);
  }
  const prev = [...ZOOM_LEVELS].reverse().find((lvl) => lvl < cur);
  return applyZoom(prev ?? ZOOM_LEVELS[0]);
}

export function resetZoom(): number {
  return applyZoom(100);
}
