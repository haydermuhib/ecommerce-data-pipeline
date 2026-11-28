<script>
  let { data = [] } = $props();

  let timeFilter = $state('all');
  let hoveredPoint = $state(null);

  let filteredData = $derived(() => {
    if (!data || data.length === 0) return [];
    if (timeFilter === '30d') return data.slice(-30);
    if (timeFilter === '60d') return data.slice(-60);
    return data;
  });

  const width = 680;
  const height = 240;
  const padding = { top: 20, right: 20, bottom: 35, left: 45 };

  let chartPoints = $derived(() => {
    const list = filteredData();
    if (list.length === 0) return { path: '', area: '', points: [], maxVal: 0 };

    const revenues = list.map((d) => Number(d.gross_revenue) || 0);
    const maxVal = Math.max(...revenues, 100);

    const innerW = width - padding.left - padding.right;
    const innerH = height - padding.top - padding.bottom;

    const points = list.map((d, i) => {
      const x = padding.left + (i / Math.max(list.length - 1, 1)) * innerW;
      const y = padding.top + innerH - (Number(d.gross_revenue || 0) / maxVal) * innerH;
      return { x, y, date: d.order_date, value: d.gross_revenue, orders: d.total_orders };
    });

    if (points.length === 1) {
      points.push({ ...points[0], x: points[0].x + 50 });
    }

    // Straight segment lines (taste-skill: straight lines, no smoothed spline)
    const linePath = `M ${points.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' L ')}`;
    const areaPath = `${linePath} L ${points[points.length - 1].x.toFixed(1)},${height - padding.bottom} L ${points[0].x.toFixed(1)},${height - padding.bottom} Z`;

    return { path: linePath, area: areaPath, points, maxVal };
  });

  function formatTick(val) {
    if (val >= 1000) return '$' + Math.round(val / 1000) + 'k';
    return '$' + Math.round(val);
  }
</script>

<div class="glass-panel chart-panel">
  <div class="chart-header">
    <div>
      <h3 class="chart-title">Revenue Trajectory</h3>
      <p class="chart-subtitle">Daily commercial gross revenue from live order stream</p>
    </div>

    <div class="time-filters">
      <button
        type="button"
        class="filter-btn"
        class:is-active={timeFilter === '30d'}
        onclick={() => (timeFilter = '30d')}
      >
        30D
      </button>
      <button
        type="button"
        class="filter-btn"
        class:is-active={timeFilter === '60d'}
        onclick={() => (timeFilter = '60d')}
      >
        60D
      </button>
      <button
        type="button"
        class="filter-btn"
        class:is-active={timeFilter === 'all'}
        onclick={() => (timeFilter = 'all')}
      >
        All Time
      </button>
    </div>
  </div>

  <div class="svg-wrapper">
    <svg viewBox="0 0 {width} {height}" class="chart-svg">
      <!-- 4 Horizontal Grid lines -->
      {#each [0, 0.33, 0.66, 1] as frac}
        {@const y = padding.top + (height - padding.top - padding.bottom) * (1 - frac)}
        <line
          x1={padding.left}
          y1={y}
          x2={width - padding.right}
          y2={y}
          stroke="var(--line)"
          stroke-dasharray={frac === 0 ? '' : '3,3'}
        />
        <text
          x={padding.left - 8}
          y={y + 4}
          text-anchor="end"
          class="tick-text num"
        >
          {formatTick(chartPoints().maxVal * frac)}
        </text>
      {/each}

      <!-- Subtle flat area fill (taste-skill: flat tint under line) -->
      {#if chartPoints().area}
        <path d={chartPoints().area} fill="var(--primary)" fill-opacity="0.08" />
      {/if}

      <!-- 2px straight line -->
      {#if chartPoints().path}
        <path
          d={chartPoints().path}
          fill="none"
          stroke="var(--primary)"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      {/if}

      <!-- Hover target bars -->
      {#each chartPoints().points as pt}
        <rect
          x={pt.x - 10}
          y={padding.top}
          width="20"
          height={height - padding.top - padding.bottom}
          fill="transparent"
          role="presentation"
          onmouseenter={() => (hoveredPoint = pt)}
          onmouseleave={() => (hoveredPoint = null)}
        />
      {/each}

      <!-- Single hover dot (taste-skill: only point markers on hover) -->
      {#if hoveredPoint}
        <circle
          cx={hoveredPoint.x}
          cy={hoveredPoint.y}
          r="4.5"
          fill="var(--text)"
          stroke="var(--surface)"
          stroke-width="2"
          role="presentation"
        />
      {/if}
    </svg>

    {#if hoveredPoint}
      <div
        class="chart-tooltip"
        style="left: {(hoveredPoint.x / width) * 100}%; top: {(hoveredPoint.y / height) * 100}%;"
      >
        <div class="tooltip-date">{hoveredPoint.date}</div>
        <div class="tooltip-val num">${Number(hoveredPoint.value).toLocaleString(undefined, { minimumFractionDigits: 2 })}</div>
        <div class="tooltip-sub">{hoveredPoint.orders} order{hoveredPoint.orders === 1 ? '' : 's'}</div>
      </div>
    {/if}
  </div>
</div>

<style>
  .chart-panel {
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    height: 100%;
    gap: 16px;
  }

  .chart-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
  }

  .chart-title {
    font-size: 15px;
    font-weight: 600;
    color: var(--text);
  }

  .chart-subtitle {
    font-size: 12px;
    color: var(--faint);
  }

  .time-filters {
    display: inline-flex;
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--r-xs);
    padding: 2px;
    gap: 2px;
  }

  .filter-btn {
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

  .filter-btn:hover {
    background: var(--surface-hover);
  }

  .filter-btn.is-active {
    background: var(--text);
    color: var(--bg);
  }

  .svg-wrapper {
    position: relative;
    width: 100%;
  }

  .chart-svg {
    width: 100%;
    height: auto;
    overflow: visible;
  }

  .tick-text {
    font-size: 11px;
    fill: var(--faint);
    font-family: var(--font);
  }

  .chart-tooltip {
    position: absolute;
    transform: translate(-50%, -120%);
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--line);
    padding: 6px 10px;
    border-radius: var(--r-xs);
    font-size: 11.5px;
    pointer-events: none;
    white-space: nowrap;
    z-index: 10;
  }

  .tooltip-date {
    font-size: 10.5px;
    color: var(--faint);
  }

  .tooltip-val {
    font-weight: 600;
    font-size: 12.5px;
    color: var(--text);
  }

  .tooltip-sub {
    font-size: 10.5px;
    color: var(--faint);
  }
</style>
