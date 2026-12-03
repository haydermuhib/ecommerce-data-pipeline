<script>
  import MetricCard from '../components/MetricCard.svelte';
  import FulfillmentCharts from '../components/FulfillmentCharts.svelte';
  import Pagination from '../components/Pagination.svelte';
  import { downloadCsv } from '../csv.js';
  import { viewFilters } from '../filterStore.svelte.js';
  import { formatCurrency, formatNumber } from '../format.js';

  let { fulfillmentSla = [], regionalSales = [], isDark = true } = $props();

  const filters = viewFilters.fulfillment;
  let selectedMonth = $derived(filters.selectedMonth);
  let sortBy = $derived(filters.sortBy);
  let searchQuery = $derived(filters.searchQuery);
  let currentPage = $derived(filters.currentPage);
  const pageSize = 15;

  function formatTransitDays(val) {
    if (val === null || val === undefined || val === '') return '-';
    const n = Number(val);
    return Number.isFinite(n) ? `${n.toFixed(1)}d` : '-';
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

  const slaThresholdDays = $derived.by(() => {
    const raw = fulfillmentSla[0]?.sla_threshold_days ?? regionalSales[0]?.sla_threshold_days ?? null;
    if (raw === null || raw === undefined) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  });

  const availableMonths = $derived.by(() => {
    const months = new Set();
    for (const row of fulfillmentSla) {
      if (row.order_month) months.add(String(row.order_month));
    }
    for (const row of regionalSales) {
      if (row.order_month) months.add(String(row.order_month));
    }
    return Array.from(months).sort((a, b) => b.localeCompare(a));
  });

  const aggregatedSla = $derived.by(() => {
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

  const aggregatedRegions = $derived.by(() => {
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

  const slaStats = $derived.by(() => {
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
        if (p50TransitDays === null && running >= p50Target) p50TransitDays = days;
        if (p90TransitDays === null && running >= p90Target) p90TransitDays = days;
      }
    }

    const onTimeOrders = Math.max(0, totalTrackedOrders - breachOrders);
    return {
      totalTrackedOrders,
      breachOrders,
      breachRevenue,
      onTimeOrders,
      avgTransitDays: totalTrackedOrders > 0 ? weightedTransitSum / totalTrackedOrders : null,
      p50TransitDays,
      p90TransitDays,
      onTimeRate: totalTrackedOrders > 0 ? (onTimeOrders / totalTrackedOrders) * 100 : null,
      breachRate: totalTrackedOrders > 0 ? (breachOrders / totalTrackedOrders) * 100 : null,
    };
  });

  const activeRegionSummary = $derived.by(() => {
    if (aggregatedRegions.length === 0) {
      return { count: 0, subtext: 'No regional orders recorded' };
    }
    const knownCount = aggregatedRegions.filter((r) => r.province && r.province !== 'Unknown').length;
    const hasUnknown = aggregatedRegions.some((r) => r.province === 'Unknown');
    if (knownCount > 0) {
      return {
        count: knownCount,
        subtext: hasUnknown ? 'Known states (excludes Unknown)' : 'Destination states with orders',
      };
    }
    return { count: aggregatedRegions.length, subtext: 'Destination regions with orders' };
  });

  const topRegions = $derived(
    [...aggregatedRegions]
      .sort(
        (a, b) =>
          (Number(b.gross_revenue) || 0) - (Number(a.gross_revenue) || 0) ||
          (Number(b.total_orders) || 0) - (Number(a.total_orders) || 0) ||
          String(a.province || '').localeCompare(String(b.province || ''))
      )
      .slice(0, 10)
  );

  const filteredRegions = $derived.by(() => {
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
      list.sort((a, b) => b.gross_revenue - a.gross_revenue || b.total_orders - a.total_orders);
    }
    return list;
  });

  const totalPages = $derived(Math.ceil(filteredRegions.length / pageSize) || 1);
  const safePage = $derived(Math.min(currentPage, totalPages));
  const paginatedRegions = $derived.by(() => {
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
        {
          label: 'avg_transit_days',
          value: (r) => (r.avg_transit_days != null ? Number(r.avg_transit_days).toFixed(2) : ''),
        },
        { label: 'sla_breach_orders', key: 'sla_breach_orders' },
        {
          label: 'on_time_pct',
          value: (r) => {
            const p = regionOnTimePct(r);
            return p !== null ? p.toFixed(1) : '';
          },
        },
      ],
      filteredRegions
    );
  }
</script>

<div class="view-content">
  <div class="view-toolbar">
    <div class="toolbar-meta">
      {selectedMonth === 'all'
        ? `All months (${formatNumber(slaStats.totalTrackedOrders)} tracked orders)`
        : `Month: ${selectedMonth} (${formatNumber(slaStats.totalTrackedOrders)} tracked orders)`}
    </div>
    <div class="toolbar-controls">
      <label class="filter-field" for="fulfillment-month">
        <span class="filter-label">Month</span>
        <select
          id="fulfillment-month"
          class="filter-select"
          bind:value={filters.selectedMonth}
          onchange={() => (filters.currentPage = 1)}
        >
          <option value="all">All Months</option>
          {#each availableMonths as m}
            <option value={m}>{m}</option>
          {/each}
        </select>
      </label>
    </div>
  </div>

  <div class="statbar">
    <MetricCard
      label="On-Time SLA Rate"
      value={slaStats.onTimeRate !== null ? `${slaStats.onTimeRate.toFixed(1)}%` : '-'}
      subtext={slaStats.totalTrackedOrders > 0
        ? `${formatNumber(slaStats.onTimeOrders)} of ${formatNumber(slaStats.totalTrackedOrders)} within ${slaThresholdDays ?? '-'}d`
        : 'No tracked deliveries'}
      badgeText={slaStats.breachRate !== null ? `${slaStats.breachRate.toFixed(1)}% breach` : 'No data'}
      badgeType={onTimeBadgeType(slaStats.onTimeRate)}
    />
    <MetricCard
      label="Avg Transit Time"
      value={formatTransitDays(slaStats.avgTransitDays)}
      subtext={slaStats.p50TransitDays != null
        ? `P50: ${slaStats.p50TransitDays}d | P90: ${slaStats.p90TransitDays}d (${formatNumber(slaStats.totalTrackedOrders)} orders)`
        : 'No tracked transit times'}
      badgeText={slaThresholdDays != null ? `${slaThresholdDays}d SLA` : 'SLA'}
      badgeType="neutral"
    />
    <MetricCard
      label="Late Deliveries"
      value={formatNumber(slaStats.breachOrders)}
      subtext="{formatCurrency(slaStats.breachRevenue)} order value (support & churn risk)"
      badgeText="Breaches"
      badgeType={slaStats.breachOrders > 0 ? 'warn' : 'up'}
    />
    <MetricCard
      label="Active States"
      value={formatNumber(activeRegionSummary.count)}
      subtext={activeRegionSummary.subtext}
      badgeText="Geography"
      badgeType="neutral"
    />
  </div>

  <FulfillmentCharts sortedSlaRows={aggregatedSla} {topRegions} {slaThresholdDays} {isDark} />

  <div class="table-card">
    <div class="table-header">
      <h2 class="table-title">Regional Fulfillment Breakdown</h2>
      <div class="table-actions">
        <input
          type="text"
          class="search-input"
          placeholder="Search state or code..."
          bind:value={filters.searchQuery}
          oninput={() => (filters.currentPage = 1)}
        />
        <select
          class="filter-select"
          bind:value={filters.sortBy}
          onchange={() => (filters.currentPage = 1)}
        >
          <option value="gross_revenue">Sort by Revenue</option>
          <option value="total_orders">Sort by Orders</option>
          <option value="avg_transit_days">Sort by Avg Transit</option>
          <option value="sla_breach_orders">Sort by SLA Breaches</option>
        </select>
        <button type="button" class="export-btn" disabled={filteredRegions.length === 0} onclick={exportRegionsCsv}>
          Export CSV
        </button>
      </div>
    </div>

    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>State / Region</th>
            <th>Code</th>
            <th class="th-num">Orders</th>
            <th class="th-num">Tracked</th>
            <th class="th-num">Gross Revenue</th>
            <th class="th-num">Avg Transit</th>
            <th class="th-num">SLA Breaches</th>
            <th class="th-num">On-Time %</th>
          </tr>
        </thead>
        <tbody>
          {#each paginatedRegions as reg}
            {@const pct = regionOnTimePct(reg)}
            <tr>
              <td class="font-medium">{reg.province}</td>
              <td class="num">{reg.province_code}</td>
              <td class="num-cell num">{formatNumber(reg.total_orders)}</td>
              <td class="num-cell num">{formatNumber(reg.tracked_orders)}</td>
              <td class="num-cell num">{formatCurrency(reg.gross_revenue)}</td>
              <td class="num-cell num">{formatTransitDays(reg.avg_transit_days)}</td>
              <td class="num-cell num">{formatNumber(reg.sla_breach_orders)}</td>
              <td class="num-cell">
                <span class="badge badge--{onTimeBadgeType(pct)}">
                  {pct !== null ? `${pct.toFixed(1)}%` : '-'}
                </span>
              </td>
            </tr>
          {/each}
          {#if paginatedRegions.length === 0}
            <tr>
              <td colspan="8" class="empty-state">No regions match the active filters.</td>
            </tr>
          {/if}
        </tbody>
      </table>
    </div>

    <Pagination
      currentPage={safePage}
      {totalPages}
      totalItems={filteredRegions.length}
      {pageSize}
      itemLabel="regions"
      onPageChange={(p) => (filters.currentPage = p)}
    />
  </div>
</div>
