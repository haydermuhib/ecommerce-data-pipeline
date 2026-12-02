<script>
  import EChart from './EChart.svelte';
  import { readChartColors } from '../chartTheme.js';

  let { data = [], isDark = true } = $props();
  let timeFilter = $state('all');
  let granularity = $state('daily');

  let filteredData = $derived.by(() => {
    if (!data || data.length === 0) return [];
    if (timeFilter === '30d') return data.slice(-30);
    if (timeFilter === '60d') return data.slice(-60);
    return data;
  });

  function formatIsoDate(val) {
    if (val === null || val === undefined || val === '') return '';
    if (typeof val === 'number' || /^\d+$/.test(String(val))) {
      const ms = Number(val);
      const parsed = new Date(ms);
      if (!Number.isNaN(parsed.getTime())) {
        return parsed.toISOString().slice(0, 10);
      }
    }
    if (val instanceof Date && !Number.isNaN(val.getTime())) {
      return val.toISOString().slice(0, 10);
    }
    return String(val).slice(0, 10);
  }

  function formatAxisDate(isoStr) {
    if (!isoStr || isoStr.length < 10) return isoStr;
    const d = new Date(`${isoStr}T00:00:00Z`);
    if (Number.isNaN(d.getTime())) return isoStr;
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' });
  }

  let seriesRows = $derived.by(() => {
    const list = filteredData;
    if (granularity === 'daily') {
      return list.map((d) => ({
        label: formatIsoDate(d.order_date),
        revenue: Number(d.gross_revenue) || 0,
        orders: Number(d.total_orders) || 0,
      }));
    }

    const byMonth = new Map();
    for (const d of list) {
      const iso = formatIsoDate(d.order_date);
      if (iso.length < 7) continue;
      const ym = iso.slice(0, 7);
      const prev = byMonth.get(ym);
      const rev = Number(d.gross_revenue) || 0;
      const ord = Number(d.total_orders) || 0;
      if (!prev) {
        byMonth.set(ym, { label: ym, revenue: rev, orders: ord });
      } else {
        prev.revenue += rev;
        prev.orders += ord;
      }
    }
    return Array.from(byMonth.values()).sort((a, b) => a.label.localeCompare(b.label));
  });

  let chartOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const list = seriesRows;
    const dates = list.map((d) => d.label);
    const revenues = list.map((d) => Number(d.revenue.toFixed(2)));
    const orders = list.map((d) => d.orders);
    const isMonthly = granularity === 'monthly';

    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 18, right: 16, bottom: isMonthly ? 28 : 52, left: 16, containLabel: true },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: c.surface,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: { color: c.text, fontSize: 12 },
        axisPointer: {
          type: isMonthly ? 'shadow' : 'line',
          lineStyle: { color: c.faint, type: 'dashed' },
        },
        formatter: (params) => {
          const item = params?.[0];
          if (!item) return '';
          const idx = item.dataIndex;
          const rev = Number(revenues[idx] || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
          const orderCount = orders[idx] ?? 0;
          return `<div style="font-weight:600;margin-bottom:2px;">${dates[idx]}</div><div>$${rev} (${orderCount} ${orderCount === 1 ? 'order' : 'orders'})</div>`;
        },
      },
      xAxis: {
        type: 'category',
        data: dates,
        boundaryGap: isMonthly,
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: {
          color: c.faint,
          fontSize: 11,
          hideOverlap: true,
          formatter: (val) => (isMonthly ? val : formatAxisDate(val)),
        },
      },
      yAxis: {
        type: 'value',
        splitNumber: 3,
        axisLabel: {
          color: c.faint,
          fontSize: 11,
          formatter: (val) => (val >= 1000 ? `$${Math.round(val / 1000)}k` : `$${Math.round(val)}`),
        },
        splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
      },
      dataZoom: isMonthly
        ? []
        : [
            { type: 'inside', throttle: 50 },
            {
              type: 'slider',
              height: 16,
              bottom: 6,
              borderColor: c.line,
              fillerColor: isDark ? 'rgba(56, 189, 248, 0.14)' : 'rgba(2, 132, 199, 0.14)',
              handleStyle: { color: c.primary },
              textStyle: { color: c.faint, fontSize: 10 },
            },
          ],
      series: [
        isMonthly
          ? {
              type: 'bar',
              data: revenues,
              barMaxWidth: 28,
              itemStyle: { color: c.primary, borderRadius: [4, 4, 0, 0] },
            }
          : {
              type: 'line',
              data: revenues,
              smooth: false,
              showSymbol: list.length <= 1,
              symbolSize: 7,
              lineStyle: { color: c.primary, width: 2 },
              itemStyle: { color: c.primary },
              areaStyle: { color: c.primary, opacity: 0.08 },
            },
      ],
    };
  });
</script>

<div class="glass-panel chart-panel">
  <div class="chart-header">
    <div>
      <h3 class="chart-title">Revenue Trajectory</h3>
      <p class="chart-subtitle">
        {granularity === 'monthly'
          ? 'Monthly commercial gross revenue across seasonal cycles'
          : 'Daily commercial gross revenue from live order stream'}
      </p>
    </div>

    <div class="chart-actions">
      <div class="time-filters">
        <button type="button" class="filter-btn" class:is-active={granularity === 'daily'} onclick={() => (granularity = 'daily')}>Daily</button>
        <button type="button" class="filter-btn" class:is-active={granularity === 'monthly'} onclick={() => (granularity = 'monthly')}>Monthly</button>
      </div>

      <div class="time-filters">
        <button type="button" class="filter-btn" class:is-active={timeFilter === '30d'} onclick={() => (timeFilter = '30d')}>30D</button>
        <button type="button" class="filter-btn" class:is-active={timeFilter === '60d'} onclick={() => (timeFilter = '60d')}>60D</button>
        <button type="button" class="filter-btn" class:is-active={timeFilter === 'all'} onclick={() => (timeFilter = 'all')}>All Time</button>
      </div>
    </div>
  </div>

  <EChart option={chartOption} height="260px" {isDark} />
</div>

<style>
  .chart-panel {
    display: flex;
    flex-direction: column;
    gap: 16px;
    height: 100%;
  }

  .chart-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .chart-actions {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
  }

  .chart-title {
    font-size: 16px;
    font-weight: 600;
    color: var(--text);
  }

  .chart-subtitle {
    font-size: 13px;
    color: var(--faint);
    margin-top: 2px;
  }

  .time-filters {
    display: inline-flex;
    background: var(--surface);
    padding: 2px;
    border-radius: var(--r-xs);
    border: 1px solid var(--line);
    gap: 2px;
  }

  .filter-btn {
    border: none;
    background: transparent;
    color: var(--muted);
    font-family: var(--font);
    font-size: 12.5px;
    font-weight: 500;
    padding: 4px 10px;
    border-radius: 3px;
    cursor: pointer;
    transition: background-color 0.15s ease, color 0.15s ease;
  }

  .filter-btn:hover {
    background: var(--surface-hover);
  }

  .filter-btn.is-active {
    background: var(--text);
    color: var(--bg);
  }
</style>
