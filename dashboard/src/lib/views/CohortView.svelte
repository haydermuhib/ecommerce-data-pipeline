<script>
  import EChart from '../components/EChart.svelte';
  import CohortDrilldown from '../components/CohortDrilldown.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { viewFilters } from '../filterStore.svelte.js';
  import { escapeHtml } from '../format.js';

  let { cohortData = [], orders = [], role = 'viewer', isDark = true } = $props();

  const filters = viewFilters.cohort;
  let metricMode = $derived(filters.metricMode);
  let windowFilter = $derived(filters.windowFilter);
  let selectedCohort = $derived(filters.selectedCohort);

  const canDrillDown = $derived((role === 'analyst' || role === 'admin') && orders.length > 0);

  function toMonthIndex(ym) {
    const parts = String(ym || '').split('-');
    const year = Number(parts[0]);
    const month = Number(parts[1]);
    if (!Number.isFinite(year) || !Number.isFinite(month)) return null;
    return year * 12 + (month - 1);
  }

  const cohortSummary = $derived.by(() => {
    if (!cohortData || cohortData.length === 0) {
      return { cohorts: [], months: [], points: [], sizeByCohort: {}, maxActive: 1 };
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
      if (baseIdx !== null) maxCalendarIdx = Math.max(maxCalendarIdx, baseIdx + m);

      const pct = Number(((Number(row.retention_rate) || 0) * 100).toFixed(1));
      cellByKey.set(`${row.cohort_month}::${m}`, [pct, Number(row.active_customers) || 0]);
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

  const heatmapOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const { cohorts, months, points, sizeByCohort, maxActive } = cohortSummary;
    const isRate = metricMode === 'rate';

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
          return `<div style="font-weight:600;">${escapeHtml(cohorts[cIdx])} - ${escapeHtml(months[mIdx])}</div><div>Retention: ${pct}% (${active} / ${size} buyers)</div>`;
        },
      },
      grid: { top: 20, right: 24, bottom: 56, left: 20, containLabel: true },
      xAxis: {
        type: 'category',
        data: months,
        axisLine: { lineStyle: { color: c.line } },
        axisLabel: { color: c.faint, fontSize: 12 },
      },
      yAxis: {
        type: 'category',
        data: cohorts.map((name) => `${name} (${sizeByCohort[name]})`),
        axisLine: { lineStyle: { color: c.line } },
        axisLabel: { color: c.faint, fontSize: 12 },
      },
      visualMap: {
        min: 0,
        max: isRate ? 100 : maxActive,
        dimension: isRate ? 2 : 3,
        calculable: false,
        orient: 'horizontal',
        left: 'center',
        bottom: 6,
        textStyle: { color: c.faint, fontSize: 11 },
        inRange: {
          color: isDark
            ? ['#18181b', '#0c4a6e', '#0284c7', '#38bdf8']
            : ['#f1f5f9', '#bae6fd', '#38bdf8', '#0284c7'],
        },
      },
      series: [
        {
          name: 'Cohort Retention',
          type: 'heatmap',
          data: points,
          label: {
            show: true,
            color: c.text,
            fontSize: 11,
            formatter: (params) => {
              const val = params?.value;
              if (!Array.isArray(val)) return '';
              return isRate ? `${val[2]}%` : `${val[3]}`;
            },
          },
          itemStyle: {
            borderColor: c.bg,
            borderWidth: 2,
            borderRadius: 4,
          },
        },
      ],
    };
  });

  function handleChartClick(params) {
    if (!canDrillDown) return;
    const val = params?.value;
    if (!Array.isArray(val)) return;
    const cIdx = val[1];
    const cohort = cohortSummary.cohorts[cIdx];
    if (cohort) {
      if (filters.selectedCohort !== cohort) {
        viewFilters.cohortDrilldown.drillPage = 1;
      }
      filters.selectedCohort = cohort;
    }
  }
</script>

<div class="glass-panel cohort-view">
  <div class="cohort-head">
    <div>
      <h2 class="table-title">Cohort Retention Matrix</h2>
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
    <CohortDrilldown {selectedCohort} {orders} onClose={() => (filters.selectedCohort = '')} />
  {/if}
</div>

<style>
  .cohort-view {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .cohort-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
  }

  .view-sub {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--faint);
  }
</style>
