const DEFAULT_CHART_COLORS = {
  primary: '#38bdf8',
  primarySoft: 'rgba(56, 189, 248, 0.15)',
  text: '#f8fafc',
  muted: '#cbd5e1',
  faint: '#94a3b8',
  line: '#222f3e',
  surface: '#121820',
  surfaceHover: '#1a2330',
  up: '#4ade80',
  down: '#f87171',
  warn: '#fbbf24',
  warnSoft: 'rgba(251, 191, 36, 0.16)',
  bg: '#0b0f14',
};

/**
 * Read active CSS theme custom properties for ECharts option builders.
 */
export function readChartColors() {
  if (typeof window === 'undefined') {
    return { ...DEFAULT_CHART_COLORS };
  }
  const styles = getComputedStyle(document.documentElement);
  const get = (token, fallback) => styles.getPropertyValue(token).trim() || fallback;
  return {
    primary: get('--primary', DEFAULT_CHART_COLORS.primary),
    primarySoft: get('--primary-soft', DEFAULT_CHART_COLORS.primarySoft),
    text: get('--text', DEFAULT_CHART_COLORS.text),
    muted: get('--muted', DEFAULT_CHART_COLORS.muted),
    faint: get('--faint', DEFAULT_CHART_COLORS.faint),
    line: get('--line', DEFAULT_CHART_COLORS.line),
    surface: get('--surface', DEFAULT_CHART_COLORS.surface),
    surfaceHover: get('--surface-hover', DEFAULT_CHART_COLORS.surfaceHover),
    up: get('--up', DEFAULT_CHART_COLORS.up),
    down: get('--down', DEFAULT_CHART_COLORS.down),
    warn: get('--warn', DEFAULT_CHART_COLORS.warn),
    warnSoft: get('--warn-soft', DEFAULT_CHART_COLORS.warnSoft),
    bg: get('--bg', DEFAULT_CHART_COLORS.bg),
  };
}
