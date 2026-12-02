const DEFAULT_CHART_COLORS = {
  primary: '#38bdf8',
  primarySoft: 'rgba(56, 189, 248, 0.12)',
  text: '#f4f4f5',
  muted: '#b4b4bb',
  faint: '#8e8e96',
  line: '#27272b',
  surface: '#141416',
  surfaceHover: '#1d1d21',
  up: '#3fc07a',
  down: '#e5566f',
  warn: '#d99b26',
  warnSoft: '#271f12',
  bg: '#0c0c0e',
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
