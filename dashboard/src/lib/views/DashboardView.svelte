<script>
  import MetricCard from '../components/MetricCard.svelte';
  import RevenueChart from '../components/RevenueChart.svelte';
  import HealthDonut from '../components/HealthDonut.svelte';

  let { metrics = {}, commercialDaily = [], recentOrders = [], role = 'viewer', isDark = true } = $props();

  function formatCurrency(val) {
    return '$' + Number(val || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function formatDate(isoStr) {
    if (!isoStr) return '-';
    const d = new Date(isoStr);
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
  }

  function statusBadge(status) {
    if (status === 'paid') return 'up';
    if (status === 'partially_refunded') return 'warn';
    return 'down';
  }

  let canViewTransactions = $derived(role === 'analyst' || role === 'admin');
  let hasGrowth = $derived(
    metrics.revenueGrowthPct !== null && metrics.revenueGrowthPct !== undefined
  );
  let growthBadgeText = $derived(
    hasGrowth
      ? `${metrics.revenueGrowthPct > 0 ? '+' : ''}${metrics.revenueGrowthPct}% vs prior ${metrics.trailingWindowDays}d`
      : 'No prior window'
  );
  let growthBadgeType = $derived(
    !hasGrowth ? 'neutral' : metrics.revenueGrowthPct >= 0 ? 'up' : 'down'
  );
</script>

<div class="view-content">
  <!-- Top Statbar -->
  <div class="statbar">
    <MetricCard
      label="Gross Revenue"
      value={formatCurrency(metrics.grossRevenue)}
      subtext="Settled order volume"
      badgeText={growthBadgeText}
      badgeType={growthBadgeType}
    />
    <MetricCard
      label="Total Orders"
      value={metrics.totalOrders || 0}
      subtext="{metrics.paidOrders || 0} settled transactions"
      badgeText="{metrics.paidPct || 0}% paid"
      badgeType="neutral"
    />
    <MetricCard
      label="Average Order Value"
      value={formatCurrency(metrics.aov)}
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
      <RevenueChart data={commercialDaily} {isDark} />
    </div>
    <div class="chart-col-side">
      <HealthDonut
        paidCount={metrics.paidOrders || 0}
        partiallyRefundedCount={metrics.partiallyRefundedOrders || 0}
        refundedCount={metrics.refundedOrders || 0}
        totalCount={metrics.totalOrders || 0}
        grossRevenue={metrics.grossRevenue || 0}
        aov={metrics.aov || 0}
        {isDark}
      />
    </div>
  </div>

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
