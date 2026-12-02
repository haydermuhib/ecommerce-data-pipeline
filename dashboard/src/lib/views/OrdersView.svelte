<script>
  import EChart from "../components/EChart.svelte";
  import MetricCard from "../components/MetricCard.svelte";
  import { readChartColors } from "../chartTheme.js";
  import { downloadCsv } from "../csv.js";

  let {
    orders = [],
    isDark = true,
    filters = $bindable({
      selectedMonth: "all",
      selectedRegion: "all",
      statusFilter: "all",
      searchQuery: "",
      currentPage: 1,
    }),
  } = $props();

  let selectedMonth = $derived(filters.selectedMonth ?? "all");
  let selectedRegion = $derived(filters.selectedRegion ?? "all");
  let searchQuery = $derived(filters.searchQuery ?? "");
  let statusFilter = $derived(filters.statusFilter ?? "all");
  let currentPage = $derived(filters.currentPage ?? 1);
  const pageSize = 12;

  const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const TIME_BUCKETS = [
    { key: "Morning", label: "Morning (6a-12p)" },
    { key: "Afternoon", label: "Afternoon (12p-6p)" },
    { key: "Evening", label: "Evening (6p-12a)" },
    { key: "Night", label: "Night (12a-6a)" },
  ];

  const ET_PARTS_FMT = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function toDate(val) {
    if (val == null || val === "") return null;
    if (val instanceof Date) return Number.isNaN(val.getTime()) ? null : val;
    if (typeof val === "bigint" || typeof val === "number") {
      const n = Number(val);
      if (!Number.isFinite(n)) return null;
      const ms = Math.abs(n) > 1e13 ? n / 1000 : n;
      const d = new Date(ms);
      return Number.isNaN(d.getTime()) ? null : d;
    }
    const d = new Date(String(val));
    return Number.isNaN(d.getTime()) ? null : d;
  }

  function getEtDayAndTime(val) {
    const d = toDate(val);
    if (!d) return null;
    const parts = ET_PARTS_FMT.formatToParts(d);
    const map = {};
    for (const p of parts) {
      map[p.type] = p.value;
    }
    const hour = Number(map.hour);
    const minute = Number(map.minute);
    if (!Number.isFinite(hour) || !Number.isFinite(minute)) return null;
    return { weekday: map.weekday, hour, minute };
  }

  function formatRegionLabel(ord) {
    if (ord.province && ord.province !== "Unknown") return ord.province;
    if (ord.province_code && ord.province_code !== "--") return ord.province_code;
    return "Unknown";
  }

  function formatAvgMinutes(totalMins) {
    const rounded = Math.round(totalMins) % 1440;
    const h24 = Math.floor(rounded / 60);
    const m = rounded % 60;
    const suffix = h24 >= 12 ? "PM" : "AM";
    const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
    return `${h12}:${String(m).padStart(2, "0")} ${suffix} ET`;
  }

  let availableMonths = $derived.by(() => {
    const months = new Set();
    for (const o of orders) {
      if (o.order_month) months.add(String(o.order_month));
    }
    return Array.from(months).sort((a, b) => b.localeCompare(a));
  });

  let availableRegions = $derived.by(() => {
    const regions = new Set();
    for (const o of orders) {
      regions.add(formatRegionLabel(o));
    }
    return Array.from(regions).sort((a, b) => a.localeCompare(b));
  });

  let scopedOrders = $derived.by(() => {
    let result = orders;
    if (selectedMonth !== "all") {
      result = result.filter((o) => String(o.order_month || "") === selectedMonth);
    }
    if (selectedRegion !== "all") {
      result = result.filter((o) => formatRegionLabel(o) === selectedRegion);
    }
    if (statusFilter !== "all") {
      result = result.filter((o) => o.financial_status === statusFilter);
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      result = result.filter(
        (o) =>
          String(o.order_id).includes(q) ||
          String(o.customer_id ?? "").toLowerCase().includes(q) ||
          String(o.customer_email || "")
            .toLowerCase()
            .includes(q),
      );
    }
    return result;
  });

  let firstPaidOrderByCustomer = $derived.by(() => {
    const firstMap = new Map();
    for (const o of orders) {
      if (o.financial_status !== "paid" || o.customer_id == null) continue;
      const cid = String(o.customer_id);
      const ts = toDate(o.order_timestamp)?.getTime() ?? 0;
      const oid = String(o.order_id);
      const prev = firstMap.get(cid);
      if (!prev || ts < prev.ts || (ts === prev.ts && oid < prev.oid)) {
        firstMap.set(cid, { ts, oid });
      }
    }
    return firstMap;
  });

  let orderSummaryStats = $derived.by(() => {
    let totalItems = 0;
    let multiItemOrders = 0;
    let paidRevenue = 0;
    let paidOrders = 0;
    let repeatRevenue = 0;
    let newRevenue = 0;

    for (const o of scopedOrders) {
      const items = Number(o.item_count) || 0;
      totalItems += items;
      if (items >= 2) multiItemOrders += 1;

      if (o.financial_status === "paid") {
        const net = Number(o.net_revenue) || 0;
        paidRevenue += net;
        paidOrders += 1;
        const cid = o.customer_id != null ? String(o.customer_id) : null;
        const first = cid ? firstPaidOrderByCustomer.get(cid) : null;
        if (first && first.oid !== String(o.order_id)) {
          repeatRevenue += net;
        } else {
          newRevenue += net;
        }
      }
    }

    const avgItems = scopedOrders.length > 0 ? totalItems / scopedOrders.length : 0;
    const multiItemPct =
      scopedOrders.length > 0 ? Math.round((multiItemOrders / scopedOrders.length) * 100) : 0;
    const repeatSharePct = paidRevenue > 0 ? Math.round((repeatRevenue / paidRevenue) * 100) : 0;

    return {
      totalCount: scopedOrders.length,
      paidOrders,
      paidRevenue,
      avgItems,
      multiItemPct,
      repeatRevenue,
      newRevenue,
      repeatSharePct,
    };
  });

  function exportOrdersCsv() {
    downloadCsv(
      `orders-${selectedMonth}-${selectedRegion}.csv`,
      [
        { label: "order_id", key: "order_id" },
        { label: "customer_id", key: "customer_id" },
        { label: "customer_email", key: "customer_email" },
        { label: "order_timestamp", key: "order_timestamp" },
        { label: "order_month", key: "order_month" },
        { label: "province", key: "province" },
        { label: "province_code", key: "province_code" },
        { label: "transit_days", key: "transit_days" },
        { label: "financial_status", key: "financial_status" },
        { label: "item_count", key: "item_count" },
        { label: "total_amount", key: "total_amount" },
        { label: "net_revenue", key: "net_revenue" },
      ],
      scopedOrders,
    );
  }

  let orderAnalytics = $derived.by(() => {
    const regionCounts = new Map();
    const weekdayCounts = new Map(WEEKDAYS.map((d) => [d, 0]));
    const bucketCounts = new Map(TIME_BUCKETS.map((b) => [b.key, 0]));
    let minuteSum = 0;
    let timedOrders = 0;

    for (const ord of scopedOrders) {
      const region = formatRegionLabel(ord);
      regionCounts.set(region, (regionCounts.get(region) || 0) + 1);

      const et = getEtDayAndTime(ord.order_timestamp);
      if (et) {
        if (weekdayCounts.has(et.weekday)) {
          weekdayCounts.set(et.weekday, weekdayCounts.get(et.weekday) + 1);
        }
        let bucket = "Night";
        if (et.hour >= 6 && et.hour < 12) bucket = "Morning";
        else if (et.hour >= 12 && et.hour < 18) bucket = "Afternoon";
        else if (et.hour >= 18) bucket = "Evening";
        bucketCounts.set(bucket, bucketCounts.get(bucket) + 1);

        minuteSum += et.hour * 60 + et.minute;
        timedOrders += 1;
      }
    }

    const topRegions = Array.from(regionCounts.entries())
      .map(([region, count]) => ({ region, count }))
      .sort((a, b) => b.count - a.count || a.region.localeCompare(b.region))
      .slice(0, 8);

    const weekdayRows = WEEKDAYS.map((day) => ({
      day,
      count: weekdayCounts.get(day) || 0,
    }));

    const timeBucketRows = TIME_BUCKETS.map((b) => ({
      key: b.key,
      label: b.label,
      count: bucketCounts.get(b.key) || 0,
    }));

    const avgOrderTimeLabel = timedOrders > 0 ? formatAvgMinutes(minuteSum / timedOrders) : "-";

    return { topRegions, weekdayRows, timeBucketRows, avgOrderTimeLabel };
  });

  let topRegionsOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = orderAnalytics.topRegions;
    const total = scopedOrders.length || 1;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: "Urbanist, sans-serif" },
      grid: { top: 8, right: 24, bottom: 20, left: 12, containLabel: true },
      tooltip: {
        trigger: "axis",
        confine: true,
        backgroundColor: c.surface,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: { color: c.text, fontSize: 12 },
        axisPointer: { type: "shadow" },
        formatter: (params) => {
          const item = params?.[0];
          const row = rows[item?.dataIndex];
          if (!row) return "";
          const share = ((row.count / total) * 100).toFixed(1);
          return `<div style="font-weight:600;margin-bottom:2px;">${escapeHtml(row.region)}</div><div>${row.count} orders (${share}%)</div>`;
        },
      },
      xAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: c.faint, fontSize: 11 },
        splitLine: { lineStyle: { color: c.line, type: "dashed" } },
      },
      yAxis: {
        type: "category",
        inverse: true,
        data: rows.map((r) => r.region),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11 },
      },
      series: [
        {
          name: "Orders",
          type: "bar",
          barMaxWidth: 14,
          data: rows.map((r) => r.count),
          itemStyle: { color: c.primary, borderRadius: [0, 4, 4, 0] },
        },
      ],
    };
  });

  let weekdayOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = orderAnalytics.weekdayRows;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: "Urbanist, sans-serif" },
      grid: { top: 14, right: 14, bottom: 26, left: 14, containLabel: true },
      tooltip: {
        trigger: "axis",
        confine: true,
        backgroundColor: c.surface,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: { color: c.text, fontSize: 12 },
        axisPointer: { type: "shadow" },
        formatter: (params) => {
          const item = params?.[0];
          const row = rows[item?.dataIndex];
          if (!row) return "";
          return `<div style="font-weight:600;margin-bottom:2px;">${escapeHtml(row.day)}</div><div>${row.count} orders</div>`;
        },
      },
      xAxis: {
        type: "category",
        data: rows.map((r) => r.day),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11 },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: c.faint, fontSize: 11 },
        splitLine: { lineStyle: { color: c.line, type: "dashed" } },
      },
      series: [
        {
          name: "Orders",
          type: "bar",
          barMaxWidth: 22,
          data: rows.map((r) => r.count),
          itemStyle: { color: c.primary, borderRadius: [4, 4, 0, 0] },
        },
      ],
    };
  });

  let timeBucketOption = $derived.by(() => {
    void isDark;
    const c = readChartColors();
    const rows = orderAnalytics.timeBucketRows;
    const total = scopedOrders.length || 1;
    return {
      animationDuration: 300,
      textStyle: { fontFamily: "Urbanist, sans-serif" },
      grid: { top: 14, right: 14, bottom: 26, left: 14, containLabel: true },
      tooltip: {
        trigger: "axis",
        confine: true,
        backgroundColor: c.surface,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: { color: c.text, fontSize: 12 },
        axisPointer: { type: "shadow" },
        formatter: (params) => {
          const item = params?.[0];
          const row = rows[item?.dataIndex];
          if (!row) return "";
          const share = ((row.count / total) * 100).toFixed(1);
          return `<div style="font-weight:600;margin-bottom:2px;">${escapeHtml(row.label)}</div><div>${row.count} orders (${share}%)</div>`;
        },
      },
      xAxis: {
        type: "category",
        data: rows.map((r) => r.key),
        axisLine: { lineStyle: { color: c.line } },
        axisTick: { show: false },
        axisLabel: { color: c.faint, fontSize: 11 },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: c.faint, fontSize: 11 },
        splitLine: { lineStyle: { color: c.line, type: "dashed" } },
      },
      series: [
        {
          name: "Orders",
          type: "bar",
          barMaxWidth: 28,
          data: rows.map((r) => r.count),
          itemStyle: { color: c.up, borderRadius: [4, 4, 0, 0] },
        },
      ],
    };
  });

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

  let filteredOrders = $derived(() => scopedOrders);

  let totalPages = $derived(Math.ceil(filteredOrders().length / pageSize) || 1);
  let safePage = $derived(Math.min(currentPage, totalPages));
  let paginatedOrders = $derived(() => {
    const start = (safePage - 1) * pageSize;
    return filteredOrders().slice(start, start + pageSize);
  });
</script>

<div class="orders-shell">
  <div class="view-toolbar" style="margin-bottom: 0;">
    <div class="toolbar-meta">
      Showing {scopedOrders.length.toLocaleString()} of {orders.length.toLocaleString()} orders
    </div>
    <div class="toolbar-controls">
      <label class="filter-field" for="orders-month">
        <span class="filter-label">Month</span>
        <select
          id="orders-month"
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

      <label class="filter-field" for="orders-region">
        <span class="filter-label">Region</span>
        <select
          id="orders-region"
          class="filter-select"
          bind:value={filters.selectedRegion}
          onchange={() => {
            filters.currentPage = 1;
          }}
        >
          <option value="all">All Regions</option>
          {#each availableRegions as reg}
            <option value={reg}>{reg}</option>
          {/each}
        </select>
      </label>
    </div>
  </div>

  <div class="statbar" style="margin-bottom: 0;">
    <MetricCard
      label="Filtered Orders"
      value={orderSummaryStats.totalCount.toLocaleString()}
      subtext="{orderSummaryStats.paidOrders} settled transactions"
      badgeText={selectedMonth === "all" ? "All Time" : selectedMonth}
      badgeType="neutral"
    />
    <MetricCard
      label="Settled Revenue"
      value={formatCurrency(orderSummaryStats.paidRevenue)}
      subtext="Paid order net volume"
      badgeText="Paid"
      badgeType="up"
    />
    <MetricCard
      label="Avg Items / Order"
      value={orderSummaryStats.totalCount > 0 ? orderSummaryStats.avgItems.toFixed(2) : "-"}
      subtext="{orderSummaryStats.multiItemPct}% multi-item baskets"
      badgeText="Basket"
      badgeType="neutral"
    />
    <MetricCard
      label="Repeat Buyer Revenue"
      value="{orderSummaryStats.repeatSharePct}%"
      subtext="{formatCurrency(orderSummaryStats.repeatRevenue)} repeat vs {formatCurrency(orderSummaryStats.newRevenue)} new"
      badgeText={orderSummaryStats.repeatSharePct >= 30 ? "Repeat" : "Acquisition"}
      badgeType="neutral"
    />
  </div>

  <div class="orders-charts-grid">
    <div class="glass-panel chart-card">
      <div class="chart-card-head">
        <div>
          <h2 class="view-title">Top Regions by Order Count</h2>
          <p class="view-sub">Top 8 US states by order volume (<code>fct_orders.parquet</code>)</p>
        </div>
      </div>
      {#if orderAnalytics.topRegions.length === 0}
        <div class="empty-state">No regional order data available yet.</div>
      {:else}
        <EChart option={topRegionsOption} height="220px" {isDark} />
      {/if}
    </div>

    <div class="glass-panel chart-card">
      <div class="chart-card-head">
        <div>
          <h2 class="view-title">Orders by Day of Week</h2>
          <p class="view-sub">Weekly shopping cadence (US Eastern)</p>
        </div>
      </div>
      {#if orders.length === 0}
        <div class="empty-state">No order timing data available yet.</div>
      {:else}
        <EChart option={weekdayOption} height="220px" {isDark} />
      {/if}
    </div>

    <div class="glass-panel chart-card">
      <div class="chart-card-head">
        <div>
          <h2 class="view-title">Orders by Time of Day</h2>
          <p class="view-sub">Morning, afternoon, evening, and overnight</p>
        </div>
        <span class="badge badge--neutral num">Avg {orderAnalytics.avgOrderTimeLabel}</span>
      </div>
      {#if orders.length === 0}
        <div class="empty-state">No time-of-day data available yet.</div>
      {:else}
        <EChart option={timeBucketOption} height="220px" {isDark} />
      {/if}
    </div>
  </div>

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
          placeholder="Search order, customer ID, or email..."
          bind:value={filters.searchQuery}
          oninput={() => {
            filters.currentPage = 1;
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
            filters.statusFilter = "all";
            filters.currentPage = 1;
          }}
        >
          All ({orders.length})
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={statusFilter === "paid"}
          onclick={() => {
            filters.statusFilter = "paid";
            filters.currentPage = 1;
          }}
        >
          Paid
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={statusFilter === "partially_refunded"}
          onclick={() => {
            filters.statusFilter = "partially_refunded";
            filters.currentPage = 1;
          }}
        >
          Partial
        </button>
        <button
          type="button"
          class="pill-btn"
          class:is-active={statusFilter === "refunded"}
          onclick={() => {
            filters.statusFilter = "refunded";
            filters.currentPage = 1;
          }}
        >
          Refunded
        </button>
      </div>

      <button
        type="button"
        class="btn"
        disabled={scopedOrders.length === 0}
        onclick={exportOrdersCsv}
      >
        Export CSV
      </button>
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
              <div class="cust-cell">
                <span class="cust-email">{ord.customer_email || "Guest"}</span>
                <span class="order-id num">ID: {ord.customer_id ?? "-"}</span>
              </div>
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
  .orders-shell {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .orders-charts-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 16px;
  }

  @media (max-width: 1100px) {
    .orders-charts-grid {
      grid-template-columns: 1fr;
    }
  }

  .chart-card {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .chart-card-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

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

  .cust-cell {
    display: flex;
    flex-direction: column;
    gap: 2px;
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
