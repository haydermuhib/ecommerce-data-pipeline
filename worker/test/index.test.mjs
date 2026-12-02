import test from 'node:test';
import assert from 'node:assert/strict';
import worker from '../src/index.js';
import { hashPassword, signJwt } from '../src/auth.js';

const JWT_SECRET = 'test-signing-secret-with-sufficient-entropy-32bytes';

async function buildMockEnv({ loginLimitOk = true, dataLimitOk = true } = {}) {
  const viewerHash = await hashPassword('viewer-pass', '0102030405060708', 1000);
  const analystHash = await hashPassword('analyst-pass', '1112131415161718', 1000);
  const adminHash = await hashPassword('admin-pass', '2122232425262728', 1000);

  const objects = new Map([
    ['marts/shared/mart_commercial_overview.parquet', new TextEncoder().encode('SHARED_OVERVIEW_BYTES')],
    ['marts/shared/mart_cohort_retention.parquet', new TextEncoder().encode('SHARED_COHORT_BYTES')],
    ['marts/shared/mart_product_performance.parquet', new TextEncoder().encode('SHARED_PRODUCT_BYTES')],
    ['marts/shared/mart_fulfillment_sla.parquet', new TextEncoder().encode('SHARED_FULFILLMENT_BYTES')],
    ['marts/shared/mart_regional_sales.parquet', new TextEncoder().encode('SHARED_REGIONAL_BYTES')],
    ['marts/analyst/fct_orders.parquet', new TextEncoder().encode('ANALYST_MASKED_ORDERS')],
    ['marts/analyst/dim_customers.parquet', new TextEncoder().encode('ANALYST_MASKED_CUSTOMERS')],
    ['marts/admin/fct_orders.parquet', new TextEncoder().encode('ADMIN_UNMASKED_ORDERS')],
    ['marts/admin/dim_customers.parquet', new TextEncoder().encode('ADMIN_UNMASKED_CUSTOMERS')],
  ]);

  return {
    ALLOWED_ORIGINS: 'https://haydermuhib.github.io,http://localhost:5173',
    JWT_SIGNING_SECRET: JWT_SECRET,
    AUTH_USERS_JSON: JSON.stringify({
      viewer: { role: 'viewer', salt: '0102030405060708', hash: viewerHash, iterations: 1000 },
      analyst: { role: 'analyst', salt: '1112131415161718', hash: analystHash, iterations: 1000 },
      admin: { role: 'admin', salt: '2122232425262728', hash: adminHash, iterations: 1000 },
    }),
    LOGIN_LIMITER: {
      limit: async () => ({ success: loginLimitOk }),
    },
    DATA_LIMITER: {
      limit: async () => ({ success: dataLimitOk }),
    },
    MARTS_BUCKET: {
      head: async (key) => {
        const data = objects.get(key);
        if (!data) return null;
        return {
          size: data.length,
          httpEtag: `"etag-${key}"`,
          writeHttpMetadata: (headers) => headers.set('Content-Type', 'application/vnd.apache.parquet'),
        };
      },
      get: async (key, options = {}) => {
        const data = objects.get(key);
        if (!data) return null;

        const etag = `"etag-${key}"`;
        const ifNoneMatch = options.onlyIf?.get?.('If-None-Match');
        if (ifNoneMatch && ifNoneMatch === etag) {
          return {
            size: data.length,
            httpEtag: etag,
            writeHttpMetadata: (headers) => headers.set('Content-Type', 'application/vnd.apache.parquet'),
          };
        }
        const ifMatch = options.onlyIf?.get?.('If-Match');
        if (ifMatch && ifMatch !== etag) {
          return {
            size: data.length,
            httpEtag: etag,
            writeHttpMetadata: (headers) => headers.set('Content-Type', 'application/vnd.apache.parquet'),
          };
        }

        const rangeHeader = options.range?.get?.('Range');
        if (rangeHeader && rangeHeader.startsWith('bytes=')) {
          if (rangeHeader.startsWith('bytes=-')) {
            const suffix = Number(rangeHeader.slice('bytes=-'.length));
            if (!Number.isFinite(suffix) || suffix <= 0) {
              throw new Error('The requested range is not satisfiable (10039)');
            }
            const length = Math.min(suffix, data.length);
            const slice = data.slice(data.length - length);
            return {
              body: new Response(slice).body,
              size: data.length,
              httpEtag: etag,
              range: { suffix },
              writeHttpMetadata: (headers) => headers.set('Content-Type', 'application/vnd.apache.parquet'),
            };
          }

          const [startStr, endStr] = rangeHeader.replace('bytes=', '').split('-');
          const start = Number(startStr);
          const end = endStr ? Math.min(Number(endStr), data.length - 1) : data.length - 1;
          if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || start >= data.length || end < start) {
            throw new Error('The requested range is not satisfiable (10039)');
          }
          const slice = data.slice(start, end + 1);
          // Cloudflare R2 sets object.size to the full object length and object.range to the resolved slice.
          return {
            body: new Response(slice).body,
            size: data.length,
            httpEtag: etag,
            range: { offset: start, length: slice.length },
            writeHttpMetadata: (headers) => headers.set('Content-Type', 'application/vnd.apache.parquet'),
          };
        }

        return {
          body: new Response(data).body,
          size: data.length,
          httpEtag: etag,
          ...(options.range ? { range: { offset: 0, length: data.length } } : {}),
          writeHttpMetadata: (headers) => headers.set('Content-Type', 'application/vnd.apache.parquet'),
        };
      },
    },
  };
}

async function loginAs(env, username, password) {
  const req = new Request('https://gateway.example/auth/login', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Origin: 'https://haydermuhib.github.io',
    },
    body: JSON.stringify({ username, password }),
  });
  return worker.fetch(req, env);
}

test('OPTIONS preflight sets CORS headers for allowed origin and omits for disallowed origin', async () => {
  const env = await buildMockEnv();

  const allowedRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      method: 'OPTIONS',
      headers: { Origin: 'https://haydermuhib.github.io' },
    }),
    env
  );
  assert.equal(allowedRes.status, 204);
  assert.equal(allowedRes.headers.get('Access-Control-Allow-Origin'), 'https://haydermuhib.github.io');

  const blockedRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      method: 'OPTIONS',
      headers: { Origin: 'https://evil.example' },
    }),
    env
  );
  assert.equal(blockedRes.headers.get('Access-Control-Allow-Origin'), null);
});

test('unauthenticated requests to /marts and /auth/me fail with 401', async () => {
  const env = await buildMockEnv();
  const res = await worker.fetch(new Request('https://gateway.example/marts/mart_commercial_overview.parquet'), env);
  assert.equal(res.status, 401);

  const meRes = await worker.fetch(new Request('https://gateway.example/auth/me'), env);
  assert.equal(meRes.status, 401);
});

test('authenticated /auth/me returns user identity and rejects expired tokens', async () => {
  const env = await buildMockEnv();
  const loginRes = await loginAs(env, 'analyst', 'analyst-pass');
  assert.equal(loginRes.status, 200);
  const { token } = await loginRes.json();

  const meRes = await worker.fetch(
    new Request('https://gateway.example/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
    }),
    env
  );
  assert.equal(meRes.status, 200);
  const me = await meRes.json();
  assert.equal(me.username, 'analyst');
  assert.equal(me.role, 'analyst');
  assert.equal(typeof me.expiresAt, 'number');

  const expired = await signJwt({ sub: 'analyst', role: 'analyst' }, JWT_SECRET, -10);
  const expiredRes = await worker.fetch(
    new Request('https://gateway.example/auth/me', {
      headers: { Authorization: `Bearer ${expired.token}` },
    }),
    env
  );
  assert.equal(expiredRes.status, 401);
});

test('invalid password returns 401, prototype usernames are rejected, and rate limit returns 429', async () => {
  const env = await buildMockEnv();
  const badRes = await loginAs(env, 'viewer', 'wrong-password');
  assert.equal(badRes.status, 401);

  const protoRes = await loginAs(env, 'toString', 'viewer-pass');
  assert.equal(protoRes.status, 401);

  const throttledEnv = await buildMockEnv({ loginLimitOk: false });
  const rateRes = await loginAs(throttledEnv, 'viewer', 'viewer-pass');
  assert.equal(rateRes.status, 429);
});

test('viewer can fetch shared marts but receives 403 on fct_orders and dim_customers', async () => {
  const env = await buildMockEnv();
  const loginRes = await loginAs(env, 'viewer', 'viewer-pass');
  assert.equal(loginRes.status, 200);
  const { token, role } = await loginRes.json();
  assert.equal(role, 'viewer');

  const expectedSharedMarts = [
    ['mart_commercial_overview.parquet', 'SHARED_OVERVIEW_BYTES'],
    ['mart_cohort_retention.parquet', 'SHARED_COHORT_BYTES'],
    ['mart_product_performance.parquet', 'SHARED_PRODUCT_BYTES'],
    ['mart_fulfillment_sla.parquet', 'SHARED_FULFILLMENT_BYTES'],
    ['mart_regional_sales.parquet', 'SHARED_REGIONAL_BYTES'],
  ];

  for (const [filename, expectedBody] of expectedSharedMarts) {
    const okRes = await worker.fetch(
      new Request(`https://gateway.example/marts/${filename}`, {
        headers: { Authorization: `Bearer ${token}`, Origin: 'https://haydermuhib.github.io' },
      }),
      env
    );
    assert.equal(okRes.status, 200);
    assert.equal(await okRes.text(), expectedBody);
    assert.equal(okRes.headers.get('Access-Control-Allow-Origin'), 'https://haydermuhib.github.io');
  }

  const forbiddenOrders = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: { Authorization: `Bearer ${token}` },
    }),
    env
  );
  assert.equal(forbiddenOrders.status, 403);

  const forbiddenCustomers = await worker.fetch(
    new Request('https://gateway.example/marts/dim_customers.parquet', {
      headers: { Authorization: `Bearer ${token}` },
    }),
    env
  );
  assert.equal(forbiddenCustomers.status, 403);
});

test('analyst receives masked analyst tier while admin receives unmasked admin tier', async () => {
  const env = await buildMockEnv();

  const analystLogin = await (await loginAs(env, 'analyst', 'analyst-pass')).json();
  const adminLogin = await (await loginAs(env, 'admin', 'admin-pass')).json();

  const analystOrders = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: { Authorization: `Bearer ${analystLogin.token}` },
    }),
    env
  );
  assert.equal(analystOrders.status, 200);
  assert.equal(await analystOrders.text(), 'ANALYST_MASKED_ORDERS');

  const adminOrders = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: { Authorization: `Bearer ${adminLogin.token}` },
    }),
    env
  );
  assert.equal(adminOrders.status, 200);
  assert.equal(await adminOrders.text(), 'ADMIN_UNMASKED_ORDERS');
});

test('Range request returns 206 Partial Content for offset, suffix, and 416 on unsatisfiable ranges', async () => {
  const env = await buildMockEnv();
  const adminLogin = await (await loginAs(env, 'admin', 'admin-pass')).json();

  const rangeRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: {
        Authorization: `Bearer ${adminLogin.token}`,
        Range: 'bytes=0-4',
      },
    }),
    env
  );
  assert.equal(rangeRes.status, 206);
  assert.equal(rangeRes.headers.get('Content-Range'), 'bytes 0-4/21');
  assert.equal(rangeRes.headers.get('Content-Length'), '5');
  assert.equal(await rangeRes.text(), 'ADMIN');

  const suffixRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: {
        Authorization: `Bearer ${adminLogin.token}`,
        Range: 'bytes=-5',
      },
    }),
    env
  );
  assert.equal(suffixRes.status, 206);
  assert.equal(suffixRes.headers.get('Content-Range'), 'bytes 16-20/21');
  assert.equal(suffixRes.headers.get('Content-Length'), '5');
  assert.equal(await suffixRes.text(), 'RDERS');

  const invalidRangeRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: {
        Authorization: `Bearer ${adminLogin.token}`,
        Range: 'bytes=999-1005',
      },
    }),
    env
  );
  assert.equal(invalidRangeRes.status, 416);

  const customErrorEnv = await buildMockEnv();
  customErrorEnv.MARTS_BUCKET.get = async () => {
    throw new Error('Range not satisfiable');
  };
  const notSatisfiableRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: {
        Authorization: `Bearer ${adminLogin.token}`,
        Range: 'bytes=0-4',
      },
    }),
    customErrorEnv
  );
  assert.equal(notSatisfiableRes.status, 416);
});

test('conditional onlyIf GET returns 304 and 412 without body', async () => {
  const env = await buildMockEnv();
  const adminLogin = await (await loginAs(env, 'admin', 'admin-pass')).json();

  const notModifiedRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: {
        Authorization: `Bearer ${adminLogin.token}`,
        'If-None-Match': '"etag-marts/admin/fct_orders.parquet"',
      },
    }),
    env
  );
  assert.equal(notModifiedRes.status, 304);
  assert.equal(await notModifiedRes.text(), '');

  const preconditionFailedRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      headers: {
        Authorization: `Bearer ${adminLogin.token}`,
        'If-Match': '"stale-etag"',
      },
    }),
    env
  );
  assert.equal(preconditionFailedRes.status, 412);
  assert.equal(await preconditionFailedRes.text(), '');
});

test('misconfigured AUTH_USERS_JSON or JWT_SIGNING_SECRET returns structured 500 with CORS headers', async () => {
  const badUsersEnv = await buildMockEnv();
  badUsersEnv.AUTH_USERS_JSON = '{invalid-json';
  const badUsersRes = await loginAs(badUsersEnv, 'admin', 'admin-pass');
  assert.equal(badUsersRes.status, 500);
  assert.equal(badUsersRes.headers.get('Access-Control-Allow-Origin'), 'https://haydermuhib.github.io');
  assert.deepEqual(await badUsersRes.json(), { error: 'Authentication service misconfigured.' });

  const nullUsersEnv = await buildMockEnv();
  nullUsersEnv.AUTH_USERS_JSON = 'null';
  const nullUsersRes = await loginAs(nullUsersEnv, 'admin', 'admin-pass');
  assert.equal(nullUsersRes.status, 500);
  assert.equal(nullUsersRes.headers.get('Access-Control-Allow-Origin'), 'https://haydermuhib.github.io');
  assert.deepEqual(await nullUsersRes.json(), { error: 'Authentication service misconfigured.' });

  const arrayUsersEnv = await buildMockEnv();
  arrayUsersEnv.AUTH_USERS_JSON = '[]';
  const arrayUsersRes = await loginAs(arrayUsersEnv, '0', 'admin-pass');
  assert.equal(arrayUsersRes.status, 500);
  assert.equal(arrayUsersRes.headers.get('Access-Control-Allow-Origin'), 'https://haydermuhib.github.io');
  assert.deepEqual(await arrayUsersRes.json(), { error: 'Authentication service misconfigured.' });

  const missingSecretEnv = await buildMockEnv();
  missingSecretEnv.JWT_SIGNING_SECRET = '';
  const missingSecretRes = await loginAs(missingSecretEnv, 'admin', 'admin-pass');
  assert.equal(missingSecretRes.status, 500);
  assert.equal(missingSecretRes.headers.get('Access-Control-Allow-Origin'), 'https://haydermuhib.github.io');
  assert.deepEqual(await missingSecretRes.json(), { error: 'Authentication service misconfigured.' });
});

test('HEAD, unknown mart 404, and data rate limit 429 behave as expected', async () => {
  const env = await buildMockEnv();
  const adminLogin = await (await loginAs(env, 'admin', 'admin-pass')).json();

  const headRes = await worker.fetch(
    new Request('https://gateway.example/marts/fct_orders.parquet', {
      method: 'HEAD',
      headers: { Authorization: `Bearer ${adminLogin.token}` },
    }),
    env
  );
  assert.equal(headRes.status, 200);
  assert.equal(headRes.headers.get('Content-Length'), '21');
  assert.equal(headRes.headers.get('Accept-Ranges'), 'bytes');
  assert.equal(await headRes.text(), '');

  const missingRes = await worker.fetch(
    new Request('https://gateway.example/marts/unknown.parquet', {
      headers: { Authorization: `Bearer ${adminLogin.token}` },
    }),
    env
  );
  assert.equal(missingRes.status, 404);

  const throttledEnv = await buildMockEnv({ dataLimitOk: false });
  const throttledRes = await worker.fetch(
    new Request('https://gateway.example/marts/mart_commercial_overview.parquet', {
      headers: { Authorization: `Bearer ${adminLogin.token}` },
    }),
    throttledEnv
  );
  assert.equal(throttledRes.status, 429);
});
