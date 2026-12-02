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

  const DEFAULT_METRICS = {
    grossRevenue: 0,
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

  function createDefaultFilters() {
    return {
      dashboard: { selectedPeriod: 'all' },
      merchandising: { selectedMonth: 'all', sortBy: 'gross_revenue', searchQuery: '', currentPage: 1 },
      fulfillment: { selectedMonth: 'all', sortBy: 'gross_revenue', searchQuery: '', currentPage: 1 },
      orders: { selectedMonth: 'all', selectedRegion: 'all', statusFilter: 'all', searchQuery: '', currentPage: 1 },
      customers: { selectedCohort: 'all', sortBy: 'lifetime_spend', segmentFilter: 'all', searchQuery: '', currentPage: 1 },
      retention: { metricMode: 'rate', windowFilter: 'all', selectedCohort: '', selectedMonthNum: 'all', drillSearch: '', drillPage: 1 },
    };
  }

  let viewFilters = $state(createDefaultFilters());

  async function handleLogout() {
    loadCounter += 1;
    clearSession();
    session = null;
    activeTab = 'dashboard';
    viewFilters = createDefaultFilters();
    metrics = { ...DEFAULT_METRICS };
    commercialDaily = [];
    recentOrders = [];
    allOrders = [];
    allCustomers = [];
    cohortData = [];
    productPerformance = [];
    fulfillmentSla = [];
    regionalSales = [];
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

      const overviewSummary = await queryDuckDB(
        `
        WITH bounds AS (
          SELECT
            MIN(order_date) AS min_date,
            MAX(order_date) AS max_date,
            COALESCE(MAX(trailing_window_days), 0) AS w
          FROM mart_commercial_overview
        )
        SELECT
          COALESCE(SUM(m.gross_revenue), 0) AS gross_revenue,
          COALESCE(SUM(m.total_orders), 0) AS total_orders,
          COALESCE(SUM(m.paid_orders), 0) AS paid_orders,
          COALESCE(SUM(m.partially_refunded_orders), 0) AS partially_refunded_orders,
          COALESCE(SUM(m.refunded_orders), 0) AS refunded_orders,
          CASE
            WHEN COALESCE(SUM(m.paid_orders), 0) > 0
              THEN SUM(m.gross_revenue) / SUM(m.paid_orders)
            ELSE 0
          END AS aov,
          MAX(b.w) AS trailing_window_days,
          (
            MAX(b.min_date) IS NOT NULL
            AND MAX(b.w) > 0
            AND DATE_DIFF('day', MAX(b.min_date), MAX(b.max_date)) >= (2 * MAX(b.w) - 1)
          ) AS has_full_prior_window,
          COALESCE(SUM(CASE
            WHEN m.order_date > b.max_date - CAST(b.w AS INTEGER)
              THEN m.gross_revenue ELSE 0
          END), 0) AS current_period_rev,
          COALESCE(SUM(CASE
            WHEN m.order_date <= b.max_date - CAST(b.w AS INTEGER)
             AND m.order_date > b.max_date - CAST(2 * b.w AS INTEGER)
              THEN m.gross_revenue ELSE 0
          END), 0) AS prior_period_rev
        FROM mart_commercial_overview m
        CROSS JOIN bounds b;
        `,
        token,
        role
      );
      if (isStale()) return;

      const nextCommercialDaily = await queryDuckDB(
        `SELECT * FROM mart_commercial_overview ORDER BY order_date;`,
        token,
        role
      );
      if (isStale()) return;

      const nextCohortData = await queryDuckDB(
        `SELECT * FROM mart_cohort_retention ORDER BY cohort_month, month_number;`,
        token,
        role
      );
      if (isStale()) return;

      const nextProductPerformance = await queryDuckDB(
        `SELECT * FROM mart_product_performance ORDER BY gross_revenue DESC, units_sold DESC, product_id ASC, product_title ASC;`,
        token,
        role
      );
      if (isStale()) return;

      const nextFulfillmentSla = await queryDuckDB(
        `SELECT * FROM mart_fulfillment_sla ORDER BY transit_days ASC;`,
        token,
        role
      );
      if (isStale()) return;

      const nextRegionalSales = await queryDuckDB(
        `SELECT * FROM mart_regional_sales ORDER BY gross_revenue DESC, total_orders DESC, province ASC, province_code ASC;`,
        token,
        role
      );
      if (isStale()) return;

      let repeatCust = 0;
      let repeatRate = 0;
      let nextAllOrders = [];
      let nextRecentOrders = [];
      let nextAllCustomers = [];

      if (role === 'analyst' || role === 'admin') {
        const customerSummary = await queryDuckDB(
          `
          SELECT
            COUNT(DISTINCT customer_id) AS total_customers,
            COALESCE(SUM(CASE WHEN lifetime_orders > 1 THEN 1 ELSE 0 END), 0) AS repeat_customers
          FROM dim_customers;
          `,
          token,
          role
        );
        if (isStale()) return;

        if (customerSummary.length > 0) {
          const totalCust = Number(customerSummary[0].total_customers) || 0;
          repeatCust = Number(customerSummary[0].repeat_customers) || 0;
          repeatRate = totalCust > 0 ? Math.round((repeatCust / totalCust) * 100) : 0;
        }

        nextAllOrders = await queryDuckDB(
          `SELECT * FROM fct_orders ORDER BY order_timestamp DESC;`,
          token,
          role
        );
        if (isStale()) return;
        nextRecentOrders = nextAllOrders.slice(0, 10);

        nextAllCustomers = await queryDuckDB(
          `SELECT * FROM dim_customers ORDER BY lifetime_spend DESC;`,
          token,
          role
        );
        if (isStale()) return;
      } else {
        const m1Summary = await queryDuckDB(
          `SELECT COALESCE(AVG(retention_rate) * 100, 0) AS avg_m1 FROM mart_cohort_retention WHERE month_number = 1;`,
          token,
          role
        );
        if (isStale()) return;
        repeatRate = m1Summary.length > 0 ? Math.round(Number(m1Summary[0].avg_m1) || 0) : 0;
      }

      if (isStale()) return;

      commercialDaily = nextCommercialDaily;
      cohortData = nextCohortData;
      productPerformance = nextProductPerformance;
      fulfillmentSla = nextFulfillmentSla;
      regionalSales = nextRegionalSales;
      allOrders = nextAllOrders;
      recentOrders = nextRecentOrders;
      allCustomers = nextAllCustomers;

      if (overviewSummary.length > 0) {
        const o = overviewSummary[0];
        const totalOrd = Number(o.total_orders) || 0;
        const paidOrd = Number(o.paid_orders) || 0;
        const currRev = Number(o.current_period_rev) || 0;
        const priorRev = Number(o.prior_period_rev) || 0;
        const windowDays = Number(o.trailing_window_days) || 0;
        const hasFullPriorWindow = Boolean(o.has_full_prior_window);
        const revenueGrowthPct =
          hasFullPriorWindow && windowDays > 0 && priorRev > 0
            ? Math.round(((currRev - priorRev) / priorRev) * 1000) / 10
            : null;

        metrics = {
          grossRevenue: Number(o.gross_revenue) || 0,
          totalOrders: totalOrd,
          paidOrders: paidOrd,
          partiallyRefundedOrders: Number(o.partially_refunded_orders) || 0,
          refundedOrders: Number(o.refunded_orders) || 0,
          paidPct: totalOrd > 0 ? Math.round((paidOrd / totalOrd) * 100) : 0,
          aov: Number(o.aov) || 0,
          repeatCustomers: repeatCust,
          repeatCustomerRate: repeatRate,
          revenueGrowthPct,
          trailingWindowDays: windowDays,
        };
      } else {
        metrics = {
          ...DEFAULT_METRICS,
          repeatCustomers: repeatCust,
          repeatCustomerRate: repeatRate,
        };
      }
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
          <DashboardView {metrics} {commercialDaily} {recentOrders} role={session.role} {isDark} bind:filters={viewFilters.dashboard} />
        {:else if activeTab === 'merchandising'}
          <MerchandisingView products={productPerformance} {isDark} bind:filters={viewFilters.merchandising} />
        {:else if activeTab === 'fulfillment'}
          <FulfillmentView {fulfillmentSla} {regionalSales} {isDark} bind:filters={viewFilters.fulfillment} />
        {:else if activeTab === 'orders' && (session.role === 'analyst' || session.role === 'admin')}
          <OrdersView orders={allOrders} {isDark} bind:filters={viewFilters.orders} />
        {:else if activeTab === 'customers' && (session.role === 'analyst' || session.role === 'admin')}
          <CustomersView customers={allCustomers} {isDark} bind:filters={viewFilters.customers} />
        {:else if activeTab === 'retention'}
          <CohortView {cohortData} orders={allOrders} role={session.role} {isDark} bind:filters={viewFilters.retention} />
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
