<script>
  import Icons from '../components/Icons.svelte';
  import { loginWithCredentials } from '../auth.js';

  let { isDark = true, onToggleTheme = () => {}, onLoginSuccess = () => {} } = $props();

  let username = $state('');
  let password = $state('');
  let submitting = $state(false);
  let errorMsg = $state('');

  async function handleSubmit(event) {
    event.preventDefault();
    errorMsg = '';
    if (!username.trim() || !password) {
      errorMsg = 'Enter both username and password.';
      return;
    }

    submitting = true;
    try {
      const session = await loginWithCredentials(username.trim(), password);
      password = '';
      onLoginSuccess(session);
    } catch (err) {
      errorMsg = err.message || 'Authentication failed.';
    } finally {
      submitting = false;
    }
  }
</script>

<div class="login-shell">
  <div class="login-topbar">
    <button
      type="button"
      class="header-icon-btn"
      onclick={onToggleTheme}
      aria-label="Toggle dark and light theme"
    >
      <Icons name={isDark ? 'sun' : 'moon'} size={15} />
    </button>
  </div>

  <div class="glass-panel login-card">
    <div class="login-brand">
      <div class="brand-icon">
        <Icons name="lock" size={18} />
      </div>
      <div>
        <h1 class="login-title">E-Commerce Analytics</h1>
        <p class="login-subtitle">Sign in to access role-scoped Shopify marts</p>
      </div>
    </div>

    <form class="login-form" onsubmit={handleSubmit}>
      <label class="field" for="login-username">
        <span class="field-label">Username</span>
        <input
          id="login-username"
          name="username"
          type="text"
          class="field-input"
          autocomplete="username"
          placeholder="viewer, analyst, or admin"
          bind:value={username}
          disabled={submitting}
          required
        />
      </label>

      <label class="field" for="login-password">
        <span class="field-label">Password</span>
        <input
          id="login-password"
          name="password"
          type="password"
          class="field-input"
          autocomplete="current-password"
          placeholder="Enter passcode"
          bind:value={password}
          disabled={submitting}
          required
        />
      </label>

      {#if errorMsg}
        <div class="login-error" role="alert">{errorMsg}</div>
      {/if}

      <button type="submit" class="btn btn--primary login-submit" disabled={submitting}>
        {submitting ? 'Verifying session...' : 'Sign In'}
      </button>
    </form>

    <div class="login-footnote">
      Protected by edge RBAC over private Cloudflare R2 storage. Demo credentials are listed in the repository README.
    </div>
  </div>
</div>

<style>
  .login-shell {
    min-height: 90vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    position: relative;
    padding: 24px;
  }

  .login-topbar {
    position: absolute;
    top: 24px;
    right: 28px;
  }

  .header-icon-btn {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 32px;
    border-radius: var(--r-xs);
    border: 1px solid var(--line);
    background: var(--surface);
    color: var(--text);
    cursor: pointer;
  }

  .login-card {
    width: 100%;
    max-width: 400px;
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .login-brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .brand-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 36px;
    height: 36px;
    border-radius: var(--r-xs);
    background: var(--text);
    color: var(--bg);
    flex-shrink: 0;
  }

  .login-title {
    font-size: 18px;
    font-weight: 700;
    color: var(--text);
    line-height: 1.2;
  }

  .login-subtitle {
    font-size: 13px;
    color: var(--faint);
  }

  .login-form {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .field-label {
    font-size: 13px;
    font-weight: 500;
    color: var(--muted);
  }

  .field-input {
    padding: 9px 12px;
    border-radius: var(--r-xs);
    border: 1px solid var(--line);
    background: var(--bg);
    color: var(--text);
    font-family: var(--font);
    font-size: 14px;
    outline: none;
    transition: border-color 0.15s var(--ease);
  }

  .field-input:focus {
    border-color: var(--primary);
  }

  .login-error {
    padding: 9px 12px;
    border-radius: var(--r-xs);
    background: var(--down-soft);
    color: var(--down-ink);
    font-size: 13px;
    font-weight: 500;
  }

  .login-submit {
    justify-content: center;
    padding: 10px 14px;
    font-weight: 600;
    margin-top: 4px;
  }

  .login-footnote {
    font-size: 12px;
    line-height: 1.45;
    color: var(--faint);
    border-top: 1px solid var(--line);
    padding-top: 14px;
  }
</style>
