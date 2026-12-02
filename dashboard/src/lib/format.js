/**
 * Escape HTML special characters for safe tooltip and dynamic markup rendering.
 */
export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/**
 * Convert ISO strings, YYYY-MM-DD strings, Date objects, or numeric/BigInt epochs into a Date.
 */
export function toDate(value) {
  if (value === null || value === undefined || value === '') return null;
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  if (typeof value === 'bigint' || typeof value === 'number') {
    const num = Number(value);
    if (!Number.isFinite(num)) return null;
    const ms = Math.abs(num) > 1e14 ? Math.trunc(num / 1000) : num;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  const str = String(value).trim();
  const normalized = /^\d{4}-\d{2}-\d{2}$/.test(str) ? `${str}T00:00:00Z` : str;
  const d = new Date(normalized);
  return Number.isNaN(d.getTime()) ? null : d;
}

/**
 * Format a numeric value as USD currency.
 */
export function formatCurrency(value, decimals = 2) {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '$0.00';
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(num);
}

/**
 * Format compact currency labels for chart axes ($12.4k, $1.2M).
 */
export function formatAxisCurrency(value) {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '$0';
  if (Math.abs(num) >= 1_000_000) return `$${(num / 1_000_000).toFixed(1)}M`;
  if (Math.abs(num) >= 1_000) return `$${(num / 1_000).toFixed(1)}k`;
  return `$${Math.round(num)}`;
}

/**
 * Format an integer or decimal number with US locale separators.
 */
export function formatNumber(value) {
  return new Intl.NumberFormat('en-US').format(Number(value ?? 0));
}

/**
 * Format a date/timestamp into a readable UTC date string (e.g., Jan 15, 2025).
 */
export function formatDate(value) {
  const d = toDate(value);
  if (!d) return '--';
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

/**
 * Format a date/timestamp into a compact month-day label (e.g., Jan 15).
 */
export function formatDateShort(value) {
  const d = toDate(value);
  if (!d) return '--';
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  });
}
