<script>
  import MetricCard from '../components/MetricCard.svelte';
  import EChart from '../components/EChart.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { downloadCsv } from '../csv.js';

  let {
    fulfillmentSla = [],
    regionalSales = [],
    isDark = true,
    filters = $bindable({
      selectedMonth: 'all',
      sortBy: 'gross_revenue',
      searchQuery: '',
      currentPage: 1,
    }),
  } = $props();

  let selectedMonth = $derived(filters.selectedMonth ?? 'all');
  let sortBy = $derived(filters.sortBy ?? 'gross_revenue');
  let searchQuery = $derived(filters.searchQuery ?? '');
  let currentPage = $derived(filters.currentPage ?? 1);
  const pageSize = 15;

  function formatCurrency(val) {
    return (
      '$' +
      Number(val || 0).toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })
    );
  }

  function formatAxisCurrency(val) {
    const n = Number(val || 0);
    if (n >= 1000) {
      return `$${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}k`;
    }
    return `$${Math.round(n)}`;
  }

  function formatTransitDays(val) {
    if (val === null || val === undefined || val === '') return '-';
    const n = Number(val);
    return Number.isFinite(n) ? `${n.toFixed(1)}d` : '-';
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function regionOnTimePct(region) {
    const trackedOrders = Number(region?.tracked_orders) || 0;
    if (trackedOrders <= 0) return null;
    const breaches = Number(region?.sla_breach_orders) || 0;
    return Math.min(100, (Math.max(0, trackedOrders - breaches) / trackedOrders) * 100);
  }

  function onTimeBadgeType(pct) {
    if (pct === null) return 'neutral';
    if (pct >= 90) return 'up';
    if (pct >= 75) return 'warn';
    return 'down';
  }

  let slaThresholdDays = $derived.by(() => {
    const raw =
      fulfillmentSla[0]?.sla_threshold_days ??
      regionalSales[0]?.sla_threshold_days ??
      null;
    if (raw === null || raw === undefined) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  });

  let availableMonths = $derived.by(() => {
    const months = new Set();
    for (const row of fulfillmentSla) {
      if (row.order_month) months.add(String(row.order_month));
    }
    for (const row of regionalSales) {
      if (row.order_month) months.add(String(row.order_month));
    }
    return Array.from(months).sort((a, b) => b.localeCompare(a));
  });

  let aggregatedSla = $derived.by(() => {
    const scoped =
      selectedMonth === 'all'
        ? fulfillmentSla
        : fulfillmentSla.filter((r) => String(r.order_month || '') === selectedMonth);

    const byDay = new Map();
    for (const row of scoped) {
      const days = Number(row.transit_days) || 0;
      const orders = Number(row.order_count) || 0;
      const rev = Number(row.gross_revenue) || 0;
      const prev = byDay.get(days);
      if (!prev) {
        byDay.set(days, {
          transit_days: days,
          order_count: orders,
          gross_revenue: rev,
          sla_threshold_days: row.sla_threshold_days,
          is_sla_breach: Boolean(row.is_sla_breach),
        });
      } else {
        prev.order_count += orders;
        prev.gross_revenue += rev;
      }
    }
    return Array.from(byDay.values()).sort((a, b) => a.transit_days - b.transit_days);
  });

  let aggregatedRegions = $derived.by(() => {
    const scoped =
      selectedMonth === 'all'
        ? regionalSales
        : regionalSales.filter((r) => String(r.order_month || '') === selectedMonth);

    const byRegion = new Map();
    for (const row of scoped) {
      const prov = row.province || 'Unknown';
      const code = row.province_code || '--';
      const key = `${prov}::${code}`;
      const total = Number(row.total_orders) || 0;
      const tracked = Number(row.tracked_orders) || 0;
      const tSum =
        row.transit_days_sum !== undefined && row.transit_days_sum !== null
          ? Number(row.transit_days_sum) || 0
          : (Number(row.avg_transit_days) || 0) * tracked;
      const rev = Number(row.gross_revenue) || 0;
      const breaches = Number(row.sla_breach_orders) || 0;

      const prev = byRegion.get(key);
      if (!prev) {
        byRegion.set(key, {
          province: prov,
          province_code: code,
          total_orders: total,
          tracked_orders: tracked,
          transit_days_sum: tSum,
          gross_revenue: rev,
          sla_breach_orders: breaches,
          sla_threshold_days: row.sla_threshold_days,
        });
      } else {
        prev.total_orders += total;
        prev.tracked_orders += tracked;
        prev.transit_days_sum += tSum;
        prev.gross_revenue += rev;
        prev.sla_breach_orders += breaches;
      }
    }

    return Array.from(byRegion.values()).map((r) => ({
      ...r,
      gross_revenue: Number(r.gross_revenue.toFixed(2)),
      avg_transit_days: r.tracked_orders > 0 ? r.transit_days_sum / r.tracked_orders : null,
    }));
  });

  let slaStats = $derived.by(() => {
    let totalTrackedOrders = 0;
    let weightedTransitSum = 0;
    let breachOrders = 0;
    let breachRevenue = 0;

    for (const row of aggregatedSla) {
      const orders = Number(row.order_count) || 0;
      const days = Number(row.transit_days) || 0;
      const rev = Number(row.gross_revenue) || 0;
      totalTrackedOrders += orders;
      weightedTransitSum += days * orders;
      if (row.is_sla_breach) {
        breachOrders += orders;
        breachRevenue += rev;
      }
    }

    let p50TransitDays = null;
    let p90TransitDays = null;
    if (totalTrackedOrders > 0) {
      const p50Target = Math.ceil(totalTrackedOrders * 0.5);
      const p90Target = Math.ceil(totalTrackedOrders * 0.9);
      let running = 0;
      for (const row of aggregatedSla) {
        running += Number(row.order_count) || 0;
        const days = Number(row.transit_days) || 0;
        if (p50TransitDays === null && running >= p50Target) {
          p50TransitDays = days;
        }
        if (p90TransitDays === null && running >= p90Target) {
          p90TransitDays = days;
        }
      }
    }

    const onTimeOrders = Math.max(0, totalTrackedOrders - breachOrders);
    const avgTransitDays = totalTrackedOrders > 0 ? weightedTransitSum / totalTrackedOrders : null;
    const onTimeRate = totalTrackedOrders > 0 ? (onTimeOrders / totalTrackedOrders) * 100 : null;
    const breachRate = totalTrackedOrders > 0 ? (breachOrders / totalTrackedOrders) * 100 : null;

    return {
      totalTrackedOrders,
      breachOrders,
      breachRevenue,
      onTimeOrders,
      avgTransitDays,
      p50TransitDays,
      p90TransitDays,
      onTimeRate,
      breachRate,
    };
  });

  let activeRegionSummary = $derived.by(() => {
    if (aggregatedRegions.length === 0) {
      return { count: 0, subtext: 'No regional orders recorded' };
    }
    const knownCount = aggregatedRegions.filter(
      (r) => r.province && r.province !== 'Unknown'
    ).length;
    const hasUnknown = aggregatedRegions.some((r) => r.province === 'Unknown');
    if (knownCount > 0) {
      return {
        count: knownCount,
        subtext: hasUnknown
          ? 'Known states (excludes Unknown)'
          : 'Destination states with orders',
      };
    }
    return {
      count: aggregatedRegions.length,
      subtext: 'Destination regions with orders',
    };
  });

  let sortedSlaRows = $derived(aggregatedSla);

  let topRegions = $derived(
    [...aggregatedRegions]
      .sort(
        (a, b) =>
          (Number(b.gross_revenue) || 0) - (Number(a.gross_revenue) || 0) ||
          (Number(b.total_orders) || 0) - (Number(a.total_orders) || 0) ||
          String(a.province || '').localeCompare(String(b.province || '')) ||
          String(a.province_code || '').localeCompare(String(b.province_code || ''))
      )
      .slice(0, 10)
  );

  let filteredRegions = $derived.by(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = q
      ? aggregatedRegions.filter(
          (r) =>
            String(r.province || '').toLowerCase().includes(q) ||
            String(r.province_code || '').toLowerCase().includes(q)
        )
      : [...aggregatedRegions];

    if (sortBy === 'total_orders') {
      list.sort((a, b) => b.total_orders - a.total_orders || b.gross_revenue - a.gross_revenue);
    } else if (sortBy === 'avg_transit_days') {
      list.sort((a, b) => (b.avg_transit_days ?? -1) - (a.avg_transit_days ?? -1));
    } else if (sortBy === 'sla_breach_orders') {
      list.sort((a, b) => b.sla_breach_orders - a.sla_breach_orders || b.total_orders - a.total_orders);
    } else {
      list.sort(
        (a, b) =>
          b.gross_revenue - a.gross_revenue ||
          b.total_orders - a.total_orders ||
          a.province.localeCompare(b.province)
      );
    }
    return list;
  });

  let totalPages = $derived(Math.ceil(filteredRegions.length / pageSize) || 1);
  let safePage = $derived(Math.min(currentPage, totalPages));
  let paginatedRegions = $derived.by(() => {
    const start = (safePage - 1) * pageSize;
    return filteredRegions.slice(start, start + pageSize);
  });

  function exportRegionsCsv() {
    downloadCsv(
      `regional-fulfillment-${selectedMonth}.csv`,
      [
        { label: 'province', key: 'province' },
        { label: 'province_code', key: 'province_code' },
        { label: 'total_orders', key: 'total_orders' },
        { label: 'tracked_orders', key: 'tracked_orders' },
        { label: 'gross_revenue', value: (r) => Number(r.gross_revenue || 0).toFixed(2) },
        { label: 'avg_transit_days', value: (r) => (r.avg_transit_days != null ? Number(r.avg_transit_days).toFixed(2) : '') },
        { label: 'sla_breach_orders', key: 'sla_breach_orders' },
        { label: 'on_time_pct', value: (r) => { const p = regionOnTimePct(r); return p !== null ? p.toFixed(1) : ''; } },
      ],
      filteredRegions
    );
  }

  let latencyOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = sortedSlaRows;
    const labels = rows.map((d) => `${Number(d.transit_days)}d`);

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
          const item = params?.[0];
          if (!item) return '';
          const row = rows[item.dataIndex];
          if (!row) return '';
          const status = row.is_sla_breach ? 'SLA Breach' : 'On-Time';
          return [
            `<div style="font-weight:600;margin-bottom:4px;">${Number(row.transit_days)}d Transit (${status})</div>`,
            `<div>Orders: ${(Number(row.order_count) || 0).toLocaleString()}</div>`,
            `<div>Gross Revenue: ${formatCurrency(row.gross_revenue)}</div>`,
          ].join('');
        },
      },
      xAxis: {
        type: 'category',
        data: labels,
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

  let regionsOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = topRegions;
    const labels = rows.map((r) => r.province || r.province_code || 'Unknown');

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
          const item = params?.[0];
          if (!item) return '';
          const row = rows[item.dataIndex];
          if (!row) return '';
          const codePart =
            row.province_code && row.province_code !== '--'
              ? ` (${escapeHtml(row.province_code)})`
              : '';
          return [
            `<div style="font-weight:600;margin-bottom:4px;">${escapeHtml(row.province || 'Unknown')}${codePart}</div>`,
            `<div>Gross Revenue: ${formatCurrency(row.gross_revenue)}</div>`,
            `<div>Orders: ${(Number(row.total_orders) || 0).toLocaleString()}</div>`,
            `<div>Avg Transit: ${formatTransitDays(row.avg_transit_days)}</div>`,
            `<div>SLA Breaches: ${(Number(row.sla_breach_orders) || 0).toLocaleString()}</div>`,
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
        data: labels,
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
          itemStyle: {
            color: c.primary,
            borderRadius: [0, 4, 4, 0],
          },
        },
      ],
    };
  });
</script>

<div class="view-content">
  <div class="view-toolbar">
    <div class="toolbar-meta">
      {selectedMonth === 'all'
        ? `All months (${slaStats.totalTrackedOrders.toLocaleString()} tracked orders)`
        : `Month: ${selectedMonth} (${slaStats.totalTrackedOrders.toLocaleString()} tracked orders)`}
    </div>
    <div class="toolbar-controls">
      <label class="filter-field" for="fulfillment-month">
        <span class="filter-label">Month</span>
        <select
          id="fulfillment-month"
          class="filter-select"
          bind:value={filters.selectedMonth}
          onchange={() => {
            filters.currentPage = 1;
          }}
        >
          <option value="all">All Months</option>
          {#each availableMonths as m}
            <option value={m}>{m}</option>
          {/each}
        </select>
      </label>

      <label class="filter-field" for="fulfillment-sort">
        <span class="filter-label">Sort</span>
        <select
          id="fulfillment-sort"
          class="filter-select"
          bind:value={filters.sortBy}
          onchange={() => {
            filters.currentPage = 1;
          }}
        >
          <option value="gross_revenue">Gross Revenue</option>
          <option value="total_orders">Order Count</option>
          <option value="avg_transit_days">Slowest Transit</option>
          <option value="sla_breach_orders">SLA Breaches</option>
        </select>
      </label>
    </div>
  </div>

  <div class="statbar">
    <MetricCard
      label="Avg Transit Time"
      value={slaStats.avgTransitDays !== null ? `${slaStats.avgTransitDays.toFixed(1)}d` : '-'}
      subtext={slaStats.totalTrackedOrders > 0
        ? `P50: ${slaStats.p50TransitDays}d | P90: ${slaStats.p90TransitDays}d (${slaStats.totalTrackedOrders.toLocaleString()} orders)`
        : 'No transit data recorded'}
      badgeText={slaThresholdDays !== null ? `${slaThresholdDays}d SLA` : ''}
      badgeType="neutral"
    />
    <MetricCard
      label="On-Time SLA Rate"
      value={slaStats.onTimeRate !== null ? `${slaStats.onTimeRate.toFixed(1)}%` : '-'}
      subtext={slaThresholdDays !== null
        ? `<= ${slaThresholdDays}d target`
        : 'No target configured'}
      badgeText={slaStats.onTimeRate !== null
        ? `${slaStats.onTimeOrders.toLocaleString()} on-time`
        : ''}
      badgeType={onTimeBadgeType(slaStats.onTimeRate)}
    />
    <MetricCard
      label="SLA Breaches"
      value={slaStats.totalTrackedOrders > 0 ? slaStats.breachOrders.toLocaleString() : '-'}
      subtext={slaThresholdDays !== null
        ? `> ${slaThresholdDays}d delivery`
        : 'Exceeds SLA target'}
      badgeText={slaStats.totalTrackedOrders > 0
        ? slaStats.breachOrders > 0
          ? `${slaStats.breachRate.toFixed(1)}% breach`
          : 'All on-time'
        : ''}
      badgeType={slaStats.breachOrders > 0 ? 'down' : 'up'}
    />
    <MetricCard
      label="Active Regions"
      value={activeRegionSummary.count.toLocaleString()}
      subtext={activeRegionSummary.subtext}
      badgeText="US States"
      badgeType="neutral"
    />
  </div>

  <div class="charts-grid">
    <div class="glass-panel chart-panel">
      <div class="section-head">
        <div>
          <h2 class="view-title">Transit Latency Distribution</h2>
          <p class="view-sub">
            Order volume by transit duration (<code>mart_fulfillment_sla.parquet</code>)
          </p>
        </div>
      </div>

      {#if sortedSlaRows.length === 0}
        <div class="empty-state">No fulfillment SLA data available for this selection.</div>
      {:else}
        <EChart option={latencyOption} height="280px" {isDark} />
      {/if}
    </div>

    <div class="glass-panel chart-panel">
      <div class="section-head">
        <div>
          <h2 class="view-title">Top Regions by Revenue</h2>
          <p class="view-sub">
            Top 10 states by settled gross revenue (<code>mart_regional_sales.parquet</code>)
          </p>
        </div>
      </div>

      {#if regionalSales.length === 0}
        <div class="empty-state">No regional sales data available yet.</div>
      {:else}
        <EChart option={regionsOption} height="280px" {isDark} />
      {/if}
    </div>
  </div>

  <div class="glass-panel table-panel">
    <div class="section-head">
      <div>
        <h2 class="view-title">Regional Performance</h2>
        <p class="view-sub">Fulfillment speed and revenue breakdown by destination state</p>
      </div>

      <div class="toolbar-controls">
        <div class="search-input-wrap">
          <input
            type="text"
            placeholder="Search state or code..."
            bind:value={filters.searchQuery}
            oninput={() => {
              filters.currentPage = 1;
            }}
            class="search-input"
          />
        </div>
        <button
          type="button"
          class="btn"
          disabled={filteredRegions.length === 0}
          onclick={exportRegionsCsv}
        >
          Export CSV
        </button>
      </div>
    </div>

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>State</th>
            <th>Code</th>
            <th class="th-num">Orders</th>
            <th class="th-num">Gross Revenue</th>
            <th class="th-num">Avg Transit</th>
            <th class="th-num">SLA Breaches</th>
            <th class="th-num">On-Time %</th>
          </tr>
        </thead>
        <tbody>
          {#each paginatedRegions as region}
            {@const onTimePct = regionOnTimePct(region)}
            <tr>
              <td>
                <span class="region-name">{region.province || 'Unknown'}</span>
              </td>
              <td>
                <span class="code-tag num">{region.province_code || '--'}</span>
              </td>
              <td class="num-cell num">{(Number(region.total_orders) || 0).toLocaleString()}</td>
              <td class="num-cell num font-semibold">{formatCurrency(region.gross_revenue)}</td>
              <td class="num-cell num">{formatTransitDays(region.avg_transit_days)}</td>
              <td class="num-cell num">{(Number(region.sla_breach_orders) || 0).toLocaleString()}</td>
              <td class="num-cell num">
                {#if onTimePct !== null}
                  <span class="badge badge--{onTimeBadgeType(onTimePct)}">
                    {onTimePct.toFixed(1)}%
                  </span>
                {:else}
                  <span class="muted-dash">-</span>
                {/if}
              </td>
            </tr>
          {/each}
          {#if paginatedRegions.length === 0}
            <tr>
              <td colspan="7" class="empty-state">
                {regionalSales.length === 0
                  ? 'No regional performance data available yet.'
                  : 'No matching states found.'}
              </td>
            </tr>
          {/if}
        </tbody>
      </table>
    </div>

    <div class="pagination-footer">
      <div class="page-count num">
        Showing {paginatedRegions.length} of {filteredRegions.length} regions
      </div>
      <div class="page-controls">
        <button
          type="button"
          class="btn"
          disabled={safePage <= 1}
          onclick={() => (filters.currentPage = safePage - 1)}
        >
          Previous
        </button>
        <span class="page-indicator num">{safePage} / {totalPages}</span>
        <button
          type="button"
          class="btn"
          disabled={safePage >= totalPages}
          onclick={() => (filters.currentPage = safePage + 1)}
        >
          Next
        </button>
      </div>
    </div>
  </div>
</div>

<style>
  .view-content {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .charts-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 16px;
    align-items: stretch;
  }

  @media (max-width: 960px) {
    .charts-grid {
      grid-template-columns: 1fr;
    }
  }

  .chart-panel,
  .table-panel {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .section-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 16px;
  }

  .view-title {
    font-size: 16px;
    font-weight: 600;
    color: var(--text);
  }

  .view-sub {
    font-size: 12px;
    color: var(--faint);
  }

  .search-input-wrap {
    position: relative;
  }

  .search-input {
    background: var(--surface);
    border: 1px solid var(--line);
    color: var(--text);
    padding: 6px 12px;
    border-radius: var(--r-xs);
    font-family: var(--font);
    font-size: 12.5px;
    outline: none;
    width: 240px;
    transition: border-color 0.15s ease;
  }

  .search-input:focus {
    border-color: var(--primary);
  }

  .region-name {
    font-weight: 500;
    color: var(--text);
  }

  .code-tag {
    font-size: 11.5px;
    padding: 2px 6px;
    border-radius: var(--r-xs);
    background: var(--surface-hover);
    color: var(--muted);
    border: 1px solid var(--line);
  }

  .muted-dash {
    color: var(--faint);
  }

  .th-num,
  .num-cell {
    text-align: right;
  }

  .font-semibold {
    font-weight: 600;
  }

  .pagination-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-top: 12px;
    border-top: 1px solid var(--line);
  }

  .page-count {
    font-size: 12px;
    color: var(--faint);
  }

  .page-controls {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .page-indicator {
    font-size: 12.5px;
    font-weight: 600;
    color: var(--muted);
  }

  .empty-state {
    text-align: center;
    padding: 24px;
    color: var(--faint);
  }
</style>
