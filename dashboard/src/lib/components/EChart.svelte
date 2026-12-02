<script>
  import { onMount } from 'svelte';
  import * as echarts from 'echarts/core';
  import { LineChart, BarChart, PieChart, HeatmapChart } from 'echarts/charts';
  import {
    GridComponent,
    TooltipComponent,
    DataZoomComponent,
    VisualMapComponent,
  } from 'echarts/components';
  import { SVGRenderer } from 'echarts/renderers';

  echarts.use([
    LineChart,
    BarChart,
    PieChart,
    HeatmapChart,
    GridComponent,
    TooltipComponent,
    DataZoomComponent,
    VisualMapComponent,
    SVGRenderer,
  ]);

  let { option = {}, height = '240px', isDark = true, onChartClick = null } = $props();

  let container = $state(null);
  let chart = null;

  onMount(() => {
    chart = echarts.init(container, null, { renderer: 'svg' });
    chart.on('click', (params) => {
      onChartClick?.(params);
    });
    const observer = new ResizeObserver(() => {
      chart?.resize();
    });
    observer.observe(container);

    return () => {
      observer.disconnect();
      chart?.dispose();
      chart = null;
    };
  });

  $effect(() => {
    void isDark;
    if (chart && option) {
      chart.setOption(option, { notMerge: true });
    }
  });
</script>

<div bind:this={container} class="echart-host" style="height: {height};"></div>

<style>
  .echart-host {
    width: 100%;
  }
</style>
