<script>
  import MetricCard from '../components/MetricCard.svelte';
  import OrdersCharts from '../components/OrdersCharts.svelte';
  import Pagination from '../components/Pagination.svelte';
  import { downloadCsv } from '../csv.js';
  import { viewFilters } from '../filterStore.svelte.js';
  import { formatCurrency, formatDate, formatNumber, toDate } from '../format.js';

  let { orders = [], isDark = true } = $props();

  const filters = viewFilters.orders;
  let selectedMonth = $derived(filters.selectedMonth);
  let selectedRegion = $derived(filters.selectedRegion);
  let statusFilter = $derived(filters.statusFilter);
  let searchQuery = $derived(filters.searchQuery);
  let currentPage = $derived(filters.currentPage);
  const pageSize = 12;

  function formatRegionLabel(ord) {
    if (ord.province && ord.province !== 'Unknown') return ord.province;
    if (ord.province_code && ord.province_code !== '--') return ord.province_code;
    return 'Unknown';
  }

  function statusBadge(status) {
    if (status === 'paid') return 'up';
    if (status === 'partially_refunded') return 'warn';
    return 'down';
  }

  const availableMonths = $derived.by(() => {
    const months = new Set();
    for (const o of orders) {
      if (o.order_month) months.add(String(o.order_month));
    }
    return Array.from(months).sort((a, b) => b.localeCompare(a));
  });

  const availableRegions = $derived.by(() => {
    const regions = new Set();
    for (const o of orders) {
      regions.add(formatRegionLabel(o));
    }
    return Array.from(regions).sort((a, b) => a.localeCompare(b));
  });

  const scopedOrders = $derived.by(() => {
    let result = orders;
    if (selectedMonth !== 'all') {
      result = result.filter((o) => String(o.order_month || '') === selectedMonth);
    }
    if (selectedRegion !== 'all') {
      result = result.filter((o) => formatRegionLabel(o) === selectedRegion);
    }
    if (statusFilter !== 'all') {
      result = result.filter((o) => o.financial_status === statusFilter);
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      result = result.filter(
        (o) =>
          String(o.order_id).includes(q) ||
          String(o.customer_id ?? '').toLowerCase().includes(q) ||
          String(o.customer_email || '').toLowerCase().includes(q)
      );
    }
    return result;
  });

  const firstPaidOrderByCustomer = $derived.by(() => {
    const firstMap = new Map();
    for (const o of orders) {
      if (o.financial_status !== 'paid' || o.customer_id == null) continue;
      const cid = String(o.customer_id);
      const ts = toDate(o.order_timestamp)?.getTime() ?? 0;
      const oid = String(o.order_id);
      const prev = firstMap.get(cid);
      if (!prev || ts < prev.ts || (ts === prev.ts && oid < prev.oid)) {
        firstMap.set(cid, { ts, oid });
      }
    }
    return firstMap;
  });

  const orderSummaryStats = $derived.by(() => {
    let totalItems = 0;
    let multiItemOrders = 0;
    let paidRevenue = 0;
    let paidOrders = 0;
    let repeatRevenue = 0;
    let newRevenue = 0;

    for (const o of scopedOrders) {
      const items = Number(o.item_count) || 0;
      totalItems += items;
      if (items >= 2) multiItemOrders += 1;

      if (o.financial_status === 'paid') {
        const net = Number(o.net_revenue) || 0;
        paidRevenue += net;
        paidOrders += 1;
        const cid = o.customer_id != null ? String(o.customer_id) : null;
        const first = cid ? firstPaidOrderByCustomer.get(cid) : null;
        if (first && first.oid !== String(o.order_id)) {
          repeatRevenue += net;
        } else {
          newRevenue += net;
        }
      }
    }

    return {
      totalCount: scopedOrders.length,
      paidOrders,
      paidRevenue,
      avgItems: scopedOrders.length > 0 ? totalItems / scopedOrders.length : 0,
      multiItemPct: scopedOrders.length > 0 ? Math.round((multiItemOrders / scopedOrders.length) * 100) : 0,
      repeatRevenue,
      newRevenue,
      repeatSharePct: paidRevenue > 0 ? Math.round((repeatRevenue / paidRevenue) * 100) : 0,
    };
  });

  const totalPages = $derived(Math.ceil(scopedOrders.length / pageSize) || 1);
  const safePage = $derived(Math.min(currentPage, totalPages));
  const paginatedOrders = $derived.by(() => {
    const start = (safePage - 1) * pageSize;
    return scopedOrders.slice(start, start + pageSize);
  });

  function exportOrdersCsv() {
    downloadCsv(
      `orders-${selectedMonth}-${selectedRegion}.csv`,
      [
        { label: 'order_id', key: 'order_id' },
        { label: 'customer_id', key: 'customer_id' },
        { label: 'customer_email', key: 'customer_email' },
        { label: 'order_timestamp', key: 'order_timestamp' },
        { label: 'order_month', key: 'order_month' },
        { label: 'province', key: 'province' },
        { label: 'province_code', key: 'province_code' },
        { label: 'transit_days', key: 'transit_days' },
        { label: 'financial_status', key: 'financial_status' },
        { label: 'item_count', key: 'item_count' },
        { label: 'total_amount', key: 'total_amount' },
        { label: 'net_revenue', key: 'net_revenue' },
      ],
      scopedOrders
    );
  }
</script>

<div class="view-content">
  <div class="view-toolbar" style="margin-bottom: 0;">
    <div class="toolbar-meta">
      Showing {formatNumber(scopedOrders.length)} of {formatNumber(orders.length)} orders
    </div>
    <div class="toolbar-controls">
      <label class="filter-field" for="orders-month">
        <span class="filter-label">Month</span>
        <select
          id="orders-month"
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

      <label class="filter-field" for="orders-region">
        <span class="filter-label">Region</span>
        <select
          id="orders-region"
          class="filter-select"
          bind:value={filters.selectedRegion}
          onchange={() => (filters.currentPage = 1)}
        >
          <option value="all">All Regions</option>
          {#each availableRegions as reg}
            <option value={reg}>{reg}</option>
          {/each}
        </select>
      </label>
    </div>
  </div>

  <div class="statbar" style="margin-bottom: 0;">
    <MetricCard
      label="Filtered Orders"
      value={formatNumber(orderSummaryStats.totalCount)}
      subtext="{orderSummaryStats.paidOrders} settled transactions"
      badgeText={selectedMonth === 'all' ? 'All Time' : selectedMonth}
      badgeType="neutral"
    />
    <MetricCard
      label="Settled Revenue"
      value={formatCurrency(orderSummaryStats.paidRevenue)}
      subtext="Paid order net volume"
      badgeText="Paid"
      badgeType="up"
    />
    <MetricCard
      label="Avg Items / Order"
      value={orderSummaryStats.totalCount > 0 ? orderSummaryStats.avgItems.toFixed(2) : '-'}
      subtext="{orderSummaryStats.multiItemPct}% multi-item baskets"
      badgeText="Basket"
      badgeType="neutral"
    />
    <MetricCard
      label="Repeat Buyer Revenue"
      value="{orderSummaryStats.repeatSharePct}%"
      subtext="{formatCurrency(orderSummaryStats.repeatRevenue)} repeat vs {formatCurrency(orderSummaryStats.newRevenue)} new"
      badgeText={orderSummaryStats.repeatSharePct >= 30 ? 'Repeat' : 'Acquisition'}
      badgeType="neutral"
    />
  </div>

  <OrdersCharts {scopedOrders} {isDark} />

  <div class="table-card">
    <div class="table-header">
      <div>
        <h2 class="table-title">Order Transactions</h2>
      </div>
      <div class="table-actions">
        <input
          type="text"
          class="search-input"
          placeholder="Search order, customer ID, or email..."
          bind:value={filters.searchQuery}
          oninput={() => (filters.currentPage = 1)}
        />
        <div class="status-pills">
          {#each [['all', 'All'], ['paid', 'Paid'], ['partially_refunded', 'Partial'], ['refunded', 'Refunded']] as [val, label]}
            <button
              type="button"
              class="pill-btn {statusFilter === val ? 'active' : ''}"
              onclick={() => {
                filters.statusFilter = val;
                filters.currentPage = 1;
              }}
            >
              {label}
            </button>
          {/each}
        </div>
        <button type="button" class="export-btn" disabled={scopedOrders.length === 0} onclick={exportOrdersCsv}>
          Export CSV
        </button>
      </div>
    </div>

    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Order ID</th>
            <th>Customer</th>
            <th>Timestamp</th>
            <th>Region</th>
            <th>Items</th>
            <th>Transit</th>
            <th>Status</th>
            <th class="th-num">Gross</th>
            <th class="th-num">Net Revenue</th>
          </tr>
        </thead>
        <tbody>
          {#each paginatedOrders as ord}
            <tr>
              <td class="num">#{ord.order_id}</td>
              <td>{ord.customer_email || 'Guest'}</td>
              <td>{formatDate(ord.order_timestamp)}</td>
              <td>{formatRegionLabel(ord)}</td>
              <td class="num">{ord.item_count ?? 0}</td>
              <td class="num">{ord.transit_days != null ? `${ord.transit_days}d` : '-'}</td>
              <td>
                <span class="badge badge--{statusBadge(ord.financial_status)}">
                  {ord.financial_status}
                </span>
              </td>
              <td class="num-cell num">{formatCurrency(ord.total_amount)}</td>
              <td class="num-cell num font-semibold">{formatCurrency(ord.net_revenue)}</td>
            </tr>
          {/each}
          {#if paginatedOrders.length === 0}
            <tr>
              <td colspan="9" class="empty-state">No orders match the active filters.</td>
            </tr>
          {/if}
        </tbody>
      </table>
    </div>

    <Pagination
      currentPage={safePage}
      {totalPages}
      totalItems={scopedOrders.length}
      {pageSize}
      itemLabel="orders"
      onPageChange={(p) => (filters.currentPage = p)}
    />
  </div>
</div>
