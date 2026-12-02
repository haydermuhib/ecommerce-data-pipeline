<script>
  import EChart from '../components/EChart.svelte';
  import { readChartColors } from '../chartTheme.js';

  let {
    cohortData = [],
    orders = [],
    role = 'viewer',
    isDark = true,
    filters = $bindable({
      metricMode: 'rate',
      windowFilter: 'all',
      selectedCohort: '',
      selectedMonthNum: 'all',
      drillSearch: '',
      drillPage: 1,
    }),
  } = $props();

  const drillPageSize = 8;

  let metricMode = $derived(filters.metricMode ?? 'rate');
  let windowFilter = $derived(filters.windowFilter ?? 'all');
  let selectedCohort = $derived(filters.selectedCohort ?? '');
  let selectedMonthNum = $derived(filters.selectedMonthNum ?? 'all');
  let drillSearch = $derived(filters.drillSearch ?? '');
  let drillPage = $derived(filters.drillPage ?? 1);

  let canDrillDown = $derived((role === 'analyst' || role === 'admin') && orders.length > 0);

  function formatCurrency(val) {
    return (
      '$' +
      Number(val || 0).toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })
    );
  }

  function toMonthIndex(ym) {
    const parts = String(ym || '').split('-');
    const year = Number(parts[0]);
    const month = Number(parts[1]);
    if (!Number.isFinite(year) || !Number.isFinite(month)) return null;
    return year * 12 + (month - 1);
  }

  let cohortSummary = $derived.by(() => {
    if (!cohortData || cohortData.length === 0) {
      return { cohorts: [], months: [], points: [], sizeByCohort: {} };
    }
    const cohortSet = new Set();
    const sizeByCohort = {};
    const cellByKey = new Map();
    let maxM = 0;
    let maxCalendarIdx = -Infinity;

    for (const row of cohortData) {
      cohortSet.add(row.cohort_month);
      sizeByCohort[row.cohort_month] = Number(row.cohort_size) || 0;
      const m = Number(row.month_number) || 0;
      if (m > maxM) maxM = m;

      const baseIdx = toMonthIndex(row.cohort_month);
      if (baseIdx !== null) {
        maxCalendarIdx = Math.max(maxCalendarIdx, baseIdx + m);
      }

      const pct = Number(((Number(row.retention_rate) || 0) * 100).toFixed(1));
      cellByKey.set(`${row.cohort_month}::${m}`, [
        pct,
        Number(row.active_customers) || 0,
      ]);
    }

    const allCohorts = Array.from(cohortSet).sort((a, b) => b.localeCompare(a));
    const cohorts = windowFilter === '6m' ? allCohorts.slice(0, 6) : allCohorts;
    const months = Array.from({ length: maxM + 1 }, (_, i) => `M${i}`);
    const points = [];
    let maxActive = 1;

    cohorts.forEach((cohortMonth, y) => {
      const size = sizeByCohort[cohortMonth] || 0;
      const baseIdx = toMonthIndex(cohortMonth);
      const maxElapsedM =
        baseIdx !== null && Number.isFinite(maxCalendarIdx)
          ? Math.min(maxM, Math.max(0, maxCalendarIdx - baseIdx))
          : maxM;

      for (let m = 0; m <= maxElapsedM; m += 1) {
        const match = cellByKey.get(`${cohortMonth}::${m}`);
        if (match) {
          maxActive = Math.max(maxActive, match[1]);
          points.push([m, y, match[0], match[1], size]);
        } else {
          points.push([m, y, 0, 0, size]);
        }
      }
    });

    return { cohorts, months, points, sizeByCohort, maxActive };
  });

  let heatmapOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const { cohorts, months, points, sizeByCohort, maxActive } = cohortSummary;

    return {
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      tooltip: {
        position: 'top',
        confine: true,
        backgroundColor: c.surface,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: { color: c.text, fontSize: 12 },
        formatter: (params) => {
          const val = params?.value;
          if (!Array.isArray(val)) return '';
          const [mIdx, cIdx, pct, active, size] = val;
          return `<div style="font-weight:600;">${cohorts[cIdx]} - ${months[mIdx]}</div><div>Retention: ${pct}% (${active} / ${size} buyers)</div>`;
        },
      },
      grid: { top: 20, right: 24, bottom: 56, left: 20, containLabel: true },
      xAxis: {
        type: 'category',
        data: months,
        axisLine: { lineStyle: { color: c.line } },
        axisLabel: { color: c.faint, fontSize: 12 },
        splitArea: { show: false },
      },
      yAxis: {
        type: 'category',
        data: cohorts.map((name) => `${name} (${sizeByCohort[name]})`),
        axisLine: { lineStyle: { color: c.line } },
        axisLabel: { color: c.faint, fontSize: 12 },
        splitArea: { show: false },
      },
      visualMap: {
        min: 0,
        max: metricMode === 'rate' ? 100 : maxActive,
        dimension: metricMode === 'rate' ? 2 : 3,
        calculable: false,
        orient: 'horizontal',
        left: 'center',
        bottom: 6,
        textStyle: { color: c.faint, fontSize: 11 },
        inRange: {
          color: isDark
            ? ['#18181b', '#0369a1', '#38bdf8']
            : ['#f0f9ff', '#38bdf8', '#0369a1'],
        },
      },
      series: [
        {
          type: 'heatmap',
          data: points,
          label: {
            show: true,
            color: c.text,
            textBorderColor: c.surface,
            textBorderWidth: 2,
            fontSize: 11,
            formatter: (params) =>
              metricMode === 'rate' ? `${params.value[2]}%` : `${params.value[3]}`,
          },
          itemStyle: {
            borderColor: c.line,
            borderWidth: 1,
            borderRadius: 3,
          },
        },
      ],
    };
  });

  function handleChartClick(params) {
    if (!canDrillDown) return;
    const val = params?.value;
    if (!Array.isArray(val)) return;
    const [m, y] = val;
    const cohort = cohortSummary.cohorts[y];
    if (!cohort) return;
    filters.selectedCohort = cohort;
    filters.selectedMonthNum = String(m);
    filters.drillSearch = '';
    filters.drillPage = 1;
  }

  let cohortDrilldown = $derived.by(() => {
    if (!canDrillDown || !selectedCohort) {
      return {
        allCustomers: [],
        filteredCustomers: [],
        availableMonths: [],
        multiMonthCount: 0,
      };
    }

    const firstMonthByCustomer = new Map();
    for (const ord of orders) {
      if (ord.customer_id == null || !ord.order_month) continue;
      const cid = String(ord.customer_id);
      const ym = String(ord.order_month);
      const prev = firstMonthByCustomer.get(cid);
      if (!prev || ym < prev) {
        firstMonthByCustomer.set(cid, ym);
      }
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
        (c) =>
          c.customer_id.toLowerCase().includes(q) ||
          c.customer_email.toLowerCase().includes(q)
      );
    }

    return {
      allCustomers,
      filteredCustomers: filtered,
      availableMonths,
      multiMonthCount,
    };
  });

  let drillTotalPages = $derived(
    Math.ceil(cohortDrilldown.filteredCustomers.length / drillPageSize) || 1
  );
  let safeDrillPage = $derived(Math.min(drillPage, drillTotalPages));
  let paginatedDrillCustomers = $derived.by(() => {
    const start = (safeDrillPage - 1) * drillPageSize;
    return cohortDrilldown.filteredCustomers.slice(start, start + drillPageSize);
  });
</script>

<div class="glass-panel cohort-view">
  <div class="cohort-head">
    <div>
      <h2 class="view-title">Cohort Retention Matrix</h2>
      <p class="view-sub">Month-over-month customer retention decay (<code>mart_cohort_retention.parquet</code>)</p>
    </div>

    <div class="toolbar-controls">
      <label class="filter-field" for="cohort-metric">
        <span class="filter-label">Metric</span>
        <select id="cohort-metric" class="filter-select" bind:value={filters.metricMode}>
          <option value="rate">Retention %</option>
          <option value="active">Active Buyers</option>
        </select>
      </label>

      <label class="filter-field" for="cohort-window">
        <span class="filter-label">Window</span>
        <select id="cohort-window" class="filter-select" bind:value={filters.windowFilter}>
          <option value="all">All Cohorts</option>
          <option value="6m">Last 6 Cohorts</option>
        </select>
      </label>
    </div>
  </div>

  {#if cohortSummary.cohorts.length === 0}
    <div class="empty-state">No cohort retention data available yet.</div>
  {:else}
    <EChart option={heatmapOption} height="340px" {isDark} onChartClick={handleChartClick} />
  {/if}

  {#if canDrillDown && selectedCohort}
    <div class="drilldown-panel">
      <div class="drilldown-head">
        <div>
          <h3 class="note-title">
            Cohort {selectedCohort} Buyers
            <span class="badge badge--neutral num" style="margin-left: 6px;">
              {cohortDrilldown.multiMonthCount} repeat across months
            </span>
          </h3>
          <p class="view-sub">
            Click any heatmap cell to inspect whether repeat buyers overlap across M0, M1, M2...
          </p>
        </div>

        <div class="toolbar-controls">
          <input
            type="text"
            class="drill-search"
            placeholder="Filter customer ID or email..."
            bind:value={filters.drillSearch}
            oninput={() => {
              filters.drillPage = 1;
            }}
          />

          <label class="filter-field" for="drill-month">
            <span class="filter-label">Offset</span>
            <select
              id="drill-month"
              class="filter-select"
              bind:value={filters.selectedMonthNum}
              onchange={() => {
                filters.drillPage = 1;
              }}
            >
              <option value="all">All Active Months</option>
              {#each cohortDrilldown.availableMonths as m}
                <option value={String(m)}>Active in M{m}</option>
              {/each}
            </select>
          </label>

          <button
            type="button"
            class="btn"
            onclick={() => {
              filters.selectedCohort = '';
              filters.selectedMonthNum = 'all';
            }}
          >
            Close
          </button>
        </div>
      </div>

      <div class="table-container drilldown-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Customer</th>
              <th>Active Months</th>
              <th style="text-align: right;">Paid Orders</th>
              <th style="text-align: right;">Cohort Spend</th>
            </tr>
          </thead>
          <tbody>
            {#each paginatedDrillCustomers as cust}
              <tr>
                <td>
                  <div class="drill-cust">
                    <span class="cust-email">{cust.customer_email}</span>
                    <span class="drill-id num">ID: {cust.customer_id}</span>
                  </div>
                </td>
                <td>
                  <div class="month-chips">
                    {#each cust.activeMonths as m}
                      <span
                        class="badge num {cust.activeMonths.length > 1 ? 'badge--up' : 'badge--neutral'}"
                      >
                        M{m}
                      </span>
                    {/each}
                  </div>
                </td>
                <td style="text-align: right;" class="num">{cust.paidOrders}</td>
                <td style="text-align: right; font-weight: 600;" class="num">
                  {formatCurrency(cust.totalSpend)}
                </td>
              </tr>
            {/each}
            {#if paginatedDrillCustomers.length === 0}
              <tr>
                <td colspan="4" class="empty-state">No paid buyers match this filter.</td>
              </tr>
            {/if}
          </tbody>
        </table>
      </div>

      <div class="drilldown-footer">
        <span class="view-sub num">
          Showing {paginatedDrillCustomers.length} of {cohortDrilldown.filteredCustomers.length} buyers
        </span>
        <div class="toolbar-controls">
          <button
            type="button"
            class="btn"
            disabled={safeDrillPage <= 1}
            onclick={() => (filters.drillPage = safeDrillPage - 1)}
          >
            Previous
          </button>
          <span class="view-sub num">{safeDrillPage} / {drillTotalPages}</span>
          <button
            type="button"
            class="btn"
            disabled={safeDrillPage >= drillTotalPages}
            onclick={() => (filters.drillPage = safeDrillPage + 1)}
          >
            Next
          </button>
        </div>
      </div>
    </div>
  {/if}

  <div class="cohort-notes">
    <div class="note-card">
      <div class="note-title">Analytical Interpretation</div>
      <p class="note-desc">
        Month 0 measures initial conversion efficiency (paid transactions during acquisition). Subsequent months (M1, M2...) track customer repeat velocity modeled via Exponential repurchase intervals.
      </p>
    </div>
  </div>
</div>

<style>
  .cohort-view {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .cohort-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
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

  .cohort-notes {
    margin-top: 8px;
  }

  .note-card {
    padding: 16px 20px;
    border-radius: var(--r-xs);
    background: var(--surface);
    border: 1px solid var(--line);
  }

  .note-title {
    font-size: 13px;
    font-weight: 600;
    color: var(--text);
    margin-bottom: 4px;
  }

  .note-desc {
    font-size: 12px;
    line-height: 1.5;
    color: var(--muted);
  }

  .empty-state {
    text-align: center;
    padding: 24px;
    color: var(--faint);
  }

  .drilldown-panel {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 16px 20px;
    border-radius: var(--r-sm);
    background: var(--bg);
    border: 1px solid var(--line);
  }

  .drilldown-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
  }

  .drill-search {
    background: var(--surface);
    border: 1px solid var(--line);
    color: var(--text);
    padding: 5px 10px;
    border-radius: var(--r-xs);
    font-family: var(--font);
    font-size: 12.5px;
    outline: none;
    width: 210px;
  }

  .drill-search:focus {
    border-color: var(--primary);
  }

  .drilldown-table-wrap {
    max-height: 540px;
    overflow-y: auto;
    border: 1px solid var(--line);
  }

  .drill-cust {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .cust-email {
    font-weight: 500;
  }

  .drill-id {
    font-size: 11.5px;
    color: var(--faint);
  }

  .month-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }

  .drilldown-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    padding-top: 8px;
  }
</style>
