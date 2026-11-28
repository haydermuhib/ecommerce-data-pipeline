import * as duckdb from '@duckdb/duckdb-wasm';
import duckdb_wasm from '@duckdb/duckdb-wasm/dist/duckdb-mvp.wasm?url';
import mvp_worker from '@duckdb/duckdb-wasm/dist/duckdb-browser-mvp.worker.js?url';
import duckdb_wasm_eh from '@duckdb/duckdb-wasm/dist/duckdb-eh.wasm?url';
import eh_worker from '@duckdb/duckdb-wasm/dist/duckdb-browser-eh.worker.js?url';

const MANUAL_BUNDLES = {
  mvp: {
    mainModule: duckdb_wasm,
    mainWorker: mvp_worker,
  },
  eh: {
    mainModule: duckdb_wasm_eh,
    mainWorker: eh_worker,
  },
};

let db = null;
let conn = null;

export async function initDuckDB() {
  if (conn) return conn;

  const bundle = await duckdb.selectBundle(MANUAL_BUNDLES);
  // Direct worker instantiation avoids Emscripten blob URL base-path resolution failures
  const worker = new Worker(bundle.mainWorker);
  const logger = new duckdb.ConsoleLogger();
  db = new duckdb.AsyncDuckDB(logger, worker);
  
  const mainModuleUrl = new URL(bundle.mainModule, window.location.href).href;
  const pthreadUrl = bundle.pthreadWorker ? new URL(bundle.pthreadWorker, window.location.href).href : null;
  await db.instantiate(mainModuleUrl, pthreadUrl);

  // Register parquet marts in-memory from local assets
  const files = [
    'fct_orders.parquet',
    'dim_customers.parquet',
    'mart_cohort_retention.parquet',
    'mart_commercial_overview.parquet',
  ];

  const baseUrl = import.meta.env.BASE_URL.endsWith('/')
    ? import.meta.env.BASE_URL
    : `${import.meta.env.BASE_URL}/`;

  for (const file of files) {
    try {
      const res = await fetch(`${baseUrl}data/${file}`);
      if (res.ok) {
        const buffer = await res.arrayBuffer();
        await db.registerFileBuffer(file, new Uint8Array(buffer));
      } else {
        console.warn(`Fetch returned ${res.status} for ${baseUrl}data/${file}`);
      }
    } catch (err) {
      console.warn(`Could not load ${file}:`, err);
    }
  }

  conn = await db.connect();

  // Create clean views mapping directly to the registered parquet files
  const views = [
    { name: 'fct_orders', file: 'fct_orders.parquet' },
    { name: 'dim_customers', file: 'dim_customers.parquet' },
    { name: 'mart_cohort_retention', file: 'mart_cohort_retention.parquet' },
    { name: 'mart_commercial_overview', file: 'mart_commercial_overview.parquet' },
  ];

  for (const v of views) {
    try {
      await conn.query(`CREATE OR REPLACE VIEW ${v.name} AS SELECT * FROM '${v.file}';`);
    } catch (viewErr) {
      console.warn(`Error creating view ${v.name}:`, viewErr);
    }
  }

  return conn;
}

export async function queryDuckDB(sql) {
  const c = await initDuckDB();
  const arrowResult = await c.query(sql);
  return arrowResult.toArray().map((row) => row.toJSON());
}
