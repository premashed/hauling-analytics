<script setup lang="ts">
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import VChart from 'vue-echarts'
import { computed, ref } from 'vue'
import { exportChartToPNG } from '../utils/export'

use([CanvasRenderer, BarChart, GridComponent, TooltipComponent])

const props = defineProps<{
  data: { label: string; value: number }[]
  title?: string
  horizontal?: boolean
  exportFilename?: string
}>()

const chartRef = ref<InstanceType<typeof VChart> | null>(null)

const option = computed(() => {
  const isHorizontal = props.horizontal

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '3%',
      containLabel: true,
    },
    xAxis: isHorizontal
      ? { type: 'value' }
      : {
          type: 'category',
          data: props.data.map((d) => d.label),
          axisLabel: { rotate: 45, fontSize: 10 },
        },
    yAxis: isHorizontal
      ? {
          type: 'category',
          data: props.data.map((d) => d.label),
          axisLabel: { fontSize: 10 },
        }
      : { type: 'value' },
    series: [
      {
        type: 'bar',
        data: props.data.map((d) => d.value),
        itemStyle: {
          color: '#1890ff',
        },
      },
    ],
  }
})

function handleExport() {
  const chart = chartRef.value?.chart
  if (chart) {
    const filename = props.exportFilename || props.title || 'chart'
    exportChartToPNG(chart, filename)
  }
}

defineExpose({ chartRef, handleExport })
</script>

<template>
  <div class="card chart-card">
    <div class="chart-header">
      <div v-if="title" class="card-title">{{ title }}</div>
      <button class="export-btn" @click="handleExport" title="Скачать PNG">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
          <polyline points="7 10 12 15 17 10"/>
          <line x1="12" y1="15" x2="12" y2="3"/>
        </svg>
      </button>
    </div>
    <v-chart ref="chartRef" class="chart" :option="option" autoresize />
  </div>
</template>

<style scoped>
.chart-card {
  position: relative;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.chart-header .card-title {
  margin-bottom: 0;
}

.export-btn {
  background: none;
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 6px;
  cursor: pointer;
  color: var(--text-secondary);
  transition: all 0.2s;
  display: flex;
  align-items: center;
  justify-content: center;
}

.export-btn:hover {
  background: var(--bg);
  color: var(--primary);
  border-color: var(--primary);
}

.chart {
  height: 300px;
}
</style>
