import * as duckdb from '@duckdb/duckdb-wasm';
import duckdb_wasm from '@duckdb/duckdb-wasm/dist/duckdb-mvp.wasm?url';
import mvp_worker from '@duckdb/duckdb-wasm/dist/duckdb-browser-mvp.worker.js?url';
import duckdb_wasm_eh from '@duckdb/duckdb-wasm/dist/duckdb-eh.wasm?url';
import eh_worker from '@duckdb/duckdb-wasm/dist/duckdb-browser-eh.worker.js?url';
import { getApiBaseUrl } from './auth.js';

const MANUAL_BUNDLES = {
  mvp: { mainModule: duckdb_wasm, mainWorker: mvp_worker },
  eh: { mainModule: duckdb_wasm_eh, mainWorker: eh_worker },
};

const SHARED_MARTS = ['mart_cohort_retention.parquet', 'mart_commercial_overview.parquet'];
const ANALYST_MARTS = ['fct_orders.parquet', 'dim_customers.parquet', ...SHARED_MARTS];

const ROLE_MARTS = {
  viewer: SHARED_MARTS,
  analyst: ANALYST_MARTS,
  admin: ANALYST_MARTS,
};

let db = null;
let conn = null;
let workerInstance = null;
let activeSessionKey = null;
let initPromise = null;
let initPromiseKey = null;

async function teardownDuckDB() {
  activeSessionKey = null;
  if (conn) {
    await conn.close().catch(() => {});
    conn = null;
  }
  if (db) {
    await db.terminate().catch(() => {});
    db = null;
  }
  if (workerInstance) {
    workerInstance.terminate();
    workerInstance = null;
  }
}

/**
 * Close the active DuckDB connection and terminate the Web Worker instance.
 */
export async function resetDuckDB() {
  initPromise = null;
  initPromiseKey = null;
  await teardownDuckDB();
}

/**
 * Initialize in-browser DuckDB-Wasm and mount only the Parquet marts authorized for the role.
 */
export async function initDuckDB(token, role) {
  if (!token || !role) {
    throw new Error('Authentication required before loading analytical marts.');
  }

  const sessionKey = `${role}:${token}`;
  if (conn && activeSessionKey === sessionKey) {
    return conn;
  }
  if (initPromise && initPromiseKey === sessionKey) {
    return initPromise;
  }

  const currentPromise = (async () => {
    await teardownDuckDB();

    try {
      const bundle = await duckdb.selectBundle(MANUAL_BUNDLES);
      workerInstance = new Worker(bundle.mainWorker);
      const logger = new duckdb.ConsoleLogger();
      db = new duckdb.AsyncDuckDB(logger, workerInstance);

      const mainModuleUrl = new URL(bundle.mainModule, window.location.href).href;
      const pthreadUrl = bundle.pthreadWorker
        ? new URL(bundle.pthreadWorker, window.location.href).href
        : null;
      await db.instantiate(mainModuleUrl, pthreadUrl);

      const files = ROLE_MARTS[role] || ROLE_MARTS.viewer;
      const apiBase = getApiBaseUrl();

      for (const file of files) {
        const res = await fetch(`${apiBase}/marts/${file}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!res.ok) {
          const err = new Error(`Failed to load ${file} (${res.status})`);
          err.status = res.status;
          throw err;
        }
        const buffer = await res.arrayBuffer();
        await db.registerFileBuffer(file, new Uint8Array(buffer));
      }

      conn = await db.connect();

      for (const file of files) {
        const viewName = file.replace('.parquet', '');
        await conn.query(`CREATE OR REPLACE VIEW ${viewName} AS SELECT * FROM '${file}';`);
      }

      activeSessionKey = sessionKey;
      return conn;
    } catch (err) {
      await teardownDuckDB();
      throw err;
    } finally {
      if (initPromise === currentPromise) {
        initPromise = null;
        initPromiseKey = null;
      }
    }
  })();

  initPromise = currentPromise;
  initPromiseKey = sessionKey;
  return currentPromise;
}

/**
 * Execute a SQL query against the authenticated DuckDB session and return plain row objects.
 */
export async function queryDuckDB(sql, token, role) {
  const c = await initDuckDB(token, role);
  const arrowResult = await c.query(sql);
  return arrowResult.toArray().map((row) => row.toJSON());
}
