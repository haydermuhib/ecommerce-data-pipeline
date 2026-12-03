<script>
  import { onMount } from 'svelte';
  import Header from './lib/components/Header.svelte';
  import DashboardView from './lib/views/DashboardView.svelte';
  import MerchandisingView from './lib/views/MerchandisingView.svelte';
  import FulfillmentView from './lib/views/FulfillmentView.svelte';
  import OrdersView from './lib/views/OrdersView.svelte';
  import CustomersView from './lib/views/CustomersView.svelte';
  import CohortView from './lib/views/CohortView.svelte';
  import LoginView from './lib/views/LoginView.svelte';
  import { queryDuckDB, resetDuckDB } from './lib/duckdb.js';
  import { clearSession, verifyStoredSession } from './lib/auth.js';
  import { resetViewFilters } from './lib/filterStore.svelte.js';
  import { toDate } from './lib/format.js';

  const DEFAULT_METRICS = {
    grossRevenue: 0,
    grossProfit: 0,
    grossMarginPct: 0,
    adSpend: 0,
    roas: 0,
    cac: 0,
    sessions: 0,
    conversionRatePct: 0,
    cartAbandonmentPct: 0,
    totalOrders: 0,
    paidOrders: 0,
    partiallyRefundedOrders: 0,
    refundedOrders: 0,
    paidPct: 0,
    aov: 0,
    repeatCustomers: 0,
    repeatCustomerRate: 0,
    revenueGrowthPct: null,
    trailingWindowDays: 0,
  };

  let session = $state(null);
  let authChecking = $state(true);
  let activeTab = $state('dashboard');
  let isDark = $state(true);
  let loading = $state(false);
  let refreshing = $state(false);
  let loadError = $state('');
  let loadCounter = 0;

  let metrics = $state({ ...DEFAULT_METRICS });
  let commercialDaily = $state([]);
  let recentOrders = $state([]);
  let allOrders = $state([]);
  let allCustomers = $state([]);
  let cohortData = $state([]);
  let productPerformance = $state([]);
  let fulfillmentSla = $state([]);
  let regionalSales = $state([]);
  let marketingChannels = $state([]);

  function computeSummaryMetrics(dailyRows, customerRows, cohortRows, role) {
    let repeatCust = 0;
    let repeatRate = 0;
    if (role === 'analyst' || role === 'admin') {
      const totalCust = customerRows.length;
      repeatCust = customerRows.filter((c) => Number(c.lifetime_orders || 0) > 1).length;
      repeatRate = totalCust > 0 ? Math.round((repeatCust / totalCust) * 100) : 0;
    } else {
      const m1Rows = cohortRows.filter((r) => Number(r.month_number) === 1);
      if (m1Rows.length > 0) {
        const avgM1 = m1Rows.reduce((s, r) => s + Number(r.retention_rate || 0), 0) / m1Rows.length;
        repeatRate = Math.round(avgM1 * 100);
      }
    }

    if (!dailyRows.length) {
      return { ...DEFAULT_METRICS, repeatCustomers: repeatCust, repeatCustomerRate: repeatRate };
    }

    let grossRevenue = 0;
    let grossProfit = 0;
    let adSpend = 0;
    let newCustomers = 0;
    let sessions = 0;
    let addToCarts = 0;
    let totalOrders = 0;
    let paidOrders = 0;
    let partiallyRefundedOrders = 0;
    let refundedOrders = 0;
    let windowDays = 0;
    let minMs = Infinity;
    let maxMs = -Infinity;

    for (const r of dailyRows) {
      grossRevenue += Number(r.gross_revenue || 0);
      grossProfit += Number(r.gross_profit || 0);
      adSpend += Number(r.ad_spend || 0);
      newCustomers += Number(r.new_customers || 0);
      sessions += Number(r.sessions || 0);
      addToCarts += Number(r.add_to_carts || 0);
      totalOrders += Number(r.total_orders || 0);
      paidOrders += Number(r.paid_orders || 0);
      partiallyRefundedOrders += Number(r.partially_refunded_orders || 0);
      refundedOrders += Number(r.refunded_orders || 0);
      windowDays = Math.max(windowDays, Number(r.trailing_window_days || 0));
      const ms = toDate(r.order_date)?.getTime();
      if (ms !== undefined && Number.isFinite(ms)) {
        if (ms < minMs) minMs = ms;
        if (ms > maxMs) maxMs = ms;
      }
    }

    let revenueGrowthPct = null;
    if (windowDays > 0 && Number.isFinite(minMs) && Number.isFinite(maxMs)) {
      const dayMs = 86_400_000;
      const spanDays = Math.round((maxMs - minMs) / dayMs);
      if (spanDays >= 2 * windowDays - 1) {
        const currCutoff = maxMs - windowDays * dayMs;
        const priorCutoff = maxMs - 2 * windowDays * dayMs;
        let currRev = 0;
        let priorRev = 0;
        for (const r of dailyRows) {
          const ms = toDate(r.order_date)?.getTime();
          if (ms === undefined) continue;
          const rev = Number(r.gross_revenue || 0);
          if (ms > currCutoff) currRev += rev;
          else if (ms > priorCutoff) priorRev += rev;
        }
        if (priorRev > 0) {
          revenueGrowthPct = Math.round(((currRev - priorRev) / priorRev) * 1000) / 10;
        }
      }
    }

    return {
      grossRevenue,
      grossProfit,
      grossMarginPct: grossRevenue > 0 ? Math.round((grossProfit / grossRevenue) * 1000) / 10 : 0,
      adSpend,
      roas: adSpend > 0 ? Math.round((grossRevenue / adSpend) * 100) / 100 : 0,
      cac: newCustomers > 0 ? Math.round((adSpend / newCustomers) * 100) / 100 : 0,
      sessions,
      conversionRatePct: sessions > 0 ? Math.round((totalOrders / sessions) * 10000) / 100 : 0,
      cartAbandonmentPct:
        addToCarts > 0 ? Math.round((Math.max(0, addToCarts - totalOrders) / addToCarts) * 1000) / 10 : 0,
      totalOrders,
      paidOrders,
      partiallyRefundedOrders,
      refundedOrders,
      paidPct: totalOrders > 0 ? Math.round((paidOrders / totalOrders) * 100) : 0,
      aov: paidOrders > 0 ? grossRevenue / paidOrders : 0,
      repeatCustomers: repeatCust,
      repeatCustomerRate: repeatRate,
      revenueGrowthPct,
      trailingWindowDays: windowDays,
    };
  }

  async function handleLogout() {
    loadCounter += 1;
    clearSession();
    resetViewFilters();
    session = null;
    activeTab = 'dashboard';
    metrics = { ...DEFAULT_METRICS };
    commercialDaily = [];
    recentOrders = [];
    allOrders = [];
    allCustomers = [];
    cohortData = [];
    productPerformance = [];
    fulfillmentSla = [];
    regionalSales = [];
    marketingChannels = [];
    loadError = '';
    loading = false;
    refreshing = false;
    await resetDuckDB();
  }

  async function loadData(activeSession = session, { forceRefresh = false } = {}) {
    if (!activeSession) return;

    const loadId = ++loadCounter;
    const { token, role } = activeSession;
    const isStale = () => loadId !== loadCounter || session?.token !== token;

    loading = !commercialDaily.length;
    refreshing = true;
    loadError = '';

    try {
      if (forceRefresh) {
        await resetDuckDB();
        if (isStale()) return;
      }

      const isPrivileged = role === 'analyst' || role === 'admin';
      const queries = [
        queryDuckDB(`SELECT * FROM mart_commercial_overview ORDER BY order_date;`, token, role),
        queryDuckDB(`SELECT * FROM mart_cohort_retention ORDER BY cohort_month, month_number;`, token, role),
        queryDuckDB(
          `SELECT * FROM mart_product_performance ORDER BY gross_revenue DESC, units_sold DESC, product_id ASC, product_title ASC;`,
          token,
          role
        ),
        queryDuckDB(`SELECT * FROM mart_fulfillment_sla ORDER BY transit_days ASC;`, token, role),
        queryDuckDB(
          `SELECT * FROM mart_regional_sales ORDER BY gross_revenue DESC, total_orders DESC, province ASC, province_code ASC;`,
          token,
          role
        ),
        queryDuckDB(`SELECT * FROM mart_marketing_channels ORDER BY spend_date ASC, channel ASC;`, token, role),
      ];

      if (isPrivileged) {
        queries.push(
          queryDuckDB(`SELECT * FROM fct_orders ORDER BY order_timestamp DESC;`, token, role),
          queryDuckDB(`SELECT * FROM dim_customers ORDER BY lifetime_spend DESC;`, token, role)
        );
      }

      const results = await Promise.all(queries);
      if (isStale()) return;

      const [
        nextCommercialDaily,
        nextCohortData,
        nextProductPerformance,
        nextFulfillmentSla,
        nextRegionalSales,
        nextMarketingChannels,
        nextAllOrders = [],
        nextAllCustomers = [],
      ] = results;

      commercialDaily = nextCommercialDaily;
      cohortData = nextCohortData;
      productPerformance = nextProductPerformance;
      fulfillmentSla = nextFulfillmentSla;
      regionalSales = nextRegionalSales;
      marketingChannels = nextMarketingChannels;
      allOrders = nextAllOrders;
      recentOrders = nextAllOrders.slice(0, 10);
      allCustomers = nextAllCustomers;
      metrics = computeSummaryMetrics(nextCommercialDaily, nextAllCustomers, nextCohortData, role);
    } catch (err) {
      if (isStale()) return;
      if (err?.status === 401) {
        await handleLogout();
        return;
      }
      loadError = err?.message || 'Failed to load analytical data.';
    } finally {
      if (!isStale()) {
        loading = false;
        refreshing = false;
      }
    }
  }

  function handleLoginSuccess(newSession) {
    session = newSession;
    activeTab = 'dashboard';
    loadData(newSession);
  }

  function toggleTheme() {
    isDark = !isDark;
    document.documentElement.dataset.theme = isDark ? 'dark' : 'light';
  }

  onMount(async () => {
    document.documentElement.dataset.theme = 'dark';
    const existing = await verifyStoredSession();
    authChecking = false;
    if (existing) {
      session = existing;
      await loadData(existing);
    }
  });
</script>

<div class="app-container">
  {#if authChecking}
    <div class="loading-state">
      <div class="spinner"></div>
      <p class="loading-text">Checking session...</p>
    </div>
  {:else if !session}
    <LoginView {isDark} onToggleTheme={toggleTheme} onLoginSuccess={handleLoginSuccess} />
  {:else}
    <Header
      {activeTab}
      onTabChange={(tab) => (activeTab = tab)}
      {isDark}
      onToggleTheme={toggleTheme}
      onRefresh={() => loadData(session, { forceRefresh: true })}
      {refreshing}
      username={session.username}
      role={session.role}
      onLogout={handleLogout}
    />

    {#if loading}
      <div class="loading-state">
        <div class="spinner"></div>
        <p class="loading-text">Initializing in-browser DuckDB-Wasm engine and fetching role-scoped marts...</p>
      </div>
    {:else if loadError}
      <div class="glass-panel" style="color: var(--down-ink); background: var(--down-soft);">
        {loadError}
      </div>
    {:else}
      <main class="main-content">
        {#if activeTab === 'dashboard'}
          <DashboardView {metrics} {commercialDaily} {marketingChannels} {recentOrders} role={session.role} {isDark} />
        {:else if activeTab === 'merchandising'}
          <MerchandisingView products={productPerformance} {isDark} />
        {:else if activeTab === 'fulfillment'}
          <FulfillmentView {fulfillmentSla} {regionalSales} {isDark} />
        {:else if activeTab === 'orders' && (session.role === 'analyst' || session.role === 'admin')}
          <OrdersView orders={allOrders} {isDark} />
        {:else if activeTab === 'customers' && (session.role === 'analyst' || session.role === 'admin')}
          <CustomersView customers={allCustomers} {isDark} />
        {:else if activeTab === 'retention'}
          <CohortView {cohortData} orders={allOrders} role={session.role} {isDark} />
        {/if}
      </main>
    {/if}
  {/if}
</div>

<style>
  .main-content {
    animation: fadeIn 0.3s var(--ease);
  }

  @keyframes fadeIn {
    from {
      opacity: 0;
      transform: translateY(6px);
    }
    to {
      opacity: 1;
      transform: translateY(0);
    }
  }

  .loading-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 50vh;
    gap: 16px;
  }

  .spinner {
    width: 32px;
    height: 32px;
    border: 3px solid var(--line);
    border-top-color: var(--primary);
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }

  .loading-text {
    font-size: 13.5px;
    color: var(--faint);
  }
</style>
