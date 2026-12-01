<script>
  let { customers = [] } = $props();

  let searchQuery = $state('');
  let segmentFilter = $state('all');
  let currentPage = $state(1);
  const pageSize = 12;

  function formatCurrency(val) {
    return '$' + Number(val || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function formatDate(isoStr) {
    if (!isoStr) return '-';
    const d = new Date(isoStr);
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
  }

  function getTier(cust) {
    if (cust.lifetime_spend >= 1500 || cust.lifetime_orders >= 3) return { name: 'VIP', class: 'up' };
    if (cust.lifetime_orders >= 2) return { name: 'Repeat', class: 'neutral' };
    return { name: 'One-Time', class: 'neutral' };
  }

  let filteredCustomers = $derived(() => {
    let result = customers;
    if (segmentFilter === 'vip') {
      result = result.filter((c) => c.lifetime_spend >= 1500 || c.lifetime_orders >= 3);
    } else if (segmentFilter === 'repeat') {
      result = result.filter((c) => c.lifetime_orders >= 2 && c.lifetime_spend < 1500);
    } else if (segmentFilter === 'one_time') {
      result = result.filter((c) => c.lifetime_orders === 1);
    }

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      result = result.filter(
        (c) =>
          String(c.customer_id).includes(q) ||
          String(c.customer_email || '').toLowerCase().includes(q)
      );
    }
    return result;
  });

  let totalPages = $derived(Math.ceil(filteredCustomers().length / pageSize) || 1);
  let paginatedCustomers = $derived(() => {
    const start = (currentPage - 1) * pageSize;
    return filteredCustomers().slice(start, start + pageSize);
  });
</script>

<div class="glass-panel customers-view">
  <div class="customers-head">
    <div>
      <h2 class="view-title">Customer Dimension</h2>
      <p class="view-sub">Customer lifetime value and loyalty attributes (`dim_customers.parquet`)</p>
    </div>

    <div class="filters-row">
      <div class="search-input-wrap">
        <input
          type="text"
          placeholder="Search customer email or ID..."
          bind:value={searchQuery}
          class="search-input"
        />
      </div>

      <div class="status-pills">
        <button
          type="button"
          class="pill-btn"
          class:is-active={segmentFilter === 'all'}
          onclick={() => { segmentFilter = 'all'; currentPage = 1; }}
        >
          All ({customers.length})
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={segmentFilter === 'vip'}
          onclick={() => { segmentFilter = 'vip'; currentPage = 1; }}
        >
          VIP
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={segmentFilter === 'repeat'}
          onclick={() => { segmentFilter = 'repeat'; currentPage = 1; }}
        >
          Repeat
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={segmentFilter === 'one_time'}
          onclick={() => { segmentFilter = 'one_time'; currentPage = 1; }}
        >
          One-Time
        </button>
      </div>
    </div>
  </div>

  <div class="table-container">
    <table class="data-table">
      <thead>
        <tr>
          <th>Customer email</th>
          <th>Segment</th>
          <th>Acquisition cohort</th>
          <th>First purchase</th>
          <th>Last purchase</th>
          <th style="text-align: right;">Lifetime orders</th>
          <th style="text-align: right;">Lifetime spend</th>
        </tr>
      </thead>
      <tbody>
        {#each paginatedCustomers() as c}
          {@const tier = getTier(c)}
          <tr>
            <td>
              <div class="cust-info">
                <span class="cust-email">{c.customer_email || 'Guest'}</span>
                <span class="cust-sub num">ID: {c.customer_id}</span>
              </div>
            </td>
            <td>
              <span class="badge badge--{tier.class}">
                {tier.name}
              </span>
            </td>
            <td>
              <span class="cohort-tag num">{c.acquisition_cohort}</span>
            </td>
            <td>{formatDate(c.first_order_date ?? c.first_order_timestamp)}</td>
            <td>{formatDate(c.last_order_date ?? c.last_order_timestamp)}</td>
            <td style="text-align: right;" class="num font-semibold">{c.lifetime_orders}</td>
            <td style="text-align: right;" class="num font-semibold">{formatCurrency(c.lifetime_spend)}</td>
          </tr>
        {/each}
        {#if paginatedCustomers().length === 0}
          <tr>
            <td colspan="7" class="empty-state">No matching customer records found.</td>
          </tr>
        {/if}
      </tbody>
    </table>
  </div>

  <!-- Pagination footer -->
  <div class="pagination-footer">
    <div class="page-count num">
      Showing {paginatedCustomers().length} of {filteredCustomers().length} customers
    </div>
    <div class="page-controls">
      <button
        type="button"
        class="btn"
        disabled={currentPage <= 1}
        onclick={() => (currentPage -= 1)}
      >
        Previous
      </button>
      <span class="page-indicator num">{currentPage} / {totalPages}</span>
      <button
        type="button"
        class="btn"
        disabled={currentPage >= totalPages}
        onclick={() => (currentPage += 1)}
      >
        Next
      </button>
    </div>
  </div>
</div>

<style>
  .customers-view {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .customers-head {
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

  .filters-row {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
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
    width: 220px;
    transition: border-color 0.15s ease;
  }

  .search-input:focus {
    border-color: var(--primary);
  }

  .status-pills {
    display: inline-flex;
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--r-xs);
    padding: 2px;
    gap: 2px;
  }

  .pill-btn {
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

  .pill-btn:hover {
    background: var(--surface-hover);
  }

  .pill-btn.is-active {
    background: var(--text);
    color: var(--bg);
  }

  .cust-info {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .cust-email {
    font-weight: 500;
  }

  .cust-sub {
    font-size: 11px;
    color: var(--faint);
  }

  .cohort-tag {
    font-size: 11.5px;
    padding: 2px 6px;
    border-radius: var(--r-xs);
    background: var(--surface-hover);
    color: var(--muted);
    border: 1px solid var(--line);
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
