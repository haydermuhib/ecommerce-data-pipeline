<script>
  import MetricCard from './MetricCard.svelte';
  import EChart from './EChart.svelte';
  import { readChartColors } from '../chartTheme.js';
  import { escapeHtml, formatCurrency, formatNumber, toDate } from '../format.js';

  let {
    dailyRows = [],
    marketingChannels = [],
    selectedPeriod = 'all',
    isDark = true,
  } = $props();

  const summary = $derived.by(() => {
    let grossRevenue = 0;
    let grossProfit = 0;
    let totalCogs = 0;
    let adSpend = 0;
    let newCustomers = 0;
    let totalOrders = 0;
    let sessions = 0;
    let productViews = 0;
    let addToCarts = 0;
    let checkouts = 0;

    for (const r of dailyRows) {
      grossRevenue += Number(r.gross_revenue || 0);
      grossProfit += Number(r.gross_profit || 0);
      totalCogs += Number(r.total_cogs || 0);
      adSpend += Number(r.ad_spend || 0);
      newCustomers += Number(r.new_customers || 0);
      totalOrders += Number(r.total_orders || 0);
      sessions += Number(r.sessions || 0);
      productViews += Number(r.product_views || 0);
      addToCarts += Number(r.add_to_carts || 0);
      checkouts += Number(r.checkouts_initiated || 0);
    }

    const marginPct = grossRevenue > 0 ? Math.round((grossProfit / grossRevenue) * 1000) / 10 : 0;
    const roas = adSpend > 0 ? Math.round((grossRevenue / adSpend) * 100) / 100 : 0;
    const cac = newCustomers > 0 ? adSpend / newCustomers : 0;
    const cvrPct = sessions > 0 ? Math.round((totalOrders / sessions) * 10000) / 100 : 0;
    const abandonPct =
      addToCarts > 0 ? Math.round((Math.max(0, addToCarts - totalOrders) / addToCarts) * 1000) / 10 : 0;

    return {
      grossProfit,
      totalCogs,
      marginPct,
      adSpend,
      roas,
      newCustomers,
      cac,
      totalOrders,
      sessions,
      productViews,
      addToCarts,
      checkouts,
      cvrPct,
      abandonPct,
    };
  });

  const filteredChannels = $derived.by(() => {
    if (!marketingChannels.length) return [];
    let rows = marketingChannels;
    if (selectedPeriod === '30d' || selectedPeriod === '60d') {
      const days = selectedPeriod === '30d' ? 30 : 60;
      let maxMs = -Infinity;
      for (const r of marketingChannels) {
        const ms = toDate(r.spend_date)?.getTime();
        if (ms !== undefined && ms > maxMs) maxMs = ms;
      }
      if (Number.isFinite(maxMs)) {
        const cutoff = maxMs - days * 86_400_000;
        rows = marketingChannels.filter((r) => {
          const ms = toDate(r.spend_date)?.getTime();
          return ms !== undefined && ms > cutoff;
        });
      }
    } else if (selectedPeriod !== 'all') {
      rows = marketingChannels.filter((r) => String(r.spend_month || '').startsWith(selectedPeriod));
    }

    const byChannel = new Map();
    for (const r of rows) {
      const ch = r.channel || 'Unknown';
      const prev = byChannel.get(ch) || { channel: ch, spend: 0, impressions: 0, clicks: 0 };
      prev.spend += Number(r.spend || 0);
      prev.impressions += Number(r.impressions || 0);
      prev.clicks += Number(r.clicks || 0);
      byChannel.set(ch, prev);
    }
    return Array.from(byChannel.values())
      .map((c) => ({
        ...c,
        cpc: c.clicks > 0 ? c.spend / c.clicks : 0,
        ctrPct: c.impressions > 0 ? (c.clicks / c.impressions) * 100 : 0,
      }))
      .sort((a, b) => b.spend - a.spend);
  });

  const channelChartOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const list = [...filteredChannels].reverse();
    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 12, right: 20, bottom: 20, left: 10, containLabel: true },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: c.surface,
        borderColor: c.line,
        textStyle: { color: c.text, fontSize: 12 },
        formatter: (params) => {
          const idx = params?.[0]?.dataIndex;
          const row = list[idx];
          if (!row) return '';
          return `<div style="font-weight:600;margin-bottom:4px;">${escapeHtml(row.channel)}</div>
            <div>Spend: ${escapeHtml(formatCurrency(row.spend))}</div>
            <div>Clicks: ${escapeHtml(formatNumber(row.clicks))} (CTR ${row.ctrPct.toFixed(2)}%)</div>
            <div>Avg CPC: ${escapeHtml(formatCurrency(row.cpc))}</div>`;
        },
      },
      xAxis: {
        type: 'value',
        axisLabel: { color: c.faint, fontSize: 11, formatter: (v) => `$${Math.round(v)}` },
        splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
      },
      yAxis: {
        type: 'category',
        data: list.map((r) => r.channel),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.muted, fontSize: 11 },
      },
      series: [
        {
          type: 'bar',
          data: list.map((r) => Number(r.spend.toFixed(2))),
          barMaxWidth: 22,
          itemStyle: { color: c.primary, borderRadius: [0, 4, 4, 0] },
        },
      ],
    };
  });

  const funnelChartOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const steps = [
      { label: 'Orders', value: summary.totalOrders },
      { label: 'Checkouts', value: summary.checkouts },
      { label: 'Add to Cart', value: summary.addToCarts },
      { label: 'Product Views', value: summary.productViews },
      { label: 'Sessions', value: summary.sessions },
    ];
    return {
      animationDuration: 300,
      textStyle: { fontFamily: 'Urbanist, sans-serif' },
      grid: { top: 12, right: 24, bottom: 20, left: 10, containLabel: true },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: c.surface,
        borderColor: c.line,
        textStyle: { color: c.text, fontSize: 12 },
        formatter: (params) => {
          const idx = params?.[0]?.dataIndex;
          const row = steps[idx];
          if (!row) return '';
          const pctOfSessions =
            summary.sessions > 0 ? ((row.value / summary.sessions) * 100).toFixed(1) : '0.0';
          return `<div style="font-weight:600;margin-bottom:2px;">${escapeHtml(row.label)}</div>
            <div>${escapeHtml(formatNumber(row.value))} (${pctOfSessions}% of sessions)</div>`;
        },
      },
      xAxis: {
        type: 'value',
        axisLabel: { color: c.faint, fontSize: 11 },
        splitLine: { lineStyle: { color: c.line, type: 'dashed' } },
      },
      yAxis: {
        type: 'category',
        data: steps.map((s) => s.label),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.muted, fontSize: 11 },
      },
      series: [
        {
          type: 'bar',
          data: steps.map((s) => s.value),
          barMaxWidth: 22,
          itemStyle: { color: c.up, borderRadius: [0, 4, 4, 0] },
        },
      ],
    };
  });
</script>

<div class="statbar">
  <MetricCard
    label="Gross Profit"
    value={formatCurrency(summary.grossProfit)}
    subtext="COGS: {formatCurrency(summary.totalCogs)}"
    badgeText="{summary.marginPct}% margin"
    badgeType={summary.marginPct >= 50 ? 'up' : 'neutral'}
  />
  <MetricCard
    label="Blended ROAS"
    value="{summary.roas.toFixed(2)}x"
    subtext="Ad spend: {formatCurrency(summary.adSpend)}"
    badgeText="Paid Media"
    badgeType={summary.roas >= 3 ? 'up' : 'warn'}
  />
  <MetricCard
    label="Customer Acquisition Cost"
    value={formatCurrency(summary.cac)}
    subtext="{formatNumber(summary.newCustomers)} new buyers"
    badgeText="Blended CAC"
    badgeType="neutral"
  />
  <MetricCard
    label="Storefront Conversion"
    value="{summary.cvrPct.toFixed(2)}%"
    subtext="{formatNumber(summary.sessions)} sessions"
    badgeText="{summary.abandonPct}% cart abandon"
    badgeType={summary.abandonPct > 75 ? 'warn' : 'neutral'}
  />
</div>

<div class="multi-source-grid">
  <div class="glass-panel chart-panel">
    <div class="panel-head">
      <div>
        <h3 class="panel-title">Paid Media Spend by Channel</h3>
        <p class="panel-subtitle">External ad platform spend joined by date</p>
      </div>
    </div>
    <div class="panel-chart">
      {#if filteredChannels.length > 0}
        <EChart option={channelChartOption} />
      {:else}
        <div class="empty-state">No ad spend records for this period.</div>
      {/if}
    </div>
  </div>

  <div class="glass-panel chart-panel">
    <div class="panel-head">
      <div>
        <h3 class="panel-title">Storefront Conversion Funnel</h3>
        <p class="panel-subtitle">Session-to-order drop-off from web telemetry</p>
      </div>
    </div>
    <div class="panel-chart">
      {#if summary.sessions > 0}
        <EChart option={funnelChartOption} />
      {:else}
        <div class="empty-state">No storefront funnel records for this period.</div>
      {/if}
    </div>
  </div>
</div>

<style>
  .multi-source-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  @media (max-width: 960px) {
    .multi-source-grid {
      grid-template-columns: 1fr;
    }
  }

  .chart-panel {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .panel-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .panel-title {
    margin: 0;
    font-size: 14px;
    font-weight: 600;
    color: var(--text);
  }

  .panel-subtitle {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--faint);
  }

  .panel-chart {
    height: 220px;
    width: 100%;
  }
</style>
