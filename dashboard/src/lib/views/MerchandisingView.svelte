<script>
  import MetricCard from '../components/MetricCard.svelte';
  import EChart from '../components/EChart.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { downloadCsv } from '../csv.js';

  let {
    products = [],
    isDark = true,
    filters = $bindable({
      selectedMonth: 'all',
      sortBy: 'gross_revenue',
      searchQuery: '',
      currentPage: 1,
    }),
  } = $props();

  let selectedMonth = $derived(filters.selectedMonth ?? 'all');
  let sortBy = $derived(filters.sortBy ?? 'gross_revenue');
  let searchQuery = $derived(filters.searchQuery ?? '');
  let currentPage = $derived(filters.currentPage ?? 1);
  const pageSize = 15;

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

  function truncateLabel(text, maxLen = 18) {
    const str = String(text || '');
    return str.length > maxLen ? `${str.slice(0, maxLen - 1)}...` : str;
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  let availableMonths = $derived.by(() => {
    const months = new Set();
    for (const row of products) {
      if (row.order_month) months.add(String(row.order_month));
    }
    return Array.from(months).sort((a, b) => b.localeCompare(a));
  });

  let aggregatedProducts = $derived.by(() => {
    const scoped =
      selectedMonth === 'all'
        ? products
        : products.filter((p) => String(p.order_month || '') === selectedMonth);

    const bySku = new Map();
    for (const row of scoped) {
      const key = `${row.product_id ?? ''}::${row.product_title ?? ''}`;
      const prev = bySku.get(key);
      const units = Number(row.units_sold) || 0;
      const orders = Number(row.order_count) || 0;
      const rev = Number(row.gross_revenue) || 0;
      if (!prev) {
        bySku.set(key, {
          product_id: row.product_id,
          product_title: row.product_title || 'Unknown Product',
          units_sold: units,
          order_count: orders,
          gross_revenue: rev,
          pareto_focus_pct: row.pareto_focus_pct,
        });
      } else {
        prev.units_sold += units;
        prev.order_count += orders;
        prev.gross_revenue += rev;
      }
    }

    const paretoSorted = Array.from(bySku.values()).sort(
      (a, b) =>
        b.gross_revenue - a.gross_revenue ||
        b.units_sold - a.units_sold ||
        String(a.product_id ?? '').localeCompare(String(b.product_id ?? '')) ||
        String(a.product_title).localeCompare(String(b.product_title))
    );

    const totalRev = paretoSorted.reduce((sum, p) => sum + p.gross_revenue, 0);
    let runningRev = 0;
    return paretoSorted.map((p) => {
      runningRev += p.gross_revenue;
      return {
        ...p,
        gross_revenue: Number(p.gross_revenue.toFixed(2)),
        avg_unit_price: p.units_sold > 0 ? p.gross_revenue / p.units_sold : 0,
        revenue_share_pct: totalRev > 0 ? (p.gross_revenue / totalRev) * 100 : 0,
        cumulative_revenue_pct: totalRev > 0 ? Math.min(100, (runningRev / totalRev) * 100) : 0,
      };
    });
  });

  let topProduct = $derived(aggregatedProducts[0] ?? null);

  let paretoFocusPct = $derived.by(() => {
    const raw = products[0]?.pareto_focus_pct;
    if (raw === null || raw === undefined) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  });

  let totalUnits = $derived(
    aggregatedProducts.reduce((sum, p) => sum + (Number(p.units_sold) || 0), 0)
  );

  let coreParetoCount = $derived.by(() => {
    if (aggregatedProducts.length === 0 || paretoFocusPct === null) return null;
    const idx = aggregatedProducts.findIndex(
      (p) => Number(p.cumulative_revenue_pct || 0) >= paretoFocusPct
    );
    return idx === -1 ? aggregatedProducts.length : idx + 1;
  });

  let coreParetoIds = $derived.by(() => {
    if (coreParetoCount === null) return new Set();
    return new Set(
      aggregatedProducts
        .slice(0, coreParetoCount)
        .map((p) => `${p.product_id ?? ''}::${p.product_title ?? ''}`)
    );
  });

  let filteredProducts = $derived.by(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = q
      ? aggregatedProducts.filter(
          (p) =>
            String(p.product_title || '').toLowerCase().includes(q) ||
            String(p.product_id ?? '').toLowerCase().includes(q)
        )
      : [...aggregatedProducts];

    if (sortBy === 'units_sold') {
      list.sort((a, b) => b.units_sold - a.units_sold || b.gross_revenue - a.gross_revenue);
    } else if (sortBy === 'order_count') {
      list.sort((a, b) => b.order_count - a.order_count || b.gross_revenue - a.gross_revenue);
    }
    return list;
  });

  let totalPages = $derived(Math.ceil(filteredProducts.length / pageSize) || 1);
  let safePage = $derived(Math.min(currentPage, totalPages));
  let paginatedProducts = $derived.by(() => {
    const start = (safePage - 1) * pageSize;
    return filteredProducts.slice(start, start + pageSize);
  });

  function exportProductsCsv() {
    downloadCsv(
      `merchandising-${selectedMonth}.csv`,
      [
        { label: 'product_id', key: 'product_id' },
        { label: 'product_title', key: 'product_title' },
        { label: 'units_sold', key: 'units_sold' },
        { label: 'order_count', key: 'order_count' },
        { label: 'avg_unit_price', value: (r) => Number(r.avg_unit_price || 0).toFixed(2) },
        { label: 'gross_revenue', value: (r) => Number(r.gross_revenue || 0).toFixed(2) },
        { label: 'revenue_share_pct', value: (r) => Number(r.revenue_share_pct || 0).toFixed(2) },
        { label: 'cumulative_revenue_pct', value: (r) => Number(r.cumulative_revenue_pct || 0).toFixed(2) },
      ],
      filteredProducts
    );
  }

  let paretoOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const chartRows = aggregatedProducts;
    const titles = chartRows.map(
      (p) => p.product_title || `SKU #${String(p.product_id ?? '-')}`
    );
    const revenues = chartRows.map((p) => Number(p.gross_revenue) || 0);
    const cumulativePcts = chartRows.map((p) =>
      Number((Number(p.cumulative_revenue_pct) || 0).toFixed(1))
    );

    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 32, right: 20, bottom: 20, left: 20, containLabel: true },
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
          const row = chartRows[item.dataIndex];
          if (!row) return '';
          return [
            `<div style="font-weight:600;margin-bottom:4px;">${escapeHtml(row.product_title || 'Unknown Product')}</div>`,
            `<div>Gross Revenue: ${formatCurrency(row.gross_revenue)}</div>`,
            `<div>Revenue Share: ${Number(row.revenue_share_pct || 0).toFixed(1)}%</div>`,
            `<div>Cumulative Share: ${Number(row.cumulative_revenue_pct || 0).toFixed(1)}%</div>`,
            `<div>Units Sold: ${(Number(row.units_sold) || 0).toLocaleString()}</div>`,
          ].join('');
        },
      },
      xAxis: {
        type: 'category',
        data: titles,
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: {
          color: c.faint,
          fontSize: 11,
          interval: titles.length > 16 ? 'auto' : 0,
          rotate: titles.length > 6 ? 28 : 0,
          formatter: (val) => truncateLabel(val, 18),
        },
      },
      yAxis: [
        {
          type: 'value',
          name: 'Revenue',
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
          name: 'Cumulative %',
          min: 0,
          max: 100,
          interval: 25,
          nameTextStyle: { color: c.faint, fontSize: 11 },
          axisLabel: {
            color: c.faint,
            fontSize: 11,
            formatter: (val) => `${val}%`,
          },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: 'Gross Revenue',
          type: 'bar',
          yAxisIndex: 0,
          data: revenues,
          barMaxWidth: 36,
          itemStyle: {
            color: c.primary,
            borderRadius: [4, 4, 0, 0],
          },
        },
        {
          name: 'Cumulative %',
          type: 'line',
          yAxisIndex: 1,
          data: cumulativePcts,
          smooth: false,
          showSymbol: chartRows.length <= 24,
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { color: c.up, width: 2 },
          itemStyle: { color: c.up },
        },
      ],
    };
  });
</script>

<div class="view-content">
  <div class="view-toolbar">
    <div class="toolbar-meta">
      {selectedMonth === 'all'
        ? `All settled months (${aggregatedProducts.length} active SKUs)`
        : `Month: ${selectedMonth} (${aggregatedProducts.length} active SKUs)`}
    </div>
    <div class="toolbar-controls">
      <label class="filter-field" for="merch-month">
        <span class="filter-label">Month</span>
        <select
          id="merch-month"
          class="filter-select"
          bind:value={filters.selectedMonth}
          onchange={() => {
            filters.currentPage = 1;
          }}
        >
          <option value="all">All Months</option>
          {#each availableMonths as m}
            <option value={m}>{m}</option>
          {/each}
        </select>
      </label>

      <label class="filter-field" for="merch-sort">
        <span class="filter-label">Sort</span>
        <select
          id="merch-sort"
          class="filter-select"
          bind:value={filters.sortBy}
          onchange={() => {
            filters.currentPage = 1;
          }}
        >
          <option value="gross_revenue">Gross Revenue</option>
          <option value="units_sold">Units Sold</option>
          <option value="order_count">Order Count</option>
        </select>
      </label>
    </div>
  </div>

  <div class="statbar">
    <MetricCard
      label="Active SKUs"
      value={aggregatedProducts.length.toLocaleString()}
      subtext="Catalog items with settled sales"
      badgeText="Catalog"
      badgeType="neutral"
    />
    <MetricCard
      label="Units Sold"
      value={totalUnits.toLocaleString()}
      subtext="Total quantity across settled orders"
      badgeText={aggregatedProducts.length > 0 ? `${Math.round(totalUnits / aggregatedProducts.length)} avg/SKU` : ''}
      badgeType="neutral"
    />
    <MetricCard
      label="Top SKU Share"
      value={aggregatedProducts.length > 0 ? `${Number(topProduct?.revenue_share_pct || 0).toFixed(1)}%` : '-'}
      subtext={topProduct?.product_title || '-'}
      badgeText={topProduct ? '#1 SKU' : ''}
      badgeType="up"
    />
    <MetricCard
      label="Core Pareto SKUs"
      value={coreParetoCount !== null ? coreParetoCount.toLocaleString() : '-'}
      subtext={paretoFocusPct !== null ? `SKUs driving ${paretoFocusPct}% of revenue` : 'No Pareto threshold available'}
      badgeText={paretoFocusPct !== null ? `${paretoFocusPct}% focus` : ''}
      badgeType="neutral"
    />
  </div>

  <div class="glass-panel chart-panel">
    <div class="section-head">
      <div>
        <h2 class="view-title">Revenue Concentration (Pareto)</h2>
        <p class="view-sub">
          SKU gross revenue and cumulative share (<code>mart_product_performance.parquet</code>)
        </p>
      </div>
    </div>

    {#if aggregatedProducts.length === 0}
      <div class="empty-state">No product performance data available for this selection.</div>
    {:else}
      <EChart option={paretoOption} height="320px" {isDark} />
    {/if}
  </div>

  <div class="glass-panel table-panel">
    <div class="section-head">
      <div>
        <h2 class="view-title">Product Ranking</h2>
        <p class="view-sub">Ordered by gross revenue across settled line items</p>
      </div>

      <div class="toolbar-controls">
        <div class="search-input-wrap">
          <input
            type="text"
            placeholder="Search product title or ID..."
            bind:value={filters.searchQuery}
            oninput={() => {
              filters.currentPage = 1;
            }}
            class="search-input"
          />
        </div>
        <button
          type="button"
          class="btn"
          disabled={filteredProducts.length === 0}
          onclick={exportProductsCsv}
        >
          Export CSV
        </button>
      </div>
    </div>

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>Product</th>
            <th class="th-num">Units Sold</th>
            <th class="th-num">Orders</th>
            <th class="th-num">Avg Unit Price</th>
            <th class="th-num">Gross Revenue</th>
            <th class="th-num">Revenue Share</th>
            <th class="th-num">Cumulative %</th>
          </tr>
        </thead>
        <tbody>
          {#each paginatedProducts as prod}
            <tr>
              <td>
                <div class="product-cell">
                  <span class="product-title">{prod.product_title || '-'}</span>
                  <span class="product-id num">#{String(prod.product_id ?? '-')}</span>
                </div>
              </td>
              <td class="num-cell num">{(Number(prod.units_sold) || 0).toLocaleString()}</td>
              <td class="num-cell num">{(Number(prod.order_count) || 0).toLocaleString()}</td>
              <td class="num-cell num">{formatCurrency(prod.avg_unit_price)}</td>
              <td class="num-cell num font-semibold">{formatCurrency(prod.gross_revenue)}</td>
              <td class="num-cell num">{Number(prod.revenue_share_pct || 0).toFixed(1)}%</td>
              <td class="num-cell num">
                <span
                  class="badge badge--{coreParetoIds.has(`${prod.product_id ?? ''}::${prod.product_title ?? ''}`) ? 'up' : 'neutral'}"
                >
                  {Number(prod.cumulative_revenue_pct || 0).toFixed(1)}%
                </span>
              </td>
            </tr>
          {/each}
          {#if paginatedProducts.length === 0}
            <tr>
              <td colspan="7" class="empty-state">No matching products found.</td>
            </tr>
          {/if}
        </tbody>
      </table>
    </div>

    <div class="pagination-footer">
      <div class="page-count num">
        Showing {paginatedProducts.length} of {filteredProducts.length} SKUs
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
  .table-panel {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .section-head {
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
    width: 240px;
    transition: border-color 0.15s ease;
  }

  .search-input:focus {
    border-color: var(--primary);
  }

  .product-cell {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .product-title {
    font-weight: 500;
    color: var(--text);
  }

  .product-id {
    font-size: 11.5px;
    color: var(--faint);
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
