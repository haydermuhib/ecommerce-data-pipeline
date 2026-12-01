const SESSION_STORAGE_KEY = 'ecommerce_analytics_session';

/**
 * Resolve the Worker API base URL from build config without a trailing slash.
 */
export function getApiBaseUrl() {
  const configured = import.meta.env?.VITE_API_BASE_URL || 'http://127.0.0.1:8787';
  return configured.endsWith('/') ? configured.slice(0, -1) : configured;
}

/**
 * Remove any persisted session from sessionStorage.
 */
export function clearSession() {
  sessionStorage.removeItem(SESSION_STORAGE_KEY);
}

/**
 * Return the active session from sessionStorage, clearing invalid or expired entries.
 */
export function getStoredSession() {
  try {
    const raw = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw);
    if (!session?.token || !session?.role || !session?.expiresAt) {
      clearSession();
      return null;
    }
    if (Date.now() >= session.expiresAt) {
      clearSession();
      return null;
    }
    return session;
  } catch {
    clearSession();
    return null;
  }
}

/**
 * Authenticate with the Worker gateway and persist the issued JWT session.
 */
export async function loginWithCredentials(username, password) {
  const res = await fetch(`${getApiBaseUrl()}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });

  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(payload.error || `Login failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  if (!payload?.token || !payload?.role || !payload?.expiresAt) {
    throw new Error('Authentication server returned an invalid session payload.');
  }

  sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(payload));
  return payload;
}

/**
 * Revalidate the stored JWT against /auth/me, clearing it if rejected.
 */
export async function verifyStoredSession() {
  const session = getStoredSession();
  if (!session) return null;

  try {
    const res = await fetch(`${getApiBaseUrl()}/auth/me`, {
      headers: { Authorization: `Bearer ${session.token}` },
    });
    if (!res.ok) {
      clearSession();
      return null;
    }
    const verified = await res.json();
    const updated = { ...session, ...verified };
    sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(updated));
    return updated;
  } catch {
    return session;
  }
}
