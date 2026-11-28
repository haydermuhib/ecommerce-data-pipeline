<script>
  let { cohortData = [] } = $props();

  let cohortMatrix = $derived(() => {
    if (!cohortData || cohortData.length === 0) return { cohorts: [], maxMonth: 0 };

    const cohortMap = new Map();
    let maxM = 0;

    for (const row of cohortData) {
      const c = row.cohort_month;
      const m = Number(row.month_number) || 0;
      if (m > maxM) maxM = m;

      if (!cohortMap.has(c)) {
        cohortMap.set(c, {
          cohort_month: c,
          cohort_size: Number(row.cohort_size) || 0,
          months: {},
        });
      }

      cohortMap.get(c).months[m] = {
        active: Number(row.active_customers) || 0,
        rate: Number(row.retention_rate) || 0,
      };
    }

    const sortedCohorts = Array.from(cohortMap.values()).sort((a, b) =>
      a.cohort_month.localeCompare(b.cohort_month)
    );

    return { cohorts: sortedCohorts, maxMonth: maxM };
  });

  function getCellColor(rate) {
    if (rate === undefined || rate === null) return 'transparent';
    if (rate >= 0.8) return 'rgba(22, 163, 74, 0.25)';
    if (rate >= 0.4) return 'rgba(22, 163, 74, 0.16)';
    if (rate >= 0.15) return 'rgba(2, 132, 199, 0.18)';
    if (rate > 0) return 'rgba(2, 132, 199, 0.10)';
    return 'transparent';
  }
</script>

<div class="glass-panel cohort-view">
  <div class="cohort-head">
    <div>
      <h2 class="view-title">Cohort Retention Matrix</h2>
      <p class="view-sub">Month-over-month customer retention decay (`mart_cohort_retention.parquet`)</p>
    </div>
  </div>

  <div class="table-container">
    <table class="heatmap-table">
      <thead>
        <tr>
          <th style="text-align: left;">Cohort month</th>
          <th>Cohort size</th>
          {#each Array(cohortMatrix().maxMonth + 1) as _, m}
            <th>Month {m}</th>
          {/each}
        </tr>
      </thead>
      <tbody>
        {#each cohortMatrix().cohorts as c}
          <tr>
            <td style="text-align: left; font-weight: 600;" class="num">{c.cohort_month}</td>
            <td style="font-weight: 500; color: var(--muted);" class="num">{c.cohort_size}</td>
            {#each Array(cohortMatrix().maxMonth + 1) as _, m}
              {@const cell = c.months[m]}
              {#if cell !== undefined}
                <td style="background-color: {getCellColor(cell.rate)};">
                  <div class="heatmap-cell num">
                    {(cell.rate * 100).toFixed(1)}%
                    <span class="active-sub">({cell.active})</span>
                  </div>
                </td>
              {:else}
                <td class="empty-cell">-</td>
              {/if}
            {/each}
          </tr>
        {/each}
        {#if cohortMatrix().cohorts.length === 0}
          <tr>
            <td colspan="8" class="empty-state">No cohort retention data available yet.</td>
          </tr>
        {/if}
      </tbody>
    </table>
  </div>

  <div class="cohort-notes">
    <div class="note-card">
      <div class="note-title">Analytical Interpretation</div>
      <p class="note-desc">
        Month 0 measures initial conversion efficiency (paid transactions during acquisition). Subsequent months (M1, M2...) track customer repeat velocity modeled via Exponential repurchase intervals. High retention in M1/M2 indicates effective customer loyalty and payback acceleration.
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

  .heatmap-cell {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    padding: 6px 4px;
    font-weight: 600;
  }

  .active-sub {
    font-size: 10px;
    font-weight: 500;
    color: var(--faint);
  }

  .empty-cell {
    color: var(--faint);
    background: transparent;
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
