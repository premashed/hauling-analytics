<script setup lang="ts">
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import VChart from 'vue-echarts'
import { computed, ref } from 'vue'
import { exportChartToPNG } from '../utils/export'

use([CanvasRenderer, LineChart, GridComponent, TooltipComponent, LegendComponent])

const props = defineProps<{
  data: { period: string; value: number }[]
  title?: string
  yAxisName?: string
  exportFilename?: string
  clickable?: boolean
}>()

const emit = defineEmits<{
  pointClick: [period: string, value: number]
}>()

const chartRef = ref<InstanceType<typeof VChart> | null>(null)

// Handle click on chart container - find closest data point by pixel distance
function handleContainerClick(event: MouseEvent) {
  if (!props.clickable) return

  const chart = chartRef.value?.chart
  const container = chartRef.value?.$el as HTMLElement | undefined
  if (!chart || !container) return

  // Get click position relative to chart container
  const rect = container.getBoundingClientRect()
  const clickX = event.clientX - rect.left

  // Find closest point by pixel distance (same logic as tooltip)
  let closestIndex = -1
  let minDistance = Infinity

  for (let i = 0; i < props.data.length; i++) {
    const pointPixel = chart.convertToPixel({ seriesIndex: 0 }, [i, 0])
    if (pointPixel) {
      const distance = Math.abs(pointPixel[0] - clickX)
      if (distance < minDistance) {
        minDistance = distance
        closestIndex = i
      }
    }
  }

  if (closestIndex >= 0) {
    const item = props.data[closestIndex]
    emit('pointClick', item.period, item.value)
  }
}

const option = computed(() => ({
  tooltip: {
    trigger: 'axis',
  },
  grid: {
    left: '3%',
    right: '4%',
    bottom: '3%',
    containLabel: true,
  },
  xAxis: {
    type: 'category',
    data: props.data.map((d) => d.period),
    axisLabel: {
      rotate: 45,
      fontSize: 10,
    },
    triggerEvent: props.clickable,
  },
  yAxis: {
    type: 'value',
    name: props.yAxisName,
  },
  series: [
    {
      type: 'line',
      data: props.data.map((d) => d.value),
      smooth: true,
      areaStyle: {
        opacity: 0.3,
      },
      itemStyle: {
        color: '#1890ff',
      },
      cursor: props.clickable ? 'pointer' : 'default',
    },
  ],
}))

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
      <div class="chart-title-block">
        <div v-if="title" class="card-title">{{ title }}</div>
        <div v-if="clickable" class="chart-subtitle">Кликните на точку для детализации</div>
      </div>
      <button class="export-btn" @click="handleExport" title="Скачать PNG">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
          <polyline points="7 10 12 15 17 10"/>
          <line x1="12" y1="15" x2="12" y2="3"/>
        </svg>
      </button>
    </div>
    <div
      class="chart-container"
      :class="{ 'chart-clickable': clickable }"
      @click="handleContainerClick"
    >
      <v-chart ref="chartRef" class="chart" :option="option" autoresize />
    </div>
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

.chart-container {
  position: relative;
}

.chart {
  height: 300px;
}

.chart-clickable {
  cursor: pointer;
}

.chart-clickable .chart {
  pointer-events: auto;
}

.chart-title-block {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.chart-subtitle {
  font-size: 12px;
  color: var(--text-secondary);
}
</style>
