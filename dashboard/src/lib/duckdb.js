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

const SHARED_MARTS = [
  'mart_cohort_retention.parquet',
  'mart_commercial_overview.parquet',
  'mart_product_performance.parquet',
  'mart_fulfillment_sla.parquet',
  'mart_regional_sales.parquet',
  'mart_marketing_channels.parquet',
];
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
let initGeneration = 0;

async function closeResources(targetConn, targetDb, targetWorker) {
  if (targetConn) {
    await targetConn.close().catch(() => {});
  }
  if (targetDb) {
    await targetDb.terminate().catch(() => {});
  }
  if (targetWorker) {
    targetWorker.terminate();
  }
}

async function teardownDuckDB() {
  const prevConn = conn;
  const prevDb = db;
  const prevWorker = workerInstance;
  activeSessionKey = null;
  conn = null;
  db = null;
  workerInstance = null;
  await closeResources(prevConn, prevDb, prevWorker);
}

/**
 * Close the active DuckDB connection and terminate the Web Worker instance.
 */
export async function resetDuckDB() {
  initGeneration += 1;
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

  const myGen = ++initGeneration;

  const ensureCurrentGeneration = () => {
    if (myGen !== initGeneration) {
      throw new Error('DuckDB initialization superseded.');
    }
  };

  const currentPromise = (async () => {
    let localWorker = null;
    let localDb = null;
    let localConn = null;

    try {
      await teardownDuckDB();
      ensureCurrentGeneration();

      const bundle = await duckdb.selectBundle(MANUAL_BUNDLES);
      ensureCurrentGeneration();

      localWorker = new Worker(bundle.mainWorker);
      const logger = new duckdb.ConsoleLogger();
      localDb = new duckdb.AsyncDuckDB(logger, localWorker);

      const mainModuleUrl = new URL(bundle.mainModule, window.location.href).href;
      const pthreadUrl = bundle.pthreadWorker
        ? new URL(bundle.pthreadWorker, window.location.href).href
        : null;
      await localDb.instantiate(mainModuleUrl, pthreadUrl);
      ensureCurrentGeneration();

      const files = ROLE_MARTS[role] || ROLE_MARTS.viewer;
      const apiBase = getApiBaseUrl();

      const buffers = await Promise.all(
        files.map(async (file) => {
          const res = await fetch(`${apiBase}/marts/${file}`, {
            headers: { Authorization: `Bearer ${token}` },
            cache: 'no-store',
          });
          ensureCurrentGeneration();

          if (!res.ok) {
            const err = new Error(`Failed to load ${file} (${res.status})`);
            err.status = res.status;
            throw err;
          }
          const buffer = await res.arrayBuffer();
          ensureCurrentGeneration();
          return { file, buffer };
        })
      );

      for (const { file, buffer } of buffers) {
        await localDb.registerFileBuffer(file, new Uint8Array(buffer));
        ensureCurrentGeneration();
      }

      localConn = await localDb.connect();
      ensureCurrentGeneration();

      await Promise.all(
        files.map((file) => {
          const viewName = file.replace('.parquet', '');
          return localConn.query(`CREATE OR REPLACE VIEW ${viewName} AS SELECT * FROM '${file}';`);
        })
      );
      ensureCurrentGeneration();

      ensureCurrentGeneration();
      workerInstance = localWorker;
      db = localDb;
      conn = localConn;
      activeSessionKey = sessionKey;
      return localConn;
    } catch (err) {
      await closeResources(localConn, localDb, localWorker);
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

function normalizeArrowEpochMs(raw) {
  if (raw === null || raw === undefined) return null;
  if (raw instanceof Date) return Number.isNaN(raw.getTime()) ? null : raw;
  const num = typeof raw === 'bigint' ? Number(raw) : Number(raw);
  if (Number.isFinite(num)) {
    // Microsecond or nanosecond epochs exceed realistic millisecond ranges (~year 3000 = 3.25e13)
    const ms = Math.abs(num) > 1e14 ? Math.trunc(num / 1000) : num;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  const d = new Date(String(raw));
  return Number.isNaN(d.getTime()) ? null : d;
}

function normalizeRow(rawRow, fieldKinds) {
  const out = {};
  for (const [key, val] of Object.entries(rawRow)) {
    if (val === null || val === undefined) {
      out[key] = val;
      continue;
    }
    const kind = fieldKinds.get(key);
    if (kind === 'date') {
      const d = normalizeArrowEpochMs(val);
      out[key] = d ? d.toISOString().slice(0, 10) : String(val);
    } else if (kind === 'timestamp') {
      const d = normalizeArrowEpochMs(val);
      out[key] = d ? d.toISOString() : String(val);
    } else if (typeof val === 'bigint') {
      out[key] = Number(val);
    } else {
      out[key] = val;
    }
  }
  return out;
}

/**
 * Execute a SQL query against the authenticated DuckDB session and return normalized row objects.
 */
export async function queryDuckDB(sql, token, role) {
  const c = await initDuckDB(token, role);
  const arrowResult = await c.query(sql);
  const fieldKinds = new Map();
  for (const field of arrowResult.schema?.fields || []) {
    const typeName = String(field.type || '');
    if (typeName.startsWith('Date')) {
      fieldKinds.set(field.name, 'date');
    } else if (typeName.startsWith('Timestamp')) {
      fieldKinds.set(field.name, 'timestamp');
    }
  }
  return arrowResult.toArray().map((row) => normalizeRow(row.toJSON(), fieldKinds));
}
