<script>
  import Pagination from './Pagination.svelte';
  import { viewFilters } from '../filterStore.svelte.js';
  import { formatCurrency, formatNumber } from '../format.js';

  let {
    selectedCohort = '',
    orders = [],
    onClose,
  } = $props();

  const drillFilters = viewFilters.cohortDrilldown;
  let selectedMonthNum = $derived(drillFilters.selectedMonthNum);
  let drillSearch = $derived(drillFilters.drillSearch);
  let drillPage = $derived(drillFilters.drillPage);
  const drillPageSize = 8;

  function toMonthIndex(ym) {
    const parts = String(ym || '').split('-');
    const year = Number(parts[0]);
    const month = Number(parts[1]);
    if (!Number.isFinite(year) || !Number.isFinite(month)) return null;
    return year * 12 + (month - 1);
  }

  const cohortDrilldown = $derived.by(() => {
    if (!selectedCohort || orders.length === 0) {
      return { allCustomers: [], filteredCustomers: [], availableMonths: [], multiMonthCount: 0 };
    }

    const firstMonthByCustomer = new Map();
    for (const ord of orders) {
      if (ord.customer_id == null || !ord.order_month) continue;
      const cid = String(ord.customer_id);
      const ym = String(ord.order_month);
      const prev = firstMonthByCustomer.get(cid);
      if (!prev || ym < prev) firstMonthByCustomer.set(cid, ym);
    }

    const selectedBaseIdx = toMonthIndex(selectedCohort);
    const byCustomer = new Map();
    const monthNumSet = new Set();

    for (const ord of orders) {
      if (ord.customer_id == null || ord.financial_status !== 'paid') continue;
      const cid = String(ord.customer_id);
      if (firstMonthByCustomer.get(cid) !== selectedCohort) continue;

      const ordIdx = toMonthIndex(ord.order_month);
      if (selectedBaseIdx === null || ordIdx === null) continue;
      const monthNum = ordIdx - selectedBaseIdx;
      if (monthNum < 0) continue;

      monthNumSet.add(monthNum);
      let entry = byCustomer.get(cid);
      if (!entry) {
        entry = {
          customer_id: cid,
          customer_email: ord.customer_email || 'Guest',
          monthSet: new Set(),
          paidOrders: 0,
          totalSpend: 0,
        };
        byCustomer.set(cid, entry);
      }
      entry.monthSet.add(monthNum);
      entry.paidOrders += 1;
      entry.totalSpend += Number(ord.total_amount) || 0;
    }

    const allCustomers = Array.from(byCustomer.values())
      .map((entry) => ({
        customer_id: entry.customer_id,
        customer_email: entry.customer_email,
        activeMonths: Array.from(entry.monthSet).sort((a, b) => a - b),
        paidOrders: entry.paidOrders,
        totalSpend: entry.totalSpend,
      }))
      .sort(
        (a, b) =>
          b.activeMonths.length - a.activeMonths.length ||
          b.paidOrders - a.paidOrders ||
          b.totalSpend - a.totalSpend ||
          a.customer_id.localeCompare(b.customer_id)
      );

    const multiMonthCount = allCustomers.filter((c) => c.activeMonths.length > 1).length;
    const availableMonths = Array.from(monthNumSet).sort((a, b) => a - b);

    let filtered = allCustomers;
    if (selectedMonthNum !== 'all') {
      const targetM = Number(selectedMonthNum);
      filtered = filtered.filter((c) => c.activeMonths.includes(targetM));
    }

    const q = drillSearch.trim().toLowerCase();
    if (q) {
      filtered = filtered.filter(
        (c) => c.customer_id.toLowerCase().includes(q) || c.customer_email.toLowerCase().includes(q)
      );
    }

    return { allCustomers, filteredCustomers: filtered, availableMonths, multiMonthCount };
  });

  const drillTotalPages = $derived(
    Math.ceil(cohortDrilldown.filteredCustomers.length / drillPageSize) || 1
  );
  const safeDrillPage = $derived(Math.min(drillPage, drillTotalPages));
  const paginatedDrillCustomers = $derived.by(() => {
    const start = (safeDrillPage - 1) * drillPageSize;
    return cohortDrilldown.filteredCustomers.slice(start, start + drillPageSize);
  });
</script>

<div class="drilldown-panel">
  <div class="table-header">
    <div>
      <h3 class="table-title">
        Cohort {selectedCohort} Buyers
        <span class="badge badge--neutral num" style="margin-left: 6px;">
          {cohortDrilldown.multiMonthCount} repeat across months
        </span>
      </h3>
      <p class="drill-sub">
        Click any heatmap cell to inspect repeat buyer overlap across M0, M1, M2...
      </p>
    </div>

    <div class="table-actions">
      <input
        type="text"
        class="search-input"
        placeholder="Filter customer ID or email..."
        bind:value={drillFilters.drillSearch}
        oninput={() => (drillFilters.drillPage = 1)}
      />
      <select
        class="filter-select"
        bind:value={drillFilters.selectedMonthNum}
        onchange={() => (drillFilters.drillPage = 1)}
      >
        <option value="all">All Months</option>
        {#each cohortDrilldown.availableMonths as m}
          <option value={String(m)}>M{m}</option>
        {/each}
      </select>
      <button type="button" class="export-btn" onclick={onClose}>Close</button>
    </div>
  </div>

  <div class="table-wrap">
    <table class="data-table">
      <thead>
        <tr>
          <th>Customer</th>
          <th>Active Months</th>
          <th class="th-num">Paid Orders</th>
          <th class="th-num">Cohort Spend</th>
        </tr>
      </thead>
      <tbody>
        {#each paginatedDrillCustomers as cust}
          <tr>
            <td>
              <div class="cust-cell">
                <span class="cust-email">{cust.customer_email}</span>
                <span class="cust-id num">#{cust.customer_id}</span>
              </div>
            </td>
            <td>
              <div class="month-badges">
                {#each cust.activeMonths as m}
                  <span class="badge badge--{m === 0 ? 'neutral' : 'up'} num">M{m}</span>
                {/each}
              </div>
            </td>
            <td class="num-cell num">{formatNumber(cust.paidOrders)}</td>
            <td class="num-cell num font-semibold">{formatCurrency(cust.totalSpend)}</td>
          </tr>
        {/each}
        {#if paginatedDrillCustomers.length === 0}
          <tr>
            <td colspan="4" class="empty-state">No cohort buyers match the active filters.</td>
          </tr>
        {/if}
      </tbody>
    </table>
  </div>

  <Pagination
    currentPage={safeDrillPage}
    totalPages={drillTotalPages}
    totalItems={cohortDrilldown.filteredCustomers.length}
    pageSize={drillPageSize}
    itemLabel="buyers"
    onPageChange={(p) => (drillFilters.drillPage = p)}
  />
</div>

<style>
  .drilldown-panel {
    margin-top: 16px;
    border: 1px solid var(--line);
    border-radius: var(--r);
    background: var(--bg);
    overflow: hidden;
  }

  .drill-sub {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--faint);
  }

  .cust-cell {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .cust-email {
    font-weight: 500;
  }

  .cust-id {
    font-size: 11px;
    color: var(--faint);
  }

  .month-badges {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
</style>
