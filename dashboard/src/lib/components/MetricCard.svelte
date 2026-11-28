<script>
  let {
    label = '',
    value = '',
    subtext = '',
    badgeText = '',
    badgeType = 'up',
  } = $props();
</script>

<div class="glass-panel metric-card">
  <div class="metric-head">
    <span class="metric-label">{label}</span>
    {#if badgeText}
      <span class="badge badge--{badgeType}">
        {badgeText}
      </span>
    {/if}
  </div>

  <div class="metric-value num">{value}</div>

  {#if subtext}
    <div class="metric-subtext">{subtext}</div>
  {/if}
</div>

<style>
  .metric-card {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 18px 20px;
  }

  .metric-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .metric-label {
    font-size: 13px;
    font-weight: 500;
    color: var(--muted);
  }

  .metric-value {
    font-size: 26px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--text);
    margin: 4px 0 2px 0;
  }

  .metric-subtext {
    font-size: 13px;
    color: var(--faint);
  }
</style>
