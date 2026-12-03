# E-Commerce Data Pipeline & Analytics Dashboard

An end-to-end e-commerce data pipeline and browser-based analytics dashboard. It ingests orders from the Shopify Admin REST API, joins external product COGS, daily ad spend, and storefront funnel telemetry in DuckDB, exports role-scoped Parquet marts to Cloudflare R2, and serves an authenticated Svelte 5 + DuckDB-Wasm dashboard on GitHub Pages.

**Live Dashboard:** https://haydermuhib.github.io/ecommerce-data-pipeline/

| Role | Username | Password | Access Level |
| :--- | :--- | :--- | :--- |
| Viewer | `viewer` | `vw-2vhc-wnft` | Aggregated `shared/` marts only (no PII) |
| Analyst | `analyst` | `an-af3x-968k` | `shared/` marts + row-level orders/customers with masked emails |
| Admin | `admin` | `ad-sgsn-s529` | Full unmasked access across all tables |

---

## Architecture

```text
  Shopify Orders API ──┐
  Product COGS (JSON) ─┼─> DuckDB (src/transform/models.py) ─> Tiered Parquet Marts
  Ad Spend & Funnel ───┘                                             │
                                                                     ▼
  Browser (Svelte 5 + DuckDB-Wasm) <── Cloudflare Worker (JWT/RBAC) <── Cloudflare R2
```

- **Ingestion & Seeding (`src/ingestion/`, `src/seeding/`):** Rate-limited Shopify REST client with cursor pagination, HTTP 429 backoff, and a probabilistic order simulator (US state weights, seasonal curves, retail hours, and fulfillment transit times).
- **Transformation (`src/transform/models.py`):** Builds Kimball fact/dimension tables (`fct_orders`, `dim_customers`) and six pre-aggregated shared marts (`mart_commercial_overview`, `mart_product_performance`, `mart_marketing_channels`, `mart_fulfillment_sla`, `mart_regional_sales`, `mart_cohort_retention`).
- **RBAC Gateway (`worker/src/`):** Cloudflare Worker verifying PBKDF2 passwords and HMAC-SHA256 JWTs before streaming Parquet files from R2:
  - `viewer`: aggregated `shared/` marts only.
  - `analyst`: `shared/` marts plus row-level `analyst/` tables with masked customer emails (`j***@gmail.com`).
  - `admin`: `shared/` marts plus full unmasked `admin/` tables.
- **Dashboard (`dashboard/`):** Static Svelte 5 app running DuckDB-Wasm and Apache ECharts in browser memory across six views: Overview (Revenue, Gross Profit/Margin, ROAS, CAC, Funnel), Merchandising (Pareto & SKU margin), Fulfillment (SLA & US state breakdown), Orders, Customers (RFM segments), and Cohort Retention Matrix.

---

<details>
<summary><b>Project Structure</b></summary>

```text
.
├── main.py                      # Pipeline CLI (seed, ingest, transform, export, run-all)
├── pixi.toml                    # Python environment and dependencies
├── src/
│   ├── seeding/                 # Catalog loader, order simulator, and Shopify pusher
│   ├── ingestion/               # Shared Shopify client, order extractor, external sources
│   ├── transform/               # DuckDB Kimball models and threshold config
│   └── export/                  # Cloudflare R2 Parquet uploader
├── worker/                      # Cloudflare Worker JWT auth and R2 RBAC gateway
├── dashboard/                   # Svelte 5 + Vite + DuckDB-Wasm + ECharts frontend
├── tests/                       # Pytest unit and transformation tests
└── .github/workflows/           # Daily cron pipeline and GitHub Pages deployment
```

</details>

<details>
<summary><b>Data Marts & Access Tiers</b></summary>

| Mart | Tier | Grain | Key Metrics |
| :--- | :--- | :--- | :--- |
| `mart_commercial_overview.parquet` | `shared` | Daily (UTC) | Revenue, orders, AOV, COGS, gross profit, ROAS, CAC, funnel conversion |
| `mart_product_performance.parquet` | `shared` | Month x SKU | Units sold, revenue, COGS, gross margin %, Pareto cumulative share |
| `mart_marketing_channels.parquet` | `shared` | Date x Channel | Spend, impressions, clicks, CPC, CTR across paid channels |
| `mart_fulfillment_sla.parquet` | `shared` | Month x Transit Days | On-time vs. SLA breach volume and exposed order value |
| `mart_regional_sales.parquet` | `shared` | Month x State | Orders, tracked orders, revenue, average transit days, SLA breaches |
| `mart_cohort_retention.parquet` | `shared` | Cohort x Month Offset | Cohort size, active paid buyers, retention rate |
| `fct_orders.parquet` | `analyst`, `admin` | Order | Order timestamp, financial status, item count, transit days, net revenue |
| `dim_customers.parquet` | `analyst`, `admin` | Customer | Cohort, lifetime orders/spend, recency, R/F/M scores, RFM segment |

</details>

<details>
<summary><b>Local Setup & CLI Commands</b></summary>

1. **Install Python and Node dependencies:**
   ```bash
   pixi install
   cd worker && npm install
   cd ../dashboard && npm install
   ```

2. **Run the pipeline locally:**
   ```bash
   pixi run python main.py ingest
   pixi run python main.py transform
   pixi run python main.py export
   ```

3. **Run local dev servers (Worker + Dashboard):**
   ```bash
   cd worker && npx wrangler dev
   cd dashboard && npm run dev
   ```

4. **Run tests and production build:**
   ```bash
   pixi run pytest -v
   cd worker && node --test test/index.test.mjs
   cd dashboard && npm run build
   ```

</details>
