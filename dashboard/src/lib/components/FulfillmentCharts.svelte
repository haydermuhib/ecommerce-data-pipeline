<script>
  import EChart from './EChart.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { escapeHtml, formatAxisCurrency, formatCurrency, formatNumber } from '../format.js';

  let {
    sortedSlaRows = [],
    topRegions = [],
    slaThresholdDays = null,
    isDark = true,
  } = $props();

  function formatTransitDays(val) {
    if (val === null || val === undefined || val === '') return '-';
    const n = Number(val);
    return Number.isFinite(n) ? `${n.toFixed(1)}d` : '-';
  }

  const latencyOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = sortedSlaRows;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 20, right: 16, bottom: 16, left: 16, containLabel: true },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: c.surface,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: { color: c.text, fontSize: 12 },
        axisPointer: {
          type: 'shadow',
          shadowStyle: {
            color: isDark ? 'rgba(148, 163, 184, 0.08)' : 'rgba(15, 23, 42, 0.05)',
          },
        },
        formatter: (params) => {
          const row = rows[params?.[0]?.dataIndex];
          if (!row) return '';
          const status = row.is_sla_breach ? 'SLA Breach' : 'On-Time';
          return [
            `<div style="font-weight:600;margin-bottom:4px;">${Number(row.transit_days)}d Transit (${status})</div>`,
            `<div>Orders: ${formatNumber(row.order_count)}</div>`,
            `<div>Gross Revenue: ${escapeHtml(formatCurrency(row.gross_revenue))}</div>`,
          ].join('');
        },
      },
      xAxis: {
        type: 'category',
        data: rows.map((d) => `${Number(d.transit_days)}d`),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        splitNumber: 4,
        minInterval: 1,
        axisLabel: { color: c.faint, fontSize: 11 },
        splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
      },
      series: [
        {
          name: 'Orders',
          type: 'bar',
          barMaxWidth: 36,
          data: rows.map((d) => ({
            value: Number(d.order_count) || 0,
            itemStyle: {
              color: d.is_sla_breach ? c.down : c.up,
              borderRadius: [4, 4, 0, 0],
            },
          })),
        },
      ],
    };
  });

  const regionsOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = topRegions;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 12, right: 24, bottom: 16, left: 16, containLabel: true },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: c.surface,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: { color: c.text, fontSize: 12 },
        axisPointer: {
          type: 'shadow',
          shadowStyle: {
            color: isDark ? 'rgba(148, 163, 184, 0.08)' : 'rgba(15, 23, 42, 0.05)',
          },
        },
        formatter: (params) => {
          const row = rows[params?.[0]?.dataIndex];
          if (!row) return '';
          const codePart =
            row.province_code && row.province_code !== '--'
              ? ` (${escapeHtml(row.province_code)})`
              : '';
          return [
            `<div style="font-weight:600;margin-bottom:4px;">${escapeHtml(row.province || 'Unknown')}${codePart}</div>`,
            `<div>Gross Revenue: ${escapeHtml(formatCurrency(row.gross_revenue))}</div>`,
            `<div>Orders: ${formatNumber(row.total_orders)}</div>`,
            `<div>Avg Transit: ${formatTransitDays(row.avg_transit_days)}</div>`,
            `<div>SLA Breaches: ${formatNumber(row.sla_breach_orders)}</div>`,
          ].join('');
        },
      },
      xAxis: {
        type: 'value',
        splitNumber: 4,
        axisLabel: {
          color: c.faint,
          fontSize: 11,
          formatter: (val) => formatAxisCurrency(val),
        },
        splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
      },
      yAxis: {
        type: 'category',
        inverse: true,
        data: rows.map((r) => r.province || r.province_code || 'Unknown'),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11 },
      },
      series: [
        {
          name: 'Gross Revenue',
          type: 'bar',
          barMaxWidth: 20,
          data: rows.map((r) => Number(r.gross_revenue) || 0),
          itemStyle: { color: c.primary, borderRadius: [0, 4, 4, 0] },
        },
      ],
    };
  });
</script>

<div class="charts-grid">
  <div class="glass-panel chart-card">
    <div class="chart-head">
      <div>
        <h3 class="panel-title">Transit Time Distribution</h3>
        <p class="panel-subtitle">
          Order volume by days to deliver ({slaThresholdDays != null ? `${slaThresholdDays}d SLA cutoff` : 'SLA cutoff'})
        </p>
      </div>
    </div>
    <div class="chart-box">
      {#if sortedSlaRows.length === 0}
        <div class="empty-state">No tracked fulfillment records for this filter.</div>
      {:else}
        <EChart option={latencyOption} height="260px" {isDark} />
      {/if}
    </div>
  </div>

  <div class="glass-panel chart-card">
    <div class="chart-head">
      <div>
        <h3 class="panel-title">Top Destination States</h3>
        <p class="panel-subtitle">Top 10 states ranked by gross revenue</p>
      </div>
    </div>
    <div class="chart-box">
      {#if topRegions.length === 0}
        <div class="empty-state">No regional revenue records for this filter.</div>
      {:else}
        <EChart option={regionsOption} height="260px" {isDark} />
      {/if}
    </div>
  </div>
</div>

<style>
  .charts-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  @media (max-width: 960px) {
    .charts-grid {
      grid-template-columns: 1fr;
    }
  }

  .chart-card {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .panel-title {
    margin: 0;
    font-size: 14px;
    font-weight: 600;
    color: var(--text);
  }

  .panel-subtitle {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--faint);
  }
</style>
