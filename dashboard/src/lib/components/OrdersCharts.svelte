<script>
  import EChart from './EChart.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { escapeHtml, toDate } from '../format.js';

  let { scopedOrders = [], isDark = true } = $props();

  const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const TIME_BUCKETS = [
    { key: 'Morning', label: 'Morning (6a-12p)' },
    { key: 'Afternoon', label: 'Afternoon (12p-6p)' },
    { key: 'Evening', label: 'Evening (6p-12a)' },
    { key: 'Night', label: 'Night (12a-6a)' },
  ];

  const ET_PARTS_FMT = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York',
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  });

  function formatRegionLabel(ord) {
    if (ord.province && ord.province !== 'Unknown') return ord.province;
    if (ord.province_code && ord.province_code !== '--') return ord.province_code;
    return 'Unknown';
  }

  function formatAvgMinutes(totalMins) {
    const rounded = Math.round(totalMins) % 1440;
    const h24 = Math.floor(rounded / 60);
    const m = rounded % 60;
    const suffix = h24 >= 12 ? 'PM' : 'AM';
    const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
    return `${h12}:${String(m).padStart(2, '0')} ${suffix} ET`;
  }

  function getEtDayAndTime(val) {
    const d = toDate(val);
    if (!d) return null;
    const map = {};
    for (const p of ET_PARTS_FMT.formatToParts(d)) {
      map[p.type] = p.value;
    }
    const hour = Number(map.hour);
    const minute = Number(map.minute);
    if (!Number.isFinite(hour) || !Number.isFinite(minute)) return null;
    return { weekday: map.weekday, hour, minute };
  }

  const orderAnalytics = $derived.by(() => {
    const regionCounts = new Map();
    const weekdayCounts = new Map(WEEKDAYS.map((d) => [d, 0]));
    const bucketCounts = new Map(TIME_BUCKETS.map((b) => [b.key, 0]));
    let minuteSum = 0;
    let timedOrders = 0;

    for (const ord of scopedOrders) {
      const region = formatRegionLabel(ord);
      regionCounts.set(region, (regionCounts.get(region) || 0) + 1);

      const et = getEtDayAndTime(ord.order_timestamp);
      if (et) {
        if (weekdayCounts.has(et.weekday)) {
          weekdayCounts.set(et.weekday, weekdayCounts.get(et.weekday) + 1);
        }
        let bucket = 'Night';
        if (et.hour >= 6 && et.hour < 12) bucket = 'Morning';
        else if (et.hour >= 12 && et.hour < 18) bucket = 'Afternoon';
        else if (et.hour >= 18) bucket = 'Evening';
        bucketCounts.set(bucket, bucketCounts.get(bucket) + 1);

        minuteSum += et.hour * 60 + et.minute;
        timedOrders += 1;
      }
    }

    return {
      topRegions: Array.from(regionCounts.entries())
        .map(([region, count]) => ({ region, count }))
        .sort((a, b) => b.count - a.count || a.region.localeCompare(b.region))
        .slice(0, 8),
      weekdayRows: WEEKDAYS.map((day) => ({ day, count: weekdayCounts.get(day) || 0 })),
      timeBucketRows: TIME_BUCKETS.map((b) => ({
        key: b.key,
        label: b.label,
        count: bucketCounts.get(b.key) || 0,
      })),
      avgOrderTimeLabel: timedOrders > 0 ? formatAvgMinutes(minuteSum / timedOrders) : '-',
    };
  });

  function buildBarTooltip(c, formatter) {
    return {
      trigger: 'axis',
      confine: true,
      backgroundColor: c.surface,
      borderColor: c.line,
      borderWidth: 1,
      textStyle: { color: c.text, fontSize: 12 },
      axisPointer: { type: 'shadow' },
      formatter,
    };
  }

  const topRegionsOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = orderAnalytics.topRegions;
    const total = scopedOrders.length || 1;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 8, right: 24, bottom: 20, left: 12, containLabel: true },
      tooltip: buildBarTooltip(c, (params) => {
        const row = rows[params?.[0]?.dataIndex];
        if (!row) return '';
        const share = ((row.count / total) * 100).toFixed(1);
        return `<div style="font-weight:600;margin-bottom:2px;">${escapeHtml(row.region)}</div><div>${row.count} orders (${share}%)</div>`;
      }),
      xAxis: {
        type: 'value',
        minInterval: 1,
        axisLabel: { color: c.faint, fontSize: 11 },
        splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
      },
      yAxis: {
        type: 'category',
        inverse: true,
        data: rows.map((r) => r.region),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11 },
      },
      series: [
        {
          name: 'Orders',
          type: 'bar',
          barMaxWidth: 14,
          data: rows.map((r) => r.count),
          itemStyle: { color: c.primary, borderRadius: [0, 4, 4, 0] },
        },
      ],
    };
  });

  const weekdayOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = orderAnalytics.weekdayRows;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 14, right: 14, bottom: 26, left: 14, containLabel: true },
      tooltip: buildBarTooltip(c, (params) => {
        const row = rows[params?.[0]?.dataIndex];
        if (!row) return '';
        return `<div style="font-weight:600;margin-bottom:2px;">${escapeHtml(row.day)}</div><div>${row.count} orders</div>`;
      }),
      xAxis: {
        type: 'category',
        data: rows.map((r) => r.day),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        minInterval: 1,
        axisLabel: { color: c.faint, fontSize: 11 },
        splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
      },
      series: [
        {
          name: 'Orders',
          type: 'bar',
          barMaxWidth: 22,
          data: rows.map((r) => r.count),
          itemStyle: { color: c.primary, borderRadius: [4, 4, 0, 0] },
        },
      ],
    };
  });

  const timeBucketOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = orderAnalytics.timeBucketRows;
    const total = scopedOrders.length || 1;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 14, right: 14, bottom: 26, left: 14, containLabel: true },
      tooltip: buildBarTooltip(c, (params) => {
        const row = rows[params?.[0]?.dataIndex];
        if (!row) return '';
        const share = ((row.count / total) * 100).toFixed(1);
        return `<div style="font-weight:600;margin-bottom:2px;">${escapeHtml(row.label)}</div><div>${row.count} orders (${share}%)</div>`;
      }),
      xAxis: {
        type: 'category',
        data: rows.map((r) => r.key),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        minInterval: 1,
        axisLabel: { color: c.faint, fontSize: 11 },
        splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
      },
      series: [
        {
          name: 'Orders',
          type: 'bar',
          barMaxWidth: 28,
          data: rows.map((r) => r.count),
          itemStyle: { color: c.up, borderRadius: [4, 4, 0, 0] },
        },
      ],
    };
  });
</script>

<div class="orders-charts-grid">
  <div class="glass-panel chart-card">
    <div class="chart-card-head">
      <div>
        <h2 class="view-title">Top Regions by Order Count</h2>
        <p class="view-sub">Top 8 US states by order volume (<code>fct_orders.parquet</code>)</p>
      </div>
    </div>
    {#if orderAnalytics.topRegions.length === 0}
      <div class="empty-state">No regional order data matches the active filters.</div>
    {:else}
      <EChart option={topRegionsOption} height="220px" {isDark} />
    {/if}
  </div>

  <div class="glass-panel chart-card">
    <div class="chart-card-head">
      <div>
        <h2 class="view-title">Orders by Day of Week</h2>
        <p class="view-sub">Weekly shopping cadence (US Eastern)</p>
      </div>
    </div>
    {#if scopedOrders.length === 0}
      <div class="empty-state">No order timing data matches the active filters.</div>
    {:else}
      <EChart option={weekdayOption} height="220px" {isDark} />
    {/if}
  </div>

  <div class="glass-panel chart-card">
    <div class="chart-card-head">
      <div>
        <h2 class="view-title">Orders by Time of Day</h2>
        <p class="view-sub">Morning, afternoon, evening, and overnight</p>
      </div>
      <span class="badge badge--neutral num">Avg {orderAnalytics.avgOrderTimeLabel}</span>
    </div>
    {#if scopedOrders.length === 0}
      <div class="empty-state">No time-of-day data matches the active filters.</div>
    {:else}
      <EChart option={timeBucketOption} height="220px" {isDark} />
    {/if}
  </div>
</div>

<style>
  .orders-charts-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 16px;
  }

  @media (max-width: 1120px) {
    .orders-charts-grid {
      grid-template-columns: 1fr;
    }
  }

  .chart-card {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .chart-card-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
  }

  .view-title {
    margin: 0;
    font-size: 14px;
    font-weight: 600;
    color: var(--text);
  }

  .view-sub {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--faint);
  }
</style>
