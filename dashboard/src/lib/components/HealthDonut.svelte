<script>
  import EChart from './EChart.svelte';
  import { readChartColors } from '../chartTheme.js';

  let {
    paidCount = 0,
    partiallyRefundedCount = 0,
    refundedCount = 0,
    totalCount = 0,
    grossRevenue = 0,
    aov = 0,
    isDark = true,
  } = $props();

  let safePaid = $derived(Number(paidCount || 0));
  let safePartial = $derived(Number(partiallyRefundedCount || 0));
  let safeRefunded = $derived(Number(refundedCount || 0));
  let safeTotal = $derived(Number(totalCount || 0));
  let paidPct = $derived(safeTotal ? Math.round((safePaid / safeTotal) * 100) : 0);

  let donutOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    return {
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: c.surface,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: { color: c.text, fontSize: 12 },
        formatter: '{b}: {c} ({d}%)',
      },
      series: [
        {
          type: 'pie',
          radius: ['66%', '86%'],
          avoidLabelOverlap: false,
          padAngle: 3,
          itemStyle: { borderRadius: 4 },
          label: { show: false },
          data: [
            { value: safePaid, name: 'Paid orders', itemStyle: { color: c.up } },
            { value: safePartial, name: 'Partially refunded', itemStyle: { color: c.warn } },
            { value: safeRefunded, name: 'Refunded orders', itemStyle: { color: c.down } },
          ],
        },
      ],
    };
  });
</script>

<div class="glass-panel donut-card">
  <div class="donut-head">
    <h3 class="donut-title">Order Health</h3>
    <span class="donut-sub">Financial Settlement</span>
  </div>

  <div class="donut-body">
    <div class="donut-host">
      <EChart option={donutOption} height="150px" {isDark} />
      <div class="donut-center-label">
        <span class="pct-value num">{paidPct}%</span>
        <span class="pct-tag">Settled</span>
      </div>
    </div>

    <div class="donut-legend">
      <div class="legend-item">
        <span class="legend-dot dot--paid"></span>
        <div class="legend-txt">
          <div class="legend-name">Paid orders</div>
          <div class="legend-val num">{safePaid}</div>
        </div>
      </div>

      <div class="legend-item">
        <span class="legend-dot dot--warn"></span>
        <div class="legend-txt">
          <div class="legend-name">Partially refunded</div>
          <div class="legend-val num">{safePartial}</div>
        </div>
      </div>

      <div class="legend-item">
        <span class="legend-dot dot--refund"></span>
        <div class="legend-txt">
          <div class="legend-name">Refunded orders</div>
          <div class="legend-val num">{safeRefunded}</div>
        </div>
      </div>

      <div class="legend-divider"></div>

      <div class="summary-row">
        <span class="summary-label">Total settled</span>
        <span class="summary-val num">${Number(grossRevenue || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
      </div>
      <div class="summary-row">
        <span class="summary-label">Avg ticket</span>
        <span class="summary-val num">${Number(aov || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
      </div>
    </div>
  </div>
</div>

<style>
  .donut-card {
    display: flex;
    flex-direction: column;
    gap: 16px;
    height: 100%;
  }

  .donut-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
  }

  .donut-title {
    font-size: 16px;
    font-weight: 600;
    color: var(--text);
  }

  .donut-sub {
    font-size: 13px;
    color: var(--faint);
  }

  .donut-body {
    display: flex;
    align-items: center;
    gap: 20px;
    flex: 1;
    flex-wrap: wrap;
  }

  .donut-host {
    position: relative;
    width: 150px;
    height: 150px;
    flex-shrink: 0;
  }

  .donut-center-label {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    pointer-events: none;
  }

  .pct-value {
    font-size: 24px;
    font-weight: 700;
    color: var(--text);
    line-height: 1;
  }

  .pct-tag {
    font-size: 11px;
    color: var(--faint);
    margin-top: 2px;
  }

  .donut-legend {
    flex: 1;
    min-width: 150px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .legend-item {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .legend-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
  }

  .dot--paid {
    background: var(--up);
  }

  .dot--warn {
    background: var(--warn);
  }

  .dot--refund {
    background: var(--down);
  }

  .legend-txt {
    display: flex;
    justify-content: space-between;
    flex: 1;
    align-items: center;
    gap: 8px;
  }

  .legend-name {
    font-size: 13px;
    color: var(--muted);
  }

  .legend-val {
    font-size: 13.5px;
    font-weight: 600;
    color: var(--text);
  }

  .legend-divider {
    height: 1px;
    background: var(--line);
    margin: 2px 0;
  }

  .summary-row {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 12.5px;
  }

  .summary-label {
    color: var(--faint);
  }

  .summary-val {
    font-weight: 600;
    color: var(--text);
  }
</style>
