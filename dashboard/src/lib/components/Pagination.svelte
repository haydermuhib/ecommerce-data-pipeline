<script>
  let {
    currentPage = 1,
    totalPages = 1,
    totalItems = 0,
    pageSize = 20,
    itemLabel = 'items',
    onPageChange,
  } = $props();

  const startIdx = $derived(totalItems === 0 ? 0 : (currentPage - 1) * pageSize + 1);
  const endIdx = $derived(Math.min(currentPage * pageSize, totalItems));
</script>

{#if totalPages > 1}
  <div class="pagination-footer">
    <span class="pagination-meta">
      Showing {startIdx} to {endIdx} of {totalItems} {itemLabel}
    </span>
    <div class="pagination-controls">
      <button
        type="button"
        class="page-btn"
        disabled={currentPage <= 1}
        onclick={() => onPageChange(currentPage - 1)}
      >
        Prev
      </button>
      <span class="page-indicator">Page {currentPage} of {totalPages}</span>
      <button
        type="button"
        class="page-btn"
        disabled={currentPage >= totalPages}
        onclick={() => onPageChange(currentPage + 1)}
      >
        Next
      </button>
    </div>
  </div>
{/if}

<style>
  .pagination-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 18px;
    border-top: 1px solid var(--line);
    font-size: 12.5px;
    color: var(--faint);
    gap: 12px;
    flex-wrap: wrap;
  }

  .pagination-controls {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .page-btn {
    padding: 5px 12px;
    border-radius: var(--r-xs);
    border: 1px solid var(--line);
    background: var(--bg);
    color: var(--text);
    font-family: var(--font);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color 0.15s var(--ease);
  }

  .page-btn:hover:not(:disabled) {
    border-color: var(--primary);
  }

  .page-btn:disabled {
    opacity: 0.4;
    cursor: not-allowed;
  }

  .page-indicator {
    font-variant-numeric: tabular-nums;
    color: var(--muted);
  }
</style>
