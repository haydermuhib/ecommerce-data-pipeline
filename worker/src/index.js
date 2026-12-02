import { signJwt, verifyJwt, verifyPassword } from './auth.js';

const SHARED_FILES = new Set([
  'mart_commercial_overview.parquet',
  'mart_cohort_retention.parquet',
  'mart_product_performance.parquet',
  'mart_fulfillment_sla.parquet',
  'mart_regional_sales.parquet',
  'mart_marketing_channels.parquet',
]);

const ROLE_SCOPED_FILES = new Set([
  'fct_orders.parquet',
  'dim_customers.parquet',
]);

function buildCorsHeaders(request, env) {
  const origin = request.headers.get('Origin');
  const allowed = String(env.ALLOWED_ORIGINS || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);

  const headers = new Headers();
  if (origin && allowed.includes(origin)) {
    headers.set('Access-Control-Allow-Origin', origin);
    headers.set('Vary', 'Origin');
    headers.set('Access-Control-Allow-Methods', 'GET, HEAD, POST, OPTIONS');
    headers.set('Access-Control-Allow-Headers', 'Authorization, Content-Type, Range');
    headers.set('Access-Control-Expose-Headers', 'Content-Length, Content-Range, Accept-Ranges, ETag');
    headers.set('Access-Control-Max-Age', '3600');
  }
  return headers;
}

function jsonResponse(body, status, corsHeaders) {
  const headers = new Headers(corsHeaders);
  headers.set('Content-Type', 'application/json');
  headers.set('Cache-Control', 'no-store');
  return new Response(JSON.stringify(body), { status, headers });
}

function extractBearerToken(request) {
  const auth = request.headers.get('Authorization') || '';
  if (!auth.startsWith('Bearer ')) return null;
  return auth.slice(7).trim();
}

function getClientIp(request) {
  return request.headers.get('CF-Connecting-IP') || '127.0.0.1';
}

function resolveR2Key(role, filename) {
  if (SHARED_FILES.has(filename)) {
    return { allowed: true, key: `marts/shared/${filename}` };
  }
  if (ROLE_SCOPED_FILES.has(filename)) {
    if (role === 'analyst' || role === 'admin') {
      return { allowed: true, key: `marts/${role}/${filename}` };
    }
    return { allowed: false, status: 403 };
  }
  return { allowed: false, status: 404 };
}

function buildObjectHeaders(object, corsHeaders) {
  const headers = new Headers(corsHeaders);
  object.writeHttpMetadata(headers);
  headers.set('ETag', object.httpEtag);
  headers.set('Accept-Ranges', 'bytes');
  headers.set('Cache-Control', 'private, no-store');
  return headers;
}

export default {
  async fetch(request, env) {
    const corsHeaders = buildCorsHeaders(request, env);

    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: corsHeaders });
    }

    const url = new URL(request.url);
    const path = url.pathname;

    if (path === '/auth/login' && request.method === 'POST') {
      if (env.LOGIN_LIMITER) {
        const { success } = await env.LOGIN_LIMITER.limit({ key: `login:${getClientIp(request)}` });
        if (!success) {
          return jsonResponse({ error: 'Too many login attempts. Please retry shortly.' }, 429, corsHeaders);
        }
      }

      let payload;
      try {
        payload = await request.json();
      } catch {
        return jsonResponse({ error: 'Invalid JSON request body.' }, 400, corsHeaders);
      }

      const username = String(payload?.username || '').trim();
      const password = String(payload?.password || '');
      let users;
      try {
        users = JSON.parse(env.AUTH_USERS_JSON || '{}');
        if (!users || typeof users !== 'object' || Array.isArray(users)) {
          throw new Error('AUTH_USERS_JSON must be a JSON object');
        }
      } catch {
        return jsonResponse({ error: 'Authentication service misconfigured.' }, 500, corsHeaders);
      }

      const userRecord = Object.hasOwn(users, username) ? users[username] : null;
      const valid = await verifyPassword(password, userRecord);
      if (!valid) {
        return jsonResponse({ error: 'Invalid username or password.' }, 401, corsHeaders);
      }

      try {
        const { token, expiresAt } = await signJwt(
          { sub: username, role: userRecord.role },
          env.JWT_SIGNING_SECRET
        );
        return jsonResponse({ token, username, role: userRecord.role, expiresAt }, 200, corsHeaders);
      } catch {
        return jsonResponse({ error: 'Authentication service misconfigured.' }, 500, corsHeaders);
      }
    }

    if (path === '/auth/me' && request.method === 'GET') {
      const token = extractBearerToken(request);
      const claims = await verifyJwt(token, env.JWT_SIGNING_SECRET);
      if (!claims) {
        return jsonResponse({ error: 'Unauthorized.' }, 401, corsHeaders);
      }
      return jsonResponse(
        { username: claims.sub, role: claims.role, expiresAt: claims.exp * 1000 },
        200,
        corsHeaders
      );
    }

    if (path.startsWith('/marts/') && (request.method === 'GET' || request.method === 'HEAD')) {
      if (env.DATA_LIMITER) {
        const { success } = await env.DATA_LIMITER.limit({ key: `data:${getClientIp(request)}` });
        if (!success) {
          return jsonResponse({ error: 'Rate limit exceeded.' }, 429, corsHeaders);
        }
      }

      const token = extractBearerToken(request);
      const claims = await verifyJwt(token, env.JWT_SIGNING_SECRET);
      if (!claims) {
        return jsonResponse({ error: 'Unauthorized.' }, 401, corsHeaders);
      }

      const filename = path.slice('/marts/'.length);
      const target = resolveR2Key(claims.role, filename);
      if (!target.allowed) {
        return jsonResponse(
          { error: target.status === 403 ? 'Forbidden for your role.' : 'Mart not found.' },
          target.status,
          corsHeaders
        );
      }

      if (request.method === 'HEAD') {
        try {
          const object = env.MARTS_BUCKET.head
            ? await env.MARTS_BUCKET.head(target.key)
            : await env.MARTS_BUCKET.get(target.key);
          if (!object) {
            return jsonResponse({ error: 'Mart object missing in storage.' }, 404, corsHeaders);
          }
          await object.body?.cancel?.();
          const headers = buildObjectHeaders(object, corsHeaders);
          headers.set('Content-Length', String(object.size));
          return new Response(null, { status: 200, headers });
        } catch {
          return jsonResponse({ error: 'Storage read failure.' }, 500, corsHeaders);
        }
      }

      try {
        const hasRangeHeader = request.headers.has('range');
        const getOptions = { onlyIf: request.headers };
        if (hasRangeHeader) {
          getOptions.range = request.headers;
        }
        const object = await env.MARTS_BUCKET.get(target.key, getOptions);

        if (!object) {
          return jsonResponse({ error: 'Mart object missing in storage.' }, 404, corsHeaders);
        }

        const headers = buildObjectHeaders(object, corsHeaders);

        if (!('body' in object) || object.body == null) {
          const preconditionStatus =
            request.headers.has('If-Match') || request.headers.has('If-Unmodified-Since') ? 412 : 304;
          return new Response(null, { status: preconditionStatus, headers });
        }

        let status = 200;
        if (hasRangeHeader && object.range) {
          status = 206;
          const length =
            object.range.length ??
            (object.range.suffix != null ? Math.min(object.range.suffix, object.size) : object.size);
          const start =
            object.range.offset ??
            (object.range.suffix != null ? Math.max(0, object.size - length) : 0);
          const end = start + length - 1;
          headers.set('Content-Range', `bytes ${start}-${end}/${object.size}`);
          headers.set('Content-Length', String(length));
        } else {
          headers.set('Content-Length', String(object.size));
        }

        return new Response(object.body, { status, headers });
      } catch (err) {
        const msg = String(err?.message || err || '');
        if (
          err?.httpStatus === 416 ||
          msg.includes('InvalidRange') ||
          msg.includes('10039') ||
          msg.toLowerCase().includes('not satisfiable')
        ) {
          return jsonResponse({ error: 'Requested byte range is invalid.' }, 416, corsHeaders);
        }
        return jsonResponse({ error: 'Storage read failure.' }, 500, corsHeaders);
      }
    }

    return jsonResponse({ error: 'Not found.' }, 404, corsHeaders);
  },
};
