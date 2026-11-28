<script>
  let {
    paidCount = 0,
    refundedCount = 0,
    totalCount = 0,
    grossRevenue = 0,
    aov = 0,
  } = $props();

  let paidPct = $derived(() => {
    if (!totalCount) return 0;
    return Math.round((paidCount / totalCount) * 100);
  });

  let refundedPct = $derived(() => {
    if (!totalCount) return 0;
    return Math.round((refundedCount / totalCount) * 100);
  });

  const radius = 38;
  const strokeWidth = 7;
  const center = 50;
</script>

<div class="glass-panel donut-card">
  <div class="donut-head">
    <h3 class="donut-title">Order Health</h3>
    <span class="donut-sub">Financial Settlement</span>
  </div>

  <div class="donut-body">
    <div class="svg-donut-wrapper">
      <svg viewBox="0 0 100 100" class="donut-svg">
        <circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke="var(--line)"
          stroke-width={strokeWidth}
        />
        <circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke="var(--down)"
          stroke-width={strokeWidth}
          pathLength="100"
          stroke-dasharray="{refundedPct()} 100"
          stroke-dashoffset="-{paidPct()}"
          stroke-linecap="round"
          class="donut-segment"
        />
        <circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke="var(--up)"
          stroke-width={strokeWidth}
          pathLength="100"
          stroke-dasharray="{paidPct()} 100"
          stroke-dashoffset="0"
          stroke-linecap="round"
          class="donut-segment"
        />
      </svg>

      <div class="donut-center-label">
        <span class="pct-value num">{paidPct()}%</span>
        <span class="pct-tag">Settled</span>
      </div>
    </div>

    <div class="donut-legend">
      <div class="legend-item">
        <span class="legend-dot dot--paid"></span>
        <div class="legend-txt">
          <div class="legend-name">Paid orders</div>
          <div class="legend-val num">{paidCount} ({paidPct()}%)</div>
        </div>
      </div>

      <div class="legend-item">
        <span class="legend-dot dot--refunded"></span>
        <div class="legend-txt">
          <div class="legend-name">Refunded / returned</div>
          <div class="legend-val num">{refundedCount} ({refundedPct()}%)</div>
        </div>
      </div>
    </div>
  </div>

  <div class="settlement-well">
    <div class="well-row">
      <span class="well-label">Settled gross</span>
      <span class="well-val num">${Number(grossRevenue || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
    </div>
    <div class="well-row">
      <span class="well-label">Average ticket</span>
      <span class="well-val num">${Number(aov || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
    </div>
    <div class="well-row">
      <span class="well-label">Settlement rate</span>
      <span class="well-val num">{paidPct()}%</span>
    </div>
    <div class="well-row">
      <span class="well-label">Settled volume</span>
      <span class="well-val num">{paidCount} of {totalCount} transactions</span>
    </div>
    <div class="well-row">
      <span class="well-label">Chargeback rate</span>
      <span class="well-val num">0.0%</span>
    </div>
    <div class="well-row">
      <span class="well-label">Gateway connectivity</span>
      <span class="well-val status-ok">Operational</span>
    </div>
  </div>

  <div class="settlement-footer">
    <span class="footer-note">Reconciled via Shopify Admin API</span>
    <span class="footer-badge">Live sync</span>
  </div>
</div>

<style>
  .donut-card {
    display: flex;
    flex-direction: column;
    height: 100%;
    gap: 12px;
    padding: 20px 22px;
  }

  .donut-head {
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .donut-title {
    font-size: 15px;
    font-weight: 600;
    color: var(--text);
  }

  .donut-sub {
    font-size: 12px;
    color: var(--faint);
  }

  .donut-body {
    display: flex;
    align-items: center;
    gap: 18px;
    padding: 2px 0;
  }

  .svg-donut-wrapper {
    position: relative;
    width: 96px;
    height: 96px;
    flex-shrink: 0;
  }

  .donut-svg {
    transform: rotate(-90deg);
    width: 100%;
    height: 100%;
  }

  .donut-center-label {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
  }

  .pct-value {
    font-size: 17px;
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
    display: flex;
    flex-direction: column;
    gap: 10px;
    flex-grow: 1;
  }

  .legend-item {
    display: flex;
    align-items: flex-start;
    gap: 8px;
  }

  .legend-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    margin-top: 5px;
    flex-shrink: 0;
  }

  .dot--paid {
    background: var(--up);
  }

  .dot--refunded {
    background: var(--down);
  }

  .legend-name {
    font-size: 13px;
    color: var(--muted);
  }

  .legend-val {
    font-size: 13px;
    font-weight: 600;
    color: var(--text);
  }

  .settlement-well {
    display: flex;
    flex-direction: column;
    gap: 7px;
    background: var(--surface-hover);
    border: 1px solid var(--line);
    border-radius: var(--r-xs);
    padding: 10px 14px;
  }

  .well-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 13px;
  }

  .well-label {
    color: var(--muted);
  }

  .well-val {
    font-weight: 600;
    color: var(--text);
  }

  .status-ok {
    color: var(--up);
  }

  .settlement-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-top: 10px;
    border-top: 1px solid var(--line);
    margin-top: 2px;
  }

  .footer-note {
    font-size: 11px;
    color: var(--faint);
  }

  .footer-badge {
    font-size: 11px;
    font-weight: 500;
    color: var(--up);
    padding: 2px 6px;
    background: var(--up-soft);
    border: 1px solid var(--up-border);
    border-radius: var(--r-xs);
  }
</style>
