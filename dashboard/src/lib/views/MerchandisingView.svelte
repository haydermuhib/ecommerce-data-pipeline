<script>
  import MetricCard from '../components/MetricCard.svelte';
  import EChart from '../components/EChart.svelte';
  import Pagination from '../components/Pagination.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { downloadCsv } from '../csv.js';
  import { viewFilters } from '../filterStore.svelte.js';
  import { escapeHtml, formatAxisCurrency, formatCurrency, formatNumber } from '../format.js';

  let { products = [], isDark = true } = $props();

  const filters = viewFilters.merchandising;
  let selectedMonth = $derived(filters.selectedMonth);
  let sortBy = $derived(filters.sortBy);
  let searchQuery = $derived(filters.searchQuery);
  let currentPage = $derived(filters.currentPage);
  const pageSize = 15;

  function truncateLabel(text, maxLen = 18) {
    const str = String(text || '');
    return str.length > maxLen ? `${str.slice(0, maxLen - 1)}...` : str;
  }

  const availableMonths = $derived.by(() => {
    const months = new Set();
    for (const row of products) {
      if (row.order_month) months.add(String(row.order_month));
    }
    return Array.from(months).sort((a, b) => b.localeCompare(a));
  });

  const aggregatedProducts = $derived.by(() => {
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
      const cogs = Number(row.total_cogs) || 0;
      if (!prev) {
        bySku.set(key, {
          product_id: row.product_id,
          product_title: row.product_title || 'Unknown Product',
          units_sold: units,
          order_count: orders,
          gross_revenue: rev,
          total_cogs: cogs,
          pareto_focus_pct: row.pareto_focus_pct,
        });
      } else {
        prev.units_sold += units;
        prev.order_count += orders;
        prev.gross_revenue += rev;
        prev.total_cogs += cogs;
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
      const grossProfit = p.gross_revenue - p.total_cogs;
      return {
        ...p,
        gross_revenue: Number(p.gross_revenue.toFixed(2)),
        total_cogs: Number(p.total_cogs.toFixed(2)),
        gross_profit: Number(grossProfit.toFixed(2)),
        gross_margin_pct: p.gross_revenue > 0 ? (grossProfit / p.gross_revenue) * 100 : 0,
        avg_unit_price: p.units_sold > 0 ? p.gross_revenue / p.units_sold : 0,
        revenue_share_pct: totalRev > 0 ? (p.gross_revenue / totalRev) * 100 : 0,
        cumulative_revenue_pct: totalRev > 0 ? Math.min(100, (runningRev / totalRev) * 100) : 0,
      };
    });
  });

  const topProduct = $derived(aggregatedProducts[0] ?? null);
  const paretoFocusPct = $derived.by(() => {
    const raw = products[0]?.pareto_focus_pct;
    if (raw === null || raw === undefined) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  });

  const marginSummary = $derived.by(() => {
    let rev = 0;
    let profit = 0;
    let units = 0;
    for (const p of aggregatedProducts) {
      rev += p.gross_revenue;
      profit += p.gross_profit;
      units += p.units_sold;
    }
    return {
      units,
      grossProfit: profit,
      marginPct: rev > 0 ? (profit / rev) * 100 : 0,
    };
  });

  const coreParetoCount = $derived.by(() => {
    if (aggregatedProducts.length === 0 || paretoFocusPct === null) return null;
    const idx = aggregatedProducts.findIndex(
      (p) => Number(p.cumulative_revenue_pct || 0) >= paretoFocusPct
    );
    return idx === -1 ? aggregatedProducts.length : idx + 1;
  });

  const filteredProducts = $derived.by(() => {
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
    } else if (sortBy === 'gross_profit') {
      list.sort((a, b) => b.gross_profit - a.gross_profit || b.gross_revenue - a.gross_revenue);
    }
    return list;
  });

  const totalPages = $derived(Math.ceil(filteredProducts.length / pageSize) || 1);
  const safePage = $derived(Math.min(currentPage, totalPages));
  const paginatedProducts = $derived.by(() => {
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
        { label: 'total_cogs', value: (r) => Number(r.total_cogs || 0).toFixed(2) },
        { label: 'gross_profit', value: (r) => Number(r.gross_profit || 0).toFixed(2) },
        { label: 'gross_margin_pct', value: (r) => Number(r.gross_margin_pct || 0).toFixed(2) },
        { label: 'revenue_share_pct', value: (r) => Number(r.revenue_share_pct || 0).toFixed(2) },
        { label: 'cumulative_revenue_pct', value: (r) => Number(r.cumulative_revenue_pct || 0).toFixed(2) },
      ],
      filteredProducts
    );
  }

  const paretoOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const chartRows = aggregatedProducts;
    const titles = chartRows.map((p) => p.product_title || `SKU #${String(p.product_id ?? '-')}`);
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
          const row = chartRows[params?.[0]?.dataIndex];
          if (!row) return '';
          return [
            `<div style="font-weight:600;margin-bottom:4px;">${escapeHtml(row.product_title || 'Unknown Product')}</div>`,
            `<div>Gross Revenue: ${escapeHtml(formatCurrency(row.gross_revenue))}</div>`,
            `<div>Gross Profit: ${escapeHtml(formatCurrency(row.gross_profit))} (${row.gross_margin_pct.toFixed(1)}%)</div>`,
            `<div>Revenue Share: ${Number(row.revenue_share_pct || 0).toFixed(1)}%</div>`,
            `<div>Units Sold: ${formatNumber(row.units_sold)}</div>`,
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
          axisLabel: { color: c.faint, fontSize: 11, formatter: (val) => formatAxisCurrency(val) },
          splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
        },
        {
          type: 'value',
          name: 'Cumulative %',
          min: 0,
          max: 100,
          interval: 25,
          nameTextStyle: { color: c.faint, fontSize: 11 },
          axisLabel: { color: c.faint, fontSize: 11, formatter: (val) => `${val}%` },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: 'Gross Revenue',
          type: 'bar',
          yAxisIndex: 0,
          data: chartRows.map((p) => Number(p.gross_revenue) || 0),
          barMaxWidth: 36,
          itemStyle: { color: c.primary, borderRadius: [4, 4, 0, 0] },
        },
        {
          name: 'Cumulative %',
          type: 'line',
          yAxisIndex: 1,
          data: chartRows.map((p) => Number((Number(p.cumulative_revenue_pct) || 0).toFixed(1))),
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
          onchange={() => (filters.currentPage = 1)}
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
          onchange={() => (filters.currentPage = 1)}
        >
          <option value="gross_revenue">Gross Revenue</option>
          <option value="gross_profit">Gross Profit</option>
          <option value="units_sold">Units Sold</option>
          <option value="order_count">Order Count</option>
        </select>
      </label>
    </div>
  </div>

  <div class="statbar">
    <MetricCard
      label="Active SKUs"
      value={formatNumber(aggregatedProducts.length)}
      subtext="{formatNumber(marginSummary.units)} total units sold"
      badgeText="Catalog"
      badgeType="neutral"
    />
    <MetricCard
      label="Gross Profit"
      value={formatCurrency(marginSummary.grossProfit)}
      subtext="Revenue minus SKU COGS"
      badgeText="{marginSummary.marginPct.toFixed(1)}% margin"
      badgeType={marginSummary.marginPct >= 50 ? 'up' : 'neutral'}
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
      value={coreParetoCount !== null ? formatNumber(coreParetoCount) : '-'}
      subtext={paretoFocusPct !== null ? `SKUs driving ${paretoFocusPct}% of revenue` : 'No Pareto threshold available'}
      badgeText={paretoFocusPct !== null ? `${paretoFocusPct}% focus` : ''}
      badgeType="neutral"
    />
  </div>

  <div class="glass-panel chart-panel">
    <div class="section-head">
      <div>
        <h2 class="table-title">Revenue Concentration (Pareto)</h2>
        <p class="view-sub">SKU gross revenue and cumulative share (<code>mart_product_performance.parquet</code>)</p>
      </div>
    </div>

    {#if aggregatedProducts.length === 0}
      <div class="empty-state">No product performance data available for this selection.</div>
    {:else}
      <EChart option={paretoOption} height="320px" {isDark} />
    {/if}
  </div>

  <div class="table-card">
    <div class="table-header">
      <h2 class="table-title">Product Ranking & Margin</h2>
      <div class="table-actions">
        <input
          type="text"
          class="search-input"
          placeholder="Search product title or ID..."
          bind:value={filters.searchQuery}
          oninput={() => (filters.currentPage = 1)}
        />
        <button type="button" class="export-btn" disabled={filteredProducts.length === 0} onclick={exportProductsCsv}>
          Export CSV
        </button>
      </div>
    </div>

    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Product</th>
            <th class="th-num">Units Sold</th>
            <th class="th-num">Orders</th>
            <th class="th-num">Avg Price</th>
            <th class="th-num">Gross Revenue</th>
            <th class="th-num">COGS</th>
            <th class="th-num">Gross Profit</th>
            <th class="th-num">Margin %</th>
            <th class="th-num">Share</th>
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
              <td class="num-cell num">{formatNumber(prod.units_sold)}</td>
              <td class="num-cell num">{formatNumber(prod.order_count)}</td>
              <td class="num-cell num">{formatCurrency(prod.avg_unit_price)}</td>
              <td class="num-cell num">{formatCurrency(prod.gross_revenue)}</td>
              <td class="num-cell num">{formatCurrency(prod.total_cogs)}</td>
              <td class="num-cell num font-semibold">{formatCurrency(prod.gross_profit)}</td>
              <td class="num-cell num">
                <span class="badge badge--{prod.gross_margin_pct >= 55 ? 'up' : 'neutral'}">
                  {prod.gross_margin_pct.toFixed(1)}%
                </span>
              </td>
              <td class="num-cell num">{prod.revenue_share_pct.toFixed(1)}%</td>
            </tr>
          {/each}
          {#if paginatedProducts.length === 0}
            <tr>
              <td colspan="9" class="empty-state">No products match the active filters.</td>
            </tr>
          {/if}
        </tbody>
      </table>
    </div>

    <Pagination
      currentPage={safePage}
      {totalPages}
      totalItems={filteredProducts.length}
      {pageSize}
      itemLabel="SKUs"
      onPageChange={(p) => (filters.currentPage = p)}
    />
  </div>
</div>

<style>
  .chart-panel {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .view-sub {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--faint);
  }

  .product-cell {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .product-title {
    font-weight: 500;
  }

  .product-id {
    font-size: 11px;
    color: var(--faint);
  }
</style>
