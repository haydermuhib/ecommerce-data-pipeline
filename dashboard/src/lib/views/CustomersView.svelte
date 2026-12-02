<script>
  import EChart from '../components/EChart.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { downloadCsv } from '../csv.js';

  let {
    customers = [],
    isDark = true,
    filters = $bindable({
      selectedCohort: 'all',
      sortBy: 'lifetime_spend',
      segmentFilter: 'all',
      searchQuery: '',
      currentPage: 1,
    }),
  } = $props();

  const RFM_SEGMENTS = ['Champions', 'Loyalists', 'Potential', 'At-Risk', 'Churned'];
  const SEGMENT_BADGES = {
    Champions: 'up',
    Loyalists: 'up',
    Potential: 'neutral',
    'At-Risk': 'warn',
    Churned: 'down',
  };

  let selectedCohort = $derived(filters.selectedCohort ?? 'all');
  let sortBy = $derived(filters.sortBy ?? 'lifetime_spend');
  let searchQuery = $derived(filters.searchQuery ?? '');
  let segmentFilter = $derived(filters.segmentFilter ?? 'all');
  let currentPage = $derived(filters.currentPage ?? 1);
  const pageSize = 12;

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

  function formatDate(val) {
    if (val === null || val === undefined || val === '') return '-';
    const parsed =
      typeof val === 'bigint' || typeof val === 'number' || /^\d+$/.test(String(val))
        ? new Date(Number(val))
        : new Date(val);
    if (Number.isNaN(parsed.getTime())) return '-';
    return parsed.toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  }

  function formatRecency(val) {
    if (val === null || val === undefined || val === '') return '-';
    const n = Number(val);
    return Number.isFinite(n) ? `${n}d` : '-';
  }

  function formatRfmScore(cust) {
    if (
      cust?.r_score === null ||
      cust?.r_score === undefined ||
      cust?.f_score === null ||
      cust?.f_score === undefined ||
      cust?.m_score === null ||
      cust?.m_score === undefined
    ) {
      return '-';
    }
    return `${Number(cust.r_score)}-${Number(cust.f_score)}-${Number(cust.m_score)}`;
  }

  function segmentBadge(segment) {
    return SEGMENT_BADGES[segment] ?? 'neutral';
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  let availableCohorts = $derived.by(() => {
    const cohorts = new Set();
    for (const c of customers) {
      if (c.acquisition_cohort) cohorts.add(String(c.acquisition_cohort));
    }
    return Array.from(cohorts).sort((a, b) => b.localeCompare(a));
  });

  let cohortScopedCustomers = $derived.by(() => {
    if (selectedCohort === 'all') return customers;
    return customers.filter((c) => String(c.acquisition_cohort || '') === selectedCohort);
  });

  let segmentStats = $derived.by(() => {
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

  let segmentCounts = $derived.by(() => {
    const counts = {};
    for (const row of segmentStats) {
      counts[row.segment] = row.count;
    }
    return counts;
  });

  let rfmOption = $derived.by(() => {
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
          const item = params?.[0];
          if (!item) return '';
          const row = rows[item.dataIndex];
          if (!row) return '';
          return [
            `<div style="font-weight:600;margin-bottom:4px;">${escapeHtml(row.segment)}</div>`,
            `<div>Customers: ${row.count.toLocaleString()}</div>`,
            `<div>Lifetime Spend: ${formatCurrency(row.spend)}</div>`,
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
          axisLabel: {
            color: c.faint,
            fontSize: 11,
            formatter: (val) => formatAxisCurrency(val),
          },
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
          axisLabel: {
            color: c.faint,
            fontSize: 11,
          },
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
          itemStyle: {
            color: c.primary,
            borderRadius: [0, 4, 4, 0],
          },
        },
        {
          name: 'Customers',
          type: 'bar',
          xAxisIndex: 1,
          barWidth: 10,
          barGap: '28%',
          barCategoryGap: '34%',
          data: rows.map((r) => r.count),
          itemStyle: {
            color: c.up,
            borderRadius: [0, 4, 4, 0],
          },
        },
      ],
    };
  });

  let filteredCustomers = $derived.by(() => {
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
      list.sort((a, b) => (Number(b.lifetime_orders) || 0) - (Number(a.lifetime_orders) || 0) || (Number(b.lifetime_spend) || 0) - (Number(a.lifetime_spend) || 0));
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

  let totalPages = $derived(Math.ceil(filteredCustomers.length / pageSize) || 1);
  let safePage = $derived(Math.min(currentPage, totalPages));
  let paginatedCustomers = $derived.by(() => {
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
        { label: 'lifetime_spend', key: 'lifetime_spend' },
      ],
      filteredCustomers
    );
  }
</script>

<div class="view-content">
  <div class="view-toolbar" style="margin-bottom: 0;">
    <div class="toolbar-meta">
      {selectedCohort === 'all'
        ? `All cohorts (${cohortScopedCustomers.length.toLocaleString()} customers)`
        : `Cohort ${selectedCohort} (${cohortScopedCustomers.length.toLocaleString()} customers)`}
    </div>
    <div class="toolbar-controls">
      <label class="filter-field" for="cust-cohort">
        <span class="filter-label">Cohort</span>
        <select
          id="cust-cohort"
          class="filter-select"
          bind:value={filters.selectedCohort}
          onchange={() => {
            filters.currentPage = 1;
          }}
        >
          <option value="all">All Cohorts</option>
          {#each availableCohorts as ch}
            <option value={ch}>{ch}</option>
          {/each}
        </select>
      </label>

      <label class="filter-field" for="cust-sort">
        <span class="filter-label">Sort</span>
        <select
          id="cust-sort"
          class="filter-select"
          bind:value={filters.sortBy}
          onchange={() => {
            filters.currentPage = 1;
          }}
        >
          <option value="lifetime_spend">Lifetime Spend</option>
          <option value="lifetime_orders">Order Count</option>
          <option value="recency_days">Most Recent</option>
          <option value="rfm_total">RFM Total Score</option>
        </select>
      </label>
    </div>
  </div>

  <div class="glass-panel chart-panel">
    <div class="customers-head">
      <div>
        <h2 class="view-title">RFM Segment Distribution</h2>
        <p class="view-sub">
          Customer count and lifetime spend by DuckDB RFM tier (<code>dim_customers.parquet</code>)
        </p>
      </div>

      <div class="chart-legend">
        <span class="legend-item">
          <span class="legend-swatch swatch-spend"></span>
          Lifetime Spend
        </span>
        <span class="legend-item">
          <span class="legend-swatch swatch-count"></span>
          Customers
        </span>
      </div>
    </div>

    {#if customers.length === 0}
      <div class="empty-state">No customer segmentation data available yet.</div>
    {:else}
      <EChart option={rfmOption} height="320px" {isDark} />
    {/if}
  </div>

  <div class="glass-panel customers-view">
    <div class="customers-head">
      <div>
        <h2 class="view-title">Customer Dimension</h2>
        <p class="view-sub">
          RFM scores, recency, and lifetime spend (<code>dim_customers.parquet</code>)
        </p>
      </div>

      <div class="filters-row">
        <div class="search-input-wrap">
          <input
            type="text"
            placeholder="Search customer email or ID..."
            bind:value={filters.searchQuery}
            oninput={() => {
              filters.currentPage = 1;
            }}
            class="search-input"
          />
        </div>

        <div class="status-pills">
          <button
            type="button"
            class="pill-btn"
            class:is-active={segmentFilter === 'all'}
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
              class="pill-btn"
              class:is-active={segmentFilter === seg}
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
          class="btn"
          disabled={filteredCustomers.length === 0}
          onclick={exportCustomersCsv}
        >
          Export CSV
        </button>
      </div>
    </div>

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>Customer email</th>
            <th>RFM Segment</th>
            <th>R/F/M</th>
            <th class="th-num">Recency</th>
            <th>Cohort</th>
            <th>First purchase</th>
            <th>Last purchase</th>
            <th class="th-num">Orders</th>
            <th class="th-num">Lifetime spend</th>
          </tr>
        </thead>
        <tbody>
          {#each paginatedCustomers as c}
            <tr>
              <td>
                <div class="cust-info">
                  <span class="cust-email">{c.customer_email || 'Guest'}</span>
                  <span class="cust-sub num">ID: {c.customer_id ?? '-'}</span>
                </div>
              </td>
              <td>
                <span class="badge badge--{segmentBadge(c.rfm_segment)}">
                  {c.rfm_segment || '-'}
                </span>
              </td>
              <td>
                <span class="cohort-tag num">{formatRfmScore(c)}</span>
              </td>
              <td class="num-cell num">{formatRecency(c.recency_days)}</td>
              <td>
                <span class="cohort-tag num">{c.acquisition_cohort || '-'}</span>
              </td>
              <td>{formatDate(c.first_order_date)}</td>
              <td>{formatDate(c.last_order_date)}</td>
              <td class="num-cell num font-semibold">
                {(Number(c.lifetime_orders) || 0).toLocaleString()}
              </td>
              <td class="num-cell num font-semibold">{formatCurrency(c.lifetime_spend)}</td>
            </tr>
          {/each}
          {#if paginatedCustomers.length === 0}
            <tr>
              <td colspan="9" class="empty-state">No matching customer records found.</td>
            </tr>
          {/if}
        </tbody>
      </table>
    </div>

    <div class="pagination-footer">
      <div class="page-count num">
        Showing {paginatedCustomers.length} of {filteredCustomers.length} customers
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

  .chart-panel,
  .customers-view {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .customers-head {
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

  .chart-legend {
    display: flex;
    align-items: center;
    gap: 14px;
    font-size: 12px;
    color: var(--muted);
  }

  .legend-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }

  .legend-swatch {
    width: 10px;
    height: 10px;
    border-radius: 2px;
  }

  .swatch-spend {
    background: var(--primary);
  }

  .swatch-count {
    background: var(--up);
  }

  .filters-row {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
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
    width: 220px;
    transition: border-color 0.15s ease;
  }

  .search-input:focus {
    border-color: var(--primary);
  }

  .status-pills {
    display: inline-flex;
    flex-wrap: wrap;
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--r-xs);
    padding: 2px;
    gap: 2px;
  }

  .pill-btn {
    border: none;
    background: transparent;
    color: var(--muted);
    font-family: var(--font);
    font-size: 11.5px;
    font-weight: 500;
    padding: 4px 10px;
    border-radius: var(--r-xs);
    cursor: pointer;
    transition: background-color 0.15s ease, color 0.15s ease;
  }

  .pill-btn:hover {
    background: var(--surface-hover);
  }

  .pill-btn.is-active {
    background: var(--text);
    color: var(--bg);
  }

  .cust-info {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .cust-email {
    font-weight: 500;
  }

  .cust-sub {
    font-size: 11px;
    color: var(--faint);
  }

  .cohort-tag {
    font-size: 11.5px;
    padding: 2px 6px;
    border-radius: var(--r-xs);
    background: var(--surface-hover);
    color: var(--muted);
    border: 1px solid var(--line);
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
