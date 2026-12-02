<script>
  import EChart from '../components/EChart.svelte';
  import { readChartColors } from '../chartTheme.js';

  let { cohortData = [], isDark = true } = $props();

  let cohortSummary = $derived.by(() => {
    if (!cohortData || cohortData.length === 0) {
      return { cohorts: [], months: [], points: [], sizeByCohort: {} };
    }
    const cohortSet = new Set();
    const sizeByCohort = {};
    let maxM = 0;

    for (const row of cohortData) {
      cohortSet.add(row.cohort_month);
      sizeByCohort[row.cohort_month] = Number(row.cohort_size) || 0;
      const m = Number(row.month_number) || 0;
      if (m > maxM) maxM = m;
    }

    const cohorts = Array.from(cohortSet).sort((a, b) => b.localeCompare(a));
    const months = Array.from({ length: maxM + 1 }, (_, i) => `M${i}`);
    const cohortIdx = new Map(cohorts.map((c, idx) => [c, idx]));

    const points = cohortData.map((row) => {
      const m = Number(row.month_number) || 0;
      const y = cohortIdx.get(row.cohort_month);
      const pct = Number(((Number(row.retention_rate) || 0) * 100).toFixed(1));
      return [m, y, pct, Number(row.active_customers) || 0, sizeByCohort[row.cohort_month]];
    });

    return { cohorts, months, points, sizeByCohort };
  });

  let heatmapOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const { cohorts, months, points, sizeByCohort } = cohortSummary;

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
        max: 100,
        dimension: 2,
        calculable: false,
        orient: 'horizontal',
        left: 'center',
        bottom: 6,
        textStyle: { color: c.faint, fontSize: 11 },
        inRange: {
          color: isDark
            ? ['#142030', '#0369a1', '#38bdf8']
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
            formatter: (params) => `${params.value[2]}%`,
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
</script>

<div class="glass-panel cohort-view">
  <div class="cohort-head">
    <div>
      <h2 class="view-title">Cohort Retention Matrix</h2>
      <p class="view-sub">Month-over-month customer retention decay (<code>mart_cohort_retention.parquet</code>)</p>
    </div>
  </div>

  {#if cohortSummary.cohorts.length === 0}
    <div class="empty-state">No cohort retention data available yet.</div>
  {:else}
    <EChart option={heatmapOption} height="340px" {isDark} />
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
</style>
