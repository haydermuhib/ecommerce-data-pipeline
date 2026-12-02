<script>
  import Icons from './Icons.svelte';

  let {
    activeTab = 'dashboard',
    onTabChange = () => {},
    isDark = true,
    onToggleTheme = () => {},
    onRefresh = () => {},
    refreshing = false,
    username = '',
    role = 'viewer',
    onLogout = () => {},
  } = $props();

  const allTabs = [
    { id: 'dashboard', label: 'Dashboard', roles: ['viewer', 'analyst', 'admin'] },
    { id: 'merchandising', label: 'Merchandising', roles: ['viewer', 'analyst', 'admin'] },
    { id: 'fulfillment', label: 'Fulfillment', roles: ['viewer', 'analyst', 'admin'] },
    { id: 'orders', label: 'Orders', roles: ['analyst', 'admin'] },
    { id: 'customers', label: 'Customers', roles: ['analyst', 'admin'] },
    { id: 'retention', label: 'Cohort Matrix', roles: ['viewer', 'analyst', 'admin'] },
  ];

  let visibleTabs = $derived(allTabs.filter((tab) => tab.roles.includes(role)));
</script>

<header class="app-header">
  <div class="brand">
    <div class="brand-icon">
      <Icons name="logo" size={18} />
    </div>
    <div class="brand-text">
      <h1 class="brand-title">E-Commerce Analytics</h1>
      <div class="brand-subtitle">Shopify Store Intelligence</div>
    </div>
  </div>

  <nav class="tabs-nav">
    {#each visibleTabs as tab}
      <button
        type="button"
        class="tab-btn"
        class:is-active={activeTab === tab.id}
        onclick={() => onTabChange(tab.id)}
      >
        <span class="tab-label">{tab.label}</span>
      </button>
    {/each}
  </nav>

  <div class="header-right">
    <div class="live-indicator" title="Authenticated session against Cloudflare Worker">
      <span class="live-dot"></span>
      <span class="live-label">{username} ({role})</span>
    </div>

    <button
      type="button"
      class="header-btn"
      onclick={onRefresh}
      disabled={refreshing}
      title="Refresh analytics from private Cloudflare R2 marts"
    >
      <span class:is-spinning={refreshing}>
        <Icons name="refresh" size={15} />
      </span>
      <span>{refreshing ? 'Syncing...' : 'Sync Marts'}</span>
    </button>

    <button
      type="button"
      class="header-icon-btn"
      onclick={onToggleTheme}
      aria-label="Toggle dark and light theme"
    >
      <Icons name={isDark ? 'sun' : 'moon'} size={15} />
    </button>

    <button
      type="button"
      class="header-icon-btn"
      onclick={onLogout}
      aria-label="Sign out"
      title="Sign out"
    >
      <Icons name="logout" size={15} />
    </button>
  </div>
</header>

<style>
  .app-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 24px;
    flex-wrap: wrap;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--line);
  }

  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .brand-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 32px;
    border-radius: var(--r-xs);
    background: var(--text);
    color: var(--bg);
  }

  .brand-title {
    font-size: 18px;
    font-weight: 700;
    letter-spacing: -0.01em;
    color: var(--text);
    margin: 0;
    line-height: 1.2;
  }

  .brand-subtitle {
    font-size: 12px;
    color: var(--faint);
  }

  .header-right {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .live-indicator {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 5px 10px;
    border-radius: var(--r-xs);
    background: var(--surface);
    border: 1px solid var(--line);
    font-size: 13px;
    font-weight: 500;
    color: var(--muted);
  }

  .live-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--up);
  }

  .header-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 12px;
    border-radius: var(--r-xs);
    border: 1px solid var(--line);
    background: var(--surface);
    color: var(--text);
    font-family: var(--font);
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
    transition: background-color 0.15s var(--ease), color 0.15s var(--ease);
  }

  .header-btn:hover {
    background: var(--surface-hover);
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
    transition: background-color 0.15s var(--ease);
  }

  .header-icon-btn:hover {
    background: var(--surface-hover);
  }

  .is-spinning {
    display: inline-flex;
    animation: spin 1s linear infinite;
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }
</style>
