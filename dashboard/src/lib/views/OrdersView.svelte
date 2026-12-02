<script>
  let { orders = [] } = $props();

  let searchQuery = $state("");
  let statusFilter = $state("all");
  let currentPage = $state(1);
  const pageSize = 12;

  function formatCurrency(val) {
    return (
      "$" +
      Number(val || 0).toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })
    );
  }

  function formatDate(isoStr) {
    if (!isoStr) return "-";
    const d = new Date(isoStr);
    return d.toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  }

  function statusBadge(status) {
    if (status === "paid") return "up";
    if (status === "partially_refunded") return "warn";
    return "down";
  }

  let filteredOrders = $derived(() => {
    let result = orders;
    if (statusFilter !== "all") {
      result = result.filter((o) => o.financial_status === statusFilter);
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      result = result.filter(
        (o) =>
          String(o.order_id).includes(q) ||
          String(o.customer_email || "")
            .toLowerCase()
            .includes(q),
      );
    }
    return result;
  });

  let totalPages = $derived(Math.ceil(filteredOrders().length / pageSize) || 1);
  let safePage = $derived(Math.min(currentPage, totalPages));
  let paginatedOrders = $derived(() => {
    const start = (safePage - 1) * pageSize;
    return filteredOrders().slice(start, start + pageSize);
  });
</script>

<div class="glass-panel orders-view">
  <div class="orders-head">
    <div>
      <h2 class="view-title">Order Transactions</h2>
      <p class="view-sub">
        Granular Kimball fact grain (<code>fct_orders.parquet</code>) querying DuckDB
      </p>
    </div>

    <div class="filters-row">
      <div class="search-input-wrap">
        <input
          type="text"
          placeholder="Search order ID or email..."
          bind:value={searchQuery}
          oninput={() => {
            currentPage = 1;
          }}
          class="search-input"
        />
      </div>

      <div class="status-pills">
        <button
          type="button"
          class="pill-btn"
          class:is-active={statusFilter === "all"}
          onclick={() => {
            statusFilter = "all";
            currentPage = 1;
          }}
        >
          All ({orders.length})
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={statusFilter === "paid"}
          onclick={() => {
            statusFilter = "paid";
            currentPage = 1;
          }}
        >
          Paid
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={statusFilter === "partially_refunded"}
          onclick={() => {
            statusFilter = "partially_refunded";
            currentPage = 1;
          }}
        >
          Partial
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={statusFilter === "refunded"}
          onclick={() => {
            statusFilter = "refunded";
            currentPage = 1;
          }}
        >
          Refunded
        </button>
      </div>
    </div>
  </div>

  <div class="table-container">
    <table class="data-table">
      <thead>
        <tr>
          <th>Order ID</th>
          <th>Customer email</th>
          <th>Order date</th>
          <th>Cohort month</th>
          <th>State</th>
          <th>Transit</th>
          <th>Status</th>
          <th style="text-align: right;">Total amount</th>
          <th style="text-align: right;">Net revenue</th>
        </tr>
      </thead>
      <tbody>
        {#each paginatedOrders() as ord}
          <tr>
            <td>
              <span class="order-id num">#{ord.order_id}</span>
            </td>
            <td>
              <span class="cust-email">{ord.customer_email || "Guest"}</span>
            </td>
            <td>{formatDate(ord.order_timestamp)}</td>
            <td>
              <span class="cohort-tag num">{ord.order_month}</span>
            </td>
            <td>
              {ord.province_code && ord.province_code !== '--'
                ? ord.province_code
                : ord.province && ord.province !== 'Unknown'
                  ? ord.province
                  : '-'}
            </td>
            <td class="num">
              {ord.transit_days !== null && ord.transit_days !== undefined ? `${ord.transit_days}d` : "-"}
            </td>
            <td>
              <span class="badge badge--{statusBadge(ord.financial_status)}">
                {ord.financial_status}
              </span>
            </td>
            <td style="text-align: right;" class="num">{formatCurrency(ord.total_amount)}</td>
            <td style="text-align: right; font-weight: 600;" class="num">{formatCurrency(ord.net_revenue)}</td>
          </tr>
        {/each}
        {#if paginatedOrders().length === 0}
          <tr>
            <td colspan="9" class="empty-state">No matching orders found.</td>
          </tr>
        {/if}
      </tbody>
    </table>
  </div>

  <!-- Pagination footer -->
  <div class="pagination-footer">
    <div class="page-count num">
      Showing {paginatedOrders().length} of {filteredOrders().length} orders
    </div>
    <div class="page-controls">
      <button
        type="button"
        class="btn"
        disabled={safePage <= 1}
        onclick={() => (currentPage = safePage - 1)}
      >
        Previous
      </button>
      <span class="page-indicator num">{safePage} / {totalPages}</span>
      <button
        type="button"
        class="btn"
        disabled={safePage >= totalPages}
        onclick={() => (currentPage = safePage + 1)}
      >
        Next
      </button>
    </div>
  </div>
</div>

<style>
  .orders-view {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .orders-head {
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
    transition:
      background-color 0.15s ease,
      color 0.15s ease;
  }

  .pill-btn:hover {
    background: var(--surface-hover);
  }

  .pill-btn.is-active {
    background: var(--text);
    color: var(--bg);
  }

  .order-id {
    font-size: 12.5px;
    color: var(--muted);
  }

  .cust-email {
    font-weight: 500;
  }

  .cohort-tag {
    font-size: 11.5px;
    padding: 2px 6px;
    border-radius: var(--r-xs);
    background: var(--surface-hover);
    color: var(--muted);
    border: 1px solid var(--line);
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
