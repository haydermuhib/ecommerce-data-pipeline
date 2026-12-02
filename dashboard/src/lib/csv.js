/**
 * Escape a single CSV cell per RFC 4180 with formula-injection protection.
 */
function escapeCsvCell(value) {
  if (value === null || value === undefined) return '';
  let str = String(value);
  if (/^\s*[=+\-@\t\r]/.test(str) && !/^\s*-\d+(\.\d+)?$/.test(str)) {
    str = `'${str}`;
  }
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function sanitizeFilename(filename) {
  const cleaned = String(filename || 'export.csv')
    .replace(/[\\/:*?"<>|\x00-\x1f]/g, '_')
    .trim();
  if (!cleaned) return 'export.csv';
  return cleaned.toLowerCase().endsWith('.csv') ? cleaned : `${cleaned}.csv`;
}

/**
 * Trigger a browser CSV download from column definitions and row objects.
 */
export function downloadCsv(filename, columns, rows) {
  const headerLine = columns.map((col) => escapeCsvCell(col.label)).join(',');
  const dataLines = rows.map((row) =>
    columns
      .map((col) => {
        const val = typeof col.value === 'function' ? col.value(row) : row?.[col.key];
        return escapeCsvCell(val);
      })
      .join(',')
  );
  const csvContent = [headerLine, ...dataLines].join('\r\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = sanitizeFilename(filename);
  link.style.display = 'none';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
