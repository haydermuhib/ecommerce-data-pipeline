<script>
  import MetricCard from '../components/MetricCard.svelte';
  import RevenueChart from '../components/RevenueChart.svelte';
  import HealthDonut from '../components/HealthDonut.svelte';
  import GrowthFunnelPanel from '../components/GrowthFunnelPanel.svelte';
  import { viewFilters } from '../filterStore.svelte.js';
  import { formatCurrency, formatDate, toDate } from '../format.js';

  let {
    metrics = {},
    commercialDaily = [],
    marketingChannels = [],
    recentOrders = [],
    role = 'viewer',
    isDark = true,
  } = $props();

  let selectedPeriod = $derived(viewFilters.dashboard.selectedPeriod);

  function toIsoDate(val) {
    const d = toDate(val);
    return d ? d.toISOString().slice(0, 10) : String(val ?? '').slice(0, 10);
  }

  function statusBadge(status) {
    if (status === 'paid') return 'up';
    if (status === 'partially_refunded') return 'warn';
    return 'down';
  }

  let availableMonths = $derived.by(() => {
    const months = new Set();
    for (const row of commercialDaily) {
      const iso = toIsoDate(row.order_date);
      if (iso.length >= 7) months.add(iso.slice(0, 7));
    }
    return Array.from(months).sort((a, b) => b.localeCompare(a));
  });

  function filterByCalendarDays(rows, days, offsetDays = 0) {
    let maxMs = -Infinity;
    for (const row of rows) {
      const ms = toDate(row.order_date)?.getTime();
      if (ms !== undefined && ms > maxMs) maxMs = ms;
    }
    if (!Number.isFinite(maxMs)) return [];
    const upper = maxMs - offsetDays * 86_400_000;
    const lower = maxMs - (days + offsetDays) * 86_400_000;
    return rows.filter((row) => {
      const ms = toDate(row.order_date)?.getTime();
      return ms !== undefined && ms > lower && ms <= upper;
    });
  }

  let filteredDaily = $derived.by(() => {
    if (selectedPeriod === 'all') return commercialDaily;
    if (selectedPeriod === '30d') return filterByCalendarDays(commercialDaily, 30);
    if (selectedPeriod === '60d') return filterByCalendarDays(commercialDaily, 60);
    return commercialDaily.filter((row) => toIsoDate(row.order_date).startsWith(selectedPeriod));
  });

  let activeMetrics = $derived.by(() => {
    if (selectedPeriod === 'all') {
      return {
        grossRevenue: metrics.grossRevenue || 0,
        totalOrders: metrics.totalOrders || 0,
        paidOrders: metrics.paidOrders || 0,
        partiallyRefundedOrders: metrics.partiallyRefundedOrders || 0,
        refundedOrders: metrics.refundedOrders || 0,
        paidPct: metrics.paidPct || 0,
        aov: metrics.aov || 0,
        revenueGrowthPct: metrics.revenueGrowthPct ?? null,
        growthWindowLabel: `prior ${metrics.trailingWindowDays || 30}d`,
      };
    }

    let grossRevenue = 0;
    let totalOrders = 0;
    let paidOrders = 0;
    let partiallyRefundedOrders = 0;
    let refundedOrders = 0;
    for (const row of filteredDaily) {
      grossRevenue += Number(row.gross_revenue) || 0;
      totalOrders += Number(row.total_orders) || 0;
      paidOrders += Number(row.paid_orders) || 0;
      partiallyRefundedOrders += Number(row.partially_refunded_orders) || 0;
      refundedOrders += Number(row.refunded_orders) || 0;
    }

    const paidPct = totalOrders > 0 ? Math.round((paidOrders / totalOrders) * 100) : 0;
    const aov = paidOrders > 0 ? grossRevenue / paidOrders : 0;

    let revenueGrowthPct = null;
    let growthWindowLabel = 'prior period';
    if (selectedPeriod === '30d' || selectedPeriod === '60d') {
      const win = selectedPeriod === '30d' ? 30 : 60;
      growthWindowLabel = `prior ${win}d`;
      const priorRows = filterByCalendarDays(commercialDaily, win, win);
      if (priorRows.length > 0) {
        const priorRev = priorRows.reduce((s, r) => s + (Number(r.gross_revenue) || 0), 0);
        if (priorRev > 0) {
          revenueGrowthPct = Number((((grossRevenue - priorRev) / priorRev) * 100).toFixed(1));
        }
      }
    } else {
      const idx = availableMonths.indexOf(selectedPeriod);
      const prevMonth = idx >= 0 && idx + 1 < availableMonths.length ? availableMonths[idx + 1] : null;
      if (prevMonth) {
        growthWindowLabel = prevMonth;
        const priorRev = commercialDaily
          .filter((r) => toIsoDate(r.order_date).startsWith(prevMonth))
          .reduce((s, r) => s + (Number(r.gross_revenue) || 0), 0);
        if (priorRev > 0) {
          revenueGrowthPct = Number((((grossRevenue - priorRev) / priorRev) * 100).toFixed(1));
        }
      }
    }

    return {
      grossRevenue,
      totalOrders,
      paidOrders,
      partiallyRefundedOrders,
      refundedOrders,
      paidPct,
      aov,
      revenueGrowthPct,
      growthWindowLabel,
    };
  });

  let canViewTransactions = $derived(role === 'analyst' || role === 'admin');
  let hasGrowth = $derived(
    activeMetrics.revenueGrowthPct !== null && activeMetrics.revenueGrowthPct !== undefined
  );
  let growthBadgeText = $derived(
    hasGrowth
      ? `${activeMetrics.revenueGrowthPct > 0 ? '+' : ''}${activeMetrics.revenueGrowthPct}% vs ${activeMetrics.growthWindowLabel}`
      : 'No prior window'
  );
  let growthBadgeType = $derived(
    !hasGrowth ? 'neutral' : activeMetrics.revenueGrowthPct >= 0 ? 'up' : 'down'
  );
</script>

<div class="view-content">
  <div class="view-toolbar">
    <div class="toolbar-meta">
      {selectedPeriod === 'all'
        ? `Showing full dataset (${commercialDaily.length} active days)`
        : `Filtered view: ${selectedPeriod} (${filteredDaily.length} active days)`}
    </div>
    <div class="toolbar-controls">
      <label class="filter-field" for="overview-period">
        <span class="filter-label">Period</span>
        <select id="overview-period" class="filter-select" bind:value={viewFilters.dashboard.selectedPeriod}>
          <option value="all">All Time</option>
          <option value="30d">Last 30 Days</option>
          <option value="60d">Last 60 Days</option>
          {#each availableMonths as month}
            <option value={month}>{month}</option>
          {/each}
        </select>
      </label>
    </div>
  </div>

  <!-- Top Statbar -->
  <div class="statbar">
    <MetricCard
      label="Gross Revenue"
      value={formatCurrency(activeMetrics.grossRevenue)}
      subtext="Settled order volume"
      badgeText={growthBadgeText}
      badgeType={growthBadgeType}
    />
    <MetricCard
      label="Total Orders"
      value={activeMetrics.totalOrders}
      subtext="{activeMetrics.paidOrders} settled transactions"
      badgeText="{activeMetrics.paidPct}% paid"
      badgeType="neutral"
    />
    <MetricCard
      label="Average Order Value"
      value={formatCurrency(activeMetrics.aov)}
      subtext="Per paid customer cart"
      badgeText="AOV"
      badgeType="up"
    />
    <MetricCard
      label={canViewTransactions ? 'Returning Customers' : 'Avg M1 Retention'}
      value="{metrics.repeatCustomerRate || 0}%"
      subtext={canViewTransactions ? `${metrics.repeatCustomers || 0} multi-order buyers` : 'Month-1 repeat buyer rate'}
      badgeText="Retention"
      badgeType="neutral"
    />
  </div>

  <!-- Charts Row -->
  <div class="charts-grid">
    <div class="chart-col-main">
      <RevenueChart data={filteredDaily} {isDark} />
    </div>
    <div class="chart-col-side">
      <HealthDonut
        paidCount={activeMetrics.paidOrders}
        partiallyRefundedCount={activeMetrics.partiallyRefundedOrders}
        refundedCount={activeMetrics.refundedOrders}
        totalCount={activeMetrics.totalOrders}
        grossRevenue={activeMetrics.grossRevenue}
        aov={activeMetrics.aov}
        {isDark}
      />
    </div>
  </div>

  <!-- Unit Economics, Paid Media & Storefront Funnel -->
  <GrowthFunnelPanel dailyRows={filteredDaily} {marketingChannels} {selectedPeriod} {isDark} />

  <!-- Recent Orders Table Preview -->
  {#if canViewTransactions}
    <div class="glass-panel recent-orders-panel">
      <div class="table-header">
        <div>
          <h3 class="panel-title">Recent Transactions</h3>
          <p class="panel-subtitle">Extracted live from Shopify Admin API and modeled via DuckDB</p>
        </div>
      </div>

      <div class="table-container">
        <table class="data-table">
          <thead>
            <tr>
              <th>Order ID</th>
              <th>Customer</th>
              <th>Timestamp</th>
              <th>Status</th>
              <th class="th-num">Amount</th>
              <th class="th-num">Net revenue</th>
            </tr>
          </thead>
          <tbody>
            {#each recentOrders.slice(0, 8) as ord}
              <tr>
                <td>
                  <span class="order-id num">#{ord.order_id}</span>
                </td>
                <td>
                  <span class="cust-email">{ord.customer_email || 'Guest'}</span>
                </td>
                <td>{formatDate(ord.order_timestamp)}</td>
                <td>
                  <span class="badge badge--{statusBadge(ord.financial_status)}">
                    {ord.financial_status}
                  </span>
                </td>
                <td class="num-cell num">{formatCurrency(ord.total_amount)}</td>
                <td class="num-cell num font-semibold">{formatCurrency(ord.net_revenue)}</td>
              </tr>
            {/each}
            {#if recentOrders.length === 0}
              <tr>
                <td colspan="6" class="empty-state">No transaction records available.</td>
              </tr>
            {/if}
          </tbody>
        </table>
      </div>
    </div>
  {/if}
</div>

<style>
  .view-content {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .charts-grid {
    display: grid;
    grid-template-columns: 2fr 1fr;
    gap: 16px;
    align-items: stretch;
  }

  .chart-col-main,
  .chart-col-side {
    display: flex;
    flex-direction: column;
  }

  @media (max-width: 960px) {
    .charts-grid {
      grid-template-columns: 1fr;
    }
  }

  .recent-orders-panel {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .table-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .panel-title {
    font-size: 15px;
    font-weight: 600;
    color: var(--text);
  }

  .panel-subtitle {
    font-size: 13px;
    color: var(--faint);
  }

  .order-id {
    font-size: 13px;
    color: var(--muted);
  }

  .cust-email {
    font-weight: 500;
  }

  .th-num {
    text-align: right;
  }

  .num-cell {
    text-align: right;
  }

  .font-semibold {
    font-weight: 600;
  }

  .empty-state {
    text-align: center;
    padding: 24px;
    color: var(--faint);
  }
</style>
