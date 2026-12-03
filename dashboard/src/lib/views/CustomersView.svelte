<script>
  import EChart from '../components/EChart.svelte';
  import Pagination from '../components/Pagination.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { downloadCsv } from '../csv.js';
  import { viewFilters } from '../filterStore.svelte.js';
  import { escapeHtml, formatAxisCurrency, formatCurrency, formatDate, formatNumber } from '../format.js';

  let { customers = [], isDark = true } = $props();

  const RFM_SEGMENTS = ['Champions', 'Loyalists', 'Potential', 'At-Risk', 'Churned'];
  const SEGMENT_BADGES = {
    Champions: 'up',
    Loyalists: 'up',
    Potential: 'neutral',
    'At-Risk': 'warn',
    Churned: 'down',
  };

  const filters = viewFilters.customers;
  let selectedCohort = $derived(filters.selectedCohort);
  let sortBy = $derived(filters.sortBy);
  let segmentFilter = $derived(filters.segmentFilter);
  let searchQuery = $derived(filters.searchQuery);
  let currentPage = $derived(filters.currentPage);
  const pageSize = 12;

  function formatRecency(val) {
    if (val === null || val === undefined || val === '') return '-';
    const n = Number(val);
    return Number.isFinite(n) ? `${n}d` : '-';
  }

  function formatRfmScore(cust) {
    if (cust?.r_score == null || cust?.f_score == null || cust?.m_score == null) return '-';
    return `${Number(cust.r_score)}-${Number(cust.f_score)}-${Number(cust.m_score)}`;
  }

  function segmentBadge(segment) {
    return SEGMENT_BADGES[segment] ?? 'neutral';
  }

  const availableCohorts = $derived.by(() => {
    const cohorts = new Set();
    for (const c of customers) {
      if (c.acquisition_cohort) cohorts.add(String(c.acquisition_cohort));
    }
    return Array.from(cohorts).sort((a, b) => b.localeCompare(a));
  });

  const cohortScopedCustomers = $derived.by(() => {
    if (selectedCohort === 'all') return customers;
    return customers.filter((c) => String(c.acquisition_cohort || '') === selectedCohort);
  });

  const segmentStats = $derived.by(() => {
    const map = Object.fromEntries(
      RFM_SEGMENTS.map((seg) => [seg, { segment: seg, count: 0, spend: 0 }])
    );
    for (const c of cohortScopedCustomers) {
      const seg = c?.rfm_segment;
      if (!map[seg]) continue;
      map[seg].count += 1;
      map[seg].spend += Number(c.lifetime_spend) || 0;
    }
    return RFM_SEGMENTS.map((seg) => map[seg]);
  });

  const segmentCounts = $derived.by(() => {
    const counts = {};
    for (const row of segmentStats) counts[row.segment] = row.count;
    return counts;
  });

  const rfmOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = segmentStats;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 48, right: 24, bottom: 44, left: 16, containLabel: true },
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
          return [
            `<div style="font-weight:600;margin-bottom:4px;">${escapeHtml(row.segment)}</div>`,
            `<div>Customers: ${formatNumber(row.count)}</div>`,
            `<div>Lifetime Spend: ${escapeHtml(formatCurrency(row.spend))}</div>`,
          ].join('');
        },
      },
      xAxis: [
        {
          type: 'value',
          name: 'Lifetime Spend',
          nameLocation: 'middle',
          nameGap: 24,
          position: 'bottom',
          nameTextStyle: { color: c.faint, fontSize: 11 },
          splitNumber: 4,
          axisLabel: { color: c.faint, fontSize: 11, formatter: (val) => formatAxisCurrency(val) },
          splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
        },
        {
          type: 'value',
          name: 'Customers',
          nameLocation: 'middle',
          nameGap: 24,
          position: 'top',
          minInterval: 1,
          nameTextStyle: { color: c.faint, fontSize: 11 },
          splitNumber: 4,
          axisLabel: { color: c.faint, fontSize: 11 },
          splitLine: { show: false },
        },
      ],
      yAxis: {
        type: 'category',
        inverse: true,
        data: rows.map((r) => r.segment),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11.5 },
      },
      series: [
        {
          name: 'Lifetime Spend',
          type: 'bar',
          xAxisIndex: 0,
          barWidth: 10,
          barGap: '28%',
          barCategoryGap: '34%',
          data: rows.map((r) => Number(r.spend.toFixed(2))),
          itemStyle: { color: c.primary, borderRadius: [0, 4, 4, 0] },
        },
        {
          name: 'Customers',
          type: 'bar',
          xAxisIndex: 1,
          barWidth: 10,
          barGap: '28%',
          barCategoryGap: '34%',
          data: rows.map((r) => r.count),
          itemStyle: { color: c.up, borderRadius: [0, 4, 4, 0] },
        },
      ],
    };
  });

  const filteredCustomers = $derived.by(() => {
    let result = cohortScopedCustomers;
    if (segmentFilter !== 'all') {
      result = result.filter((c) => c.rfm_segment === segmentFilter);
    }

    const q = searchQuery.trim().toLowerCase();
    if (q) {
      result = result.filter(
        (c) =>
          String(c.customer_id ?? '').toLowerCase().includes(q) ||
          String(c.customer_email || '').toLowerCase().includes(q) ||
          String(c.rfm_segment || '').toLowerCase().includes(q)
      );
    }

    const list = [...result];
    if (sortBy === 'lifetime_orders') {
      list.sort(
        (a, b) =>
          (Number(b.lifetime_orders) || 0) - (Number(a.lifetime_orders) || 0) ||
          (Number(b.lifetime_spend) || 0) - (Number(a.lifetime_spend) || 0)
      );
    } else if (sortBy === 'recency_days') {
      list.sort((a, b) => (Number(a.recency_days) || 0) - (Number(b.recency_days) || 0));
    } else if (sortBy === 'rfm_total') {
      list.sort((a, b) => {
        const sa = (Number(a.r_score) || 0) + (Number(a.f_score) || 0) + (Number(a.m_score) || 0);
        const sb = (Number(b.r_score) || 0) + (Number(b.f_score) || 0) + (Number(b.m_score) || 0);
        return sb - sa || (Number(b.lifetime_spend) || 0) - (Number(a.lifetime_spend) || 0);
      });
    } else {
      list.sort((a, b) => (Number(b.lifetime_spend) || 0) - (Number(a.lifetime_spend) || 0));
    }
    return list;
  });

  const totalPages = $derived(Math.ceil(filteredCustomers.length / pageSize) || 1);
  const safePage = $derived(Math.min(currentPage, totalPages));
  const paginatedCustomers = $derived.by(() => {
    const start = (safePage - 1) * pageSize;
    return filteredCustomers.slice(start, start + pageSize);
  });

  function exportCustomersCsv() {
    downloadCsv(
      `customers-${selectedCohort}-${segmentFilter}.csv`,
      [
        { label: 'customer_id', key: 'customer_id' },
        { label: 'customer_email', key: 'customer_email' },
        { label: 'rfm_segment', key: 'rfm_segment' },
        { label: 'r_score', key: 'r_score' },
        { label: 'f_score', key: 'f_score' },
        { label: 'm_score', key: 'm_score' },
        { label: 'recency_days', key: 'recency_days' },
        { label: 'acquisition_cohort', key: 'acquisition_cohort' },
        { label: 'first_order_date', key: 'first_order_date' },
        { label: 'last_order_date', key: 'last_order_date' },
        { label: 'lifetime_orders', key: 'lifetime_orders' },
        { label: 'lifetime_spend', value: (r) => Number(r.lifetime_spend || 0).toFixed(2) },
      ],
      filteredCustomers
    );
  }
</script>

<div class="view-content">
  <div class="view-toolbar">
    <div class="toolbar-meta">
      {selectedCohort === 'all'
        ? `All cohorts (${formatNumber(cohortScopedCustomers.length)} customers)`
        : `Cohort ${selectedCohort} (${formatNumber(cohortScopedCustomers.length)} customers)`}
    </div>
    <div class="toolbar-controls">
      <label class="filter-field" for="cust-cohort">
        <span class="filter-label">Cohort</span>
        <select
          id="cust-cohort"
          class="filter-select"
          bind:value={filters.selectedCohort}
          onchange={() => (filters.currentPage = 1)}
        >
          <option value="all">All Cohorts</option>
          {#each availableCohorts as c}
            <option value={c}>{c}</option>
          {/each}
        </select>
      </label>

      <label class="filter-field" for="cust-sort">
        <span class="filter-label">Sort</span>
        <select
          id="cust-sort"
          class="filter-select"
          bind:value={filters.sortBy}
          onchange={() => (filters.currentPage = 1)}
        >
          <option value="lifetime_spend">Lifetime Spend</option>
          <option value="lifetime_orders">Orders</option>
          <option value="recency_days">Most Recent</option>
          <option value="rfm_total">RFM Total</option>
        </select>
      </label>
    </div>
  </div>

  <div class="glass-panel chart-panel">
    <div class="section-head">
      <div>
        <h2 class="table-title">RFM Segment Distribution</h2>
        <p class="view-sub">Customer count and lifetime spend across RFM tiers (<code>dim_customers.parquet</code>)</p>
      </div>
    </div>
    {#if cohortScopedCustomers.length === 0}
      <div class="empty-state">No customers match the selected acquisition cohort.</div>
    {:else}
      <EChart option={rfmOption} height="320px" {isDark} />
    {/if}
  </div>

  <div class="table-card">
    <div class="table-header">
      <h2 class="table-title">Customer Directory</h2>
      <div class="table-actions">
        <input
          type="text"
          class="search-input"
          placeholder="Search customer ID, email, or segment..."
          bind:value={filters.searchQuery}
          oninput={() => (filters.currentPage = 1)}
        />
        <div class="status-pills">
          <button
            type="button"
            class="pill-btn {segmentFilter === 'all' ? 'active' : ''}"
            onclick={() => {
              filters.segmentFilter = 'all';
              filters.currentPage = 1;
            }}
          >
            All ({cohortScopedCustomers.length})
          </button>
          {#each RFM_SEGMENTS as seg}
            <button
              type="button"
              class="pill-btn {segmentFilter === seg ? 'active' : ''}"
              onclick={() => {
                filters.segmentFilter = seg;
                filters.currentPage = 1;
              }}
            >
              {seg} ({segmentCounts[seg] || 0})
            </button>
          {/each}
        </div>
        <button
          type="button"
          class="export-btn"
          disabled={filteredCustomers.length === 0}
          onclick={exportCustomersCsv}
        >
          Export CSV
        </button>
      </div>
    </div>

    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Customer</th>
            <th>Segment</th>
            <th>RFM</th>
            <th>Cohort</th>
            <th>First Order</th>
            <th>Last Order</th>
            <th class="th-num">Recency</th>
            <th class="th-num">Orders</th>
            <th class="th-num">Lifetime Spend</th>
          </tr>
        </thead>
        <tbody>
          {#each paginatedCustomers as cust}
            <tr>
              <td>
                <div class="cust-cell">
                  <span class="cust-email">{cust.customer_email || '-'}</span>
                  <span class="cust-id num">#{cust.customer_id}</span>
                </div>
              </td>
              <td>
                <span class="badge badge--{segmentBadge(cust.rfm_segment)}">
                  {cust.rfm_segment || '-'}
                </span>
              </td>
              <td class="num">{formatRfmScore(cust)}</td>
              <td class="num">{cust.acquisition_cohort || '-'}</td>
              <td>{formatDate(cust.first_order_date)}</td>
              <td>{formatDate(cust.last_order_date)}</td>
              <td class="num-cell num">{formatRecency(cust.recency_days)}</td>
              <td class="num-cell num">{formatNumber(cust.lifetime_orders)}</td>
              <td class="num-cell num font-semibold">{formatCurrency(cust.lifetime_spend)}</td>
            </tr>
          {/each}
          {#if paginatedCustomers.length === 0}
            <tr>
              <td colspan="9" class="empty-state">No customers match the active filters.</td>
            </tr>
          {/if}
        </tbody>
      </table>
    </div>

    <Pagination
      currentPage={safePage}
      {totalPages}
      totalItems={filteredCustomers.length}
      {pageSize}
      itemLabel="customers"
      onPageChange={(p) => (filters.currentPage = p)}
    />
  </div>
</div>

<style>
  .chart-panel {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .view-sub {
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
</style>
