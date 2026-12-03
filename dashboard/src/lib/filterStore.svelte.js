function createDefaultFilters() {
  return {
    dashboard: { selectedPeriod: 'all' },
    merchandising: { selectedMonth: 'all', sortBy: 'gross_revenue', searchQuery: '', currentPage: 1 },
    fulfillment: { selectedMonth: 'all', sortBy: 'gross_revenue', searchQuery: '', currentPage: 1 },
    orders: { selectedMonth: 'all', selectedRegion: 'all', statusFilter: 'all', searchQuery: '', currentPage: 1 },
    customers: { selectedCohort: 'all', sortBy: 'lifetime_spend', segmentFilter: 'all', searchQuery: '', currentPage: 1 },
    cohort: { metricMode: 'rate', windowFilter: 'all', selectedCohort: '' },
    cohortDrilldown: { selectedMonthNum: 'all', drillSearch: '', drillPage: 1 },
  };
}

export const viewFilters = $state(createDefaultFilters());

/**
 * Reset all per-tab filters back to defaults (e.g., on user logout).
 */
export function resetViewFilters() {
  Object.assign(viewFilters, createDefaultFilters());
}
