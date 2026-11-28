<script>
  import { onMount } from 'svelte';
  import Header from './lib/components/Header.svelte';
  import DashboardView from './lib/views/DashboardView.svelte';
  import OrdersView from './lib/views/OrdersView.svelte';
  import CustomersView from './lib/views/CustomersView.svelte';
  import CohortView from './lib/views/CohortView.svelte';
  import { queryDuckDB } from './lib/duckdb';

  let activeTab = $state('dashboard');
  let isDark = $state(true);
  let loading = $state(true);
  let refreshing = $state(false);

  // Analytical reactive datasets
  let metrics = $state({
    grossRevenue: 0,
    totalOrders: 0,
    paidOrders: 0,
    refundedOrders: 0,
    paidPct: 0,
    aov: 0,
    repeatCustomers: 0,
    repeatCustomerRate: 0,
  });
  let commercialDaily = $state([]);
  let recentOrders = $state([]);
  let allOrders = $state([]);
  let allCustomers = $state([]);
  let cohortData = $state([]);

  async function loadData() {
    refreshing = true;
    try {
      // 1. KPI Aggregations from fct_orders
      const orderSummary = await queryDuckDB(`
        SELECT 
          COALESCE(SUM(CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0 END), 0) AS gross_revenue,
          COUNT(*) AS total_orders,
          COALESCE(SUM(CASE WHEN financial_status = 'paid' THEN 1 ELSE 0 END), 0) AS paid_orders,
          COALESCE(SUM(CASE WHEN financial_status = 'refunded' THEN 1 ELSE 0 END), 0) AS refunded_orders,
          COALESCE(AVG(CASE WHEN financial_status = 'paid' THEN total_amount ELSE NULL END), 0) AS aov
        FROM fct_orders;
      `);

      // 2. Customer loyalty and retention from dim_customers
      const customerSummary = await queryDuckDB(`
        SELECT 
          COUNT(DISTINCT customer_id) AS total_customers,
          COALESCE(SUM(CASE WHEN lifetime_orders > 1 THEN 1 ELSE 0 END), 0) AS repeat_customers
        FROM dim_customers;
      `);

      if (orderSummary.length > 0 && customerSummary.length > 0) {
        const o = orderSummary[0];
        const c = customerSummary[0];
        const totalOrd = Number(o.total_orders) || 0;
        const paidOrd = Number(o.paid_orders) || 0;
        const totalCust = Number(c.total_customers) || 0;
        const repeatCust = Number(c.repeat_customers) || 0;

        metrics = {
          grossRevenue: Number(o.gross_revenue),
          totalOrders: totalOrd,
          paidOrders: paidOrd,
          refundedOrders: Number(o.refunded_orders),
          paidPct: totalOrd > 0 ? Math.round((paidOrd / totalOrd) * 100) : 0,
          aov: Number(o.aov),
          repeatCustomers: repeatCust,
          repeatCustomerRate: totalCust > 0 ? Math.round((repeatCust / totalCust) * 100) : 0,
        };
      }

      // 3. Daily Commercial Timeseries
      commercialDaily = await queryDuckDB(`
        SELECT * FROM mart_commercial_overview ORDER BY order_date;
      `);

      // 4. Granular Orders
      allOrders = await queryDuckDB(`
        SELECT * FROM fct_orders ORDER BY order_timestamp DESC;
      `);
      recentOrders = allOrders.slice(0, 10);

      // 5. Customer Dimensions
      allCustomers = await queryDuckDB(`
        SELECT * FROM dim_customers ORDER BY lifetime_spend DESC;
      `);

      // 6. Cohort Retention Matrix
      cohortData = await queryDuckDB(`
        SELECT * FROM mart_cohort_retention ORDER BY cohort_month, month_number;
      `);
    } catch (err) {
      console.error('Failed to load analytical data from DuckDB:', err);
    } finally {
      loading = false;
      refreshing = false;
    }
  }

  function toggleTheme() {
    isDark = !isDark;
    document.documentElement.dataset.theme = isDark ? 'dark' : 'light';
  }

  onMount(() => {
    document.documentElement.dataset.theme = 'dark';
    loadData();
  });
</script>

<div class="app-container">
  <Header
    {activeTab}
    onTabChange={(tab) => (activeTab = tab)}
    {isDark}
    onToggleTheme={toggleTheme}
    onRefresh={loadData}
    {refreshing}
  />

  {#if loading}
    <div class="loading-state">
      <div class="spinner"></div>
      <p class="loading-text">Initializing in-browser DuckDB-Wasm engine and parsing Parquet marts...</p>
    </div>
  {:else}
    <main class="main-content">
      {#if activeTab === 'dashboard'}
        <DashboardView {metrics} {commercialDaily} {recentOrders} />
      {:else if activeTab === 'orders'}
        <OrdersView orders={allOrders} />
      {:else if activeTab === 'customers'}
        <CustomersView customers={allCustomers} />
      {:else if activeTab === 'retention'}
        <CohortView {cohortData} />
      {/if}
    </main>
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
