<script setup lang="ts">
import { ref, onMounted, watch, computed } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart, LineChart as ELineChart, PieChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent, MarkLineComponent } from 'echarts/components'
import VChart from 'vue-echarts'
import {
  getPeriod,
  getLoadFactorAnalysis,
  getCycleTimeAnalysis,
  getCycleTimeDistribution,
  getProductivityAnalysis,
  getVehicleUtilization,
  type LoadFactorItem,
  type CycleTimeItem,
  type CycleTimeDistributionBin,
  type ProductivityItem,
  type VehicleUtilization,
} from '../services/api'
import ExportButtons from '../components/ExportButtons.vue'
import { exportChartToPNG, type ExportColumn } from '../utils/export'

use([CanvasRenderer, BarChart, ELineChart, PieChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent])

const loading = ref(true)
const noData = ref(false)
const startDate = ref('')
const endDate = ref('')
const activeTab = ref<'gamma' | 'cycle' | 'productivity' | 'utilization'>('gamma')

// Sorting state for each tab
const gammaSortKey = ref<string | null>(null)
const gammaSortOrder = ref<'asc' | 'desc' | null>(null)
const cycleSortKey = ref<string | null>(null)
const cycleSortOrder = ref<'asc' | 'desc' | null>(null)
const prodSortKey = ref<string | null>(null)
const prodSortOrder = ref<'asc' | 'desc' | null>(null)
const utilSortKey = ref<string | null>(null)
const utilSortOrder = ref<'asc' | 'desc' | null>(null)

function createSortHandler(sortKeyRef: typeof gammaSortKey, sortOrderRef: typeof gammaSortOrder) {
  return {
    toggle(key: string) {
      if (sortKeyRef.value !== key) {
        sortKeyRef.value = key
        sortOrderRef.value = 'asc'
      } else if (sortOrderRef.value === 'asc') {
        sortOrderRef.value = 'desc'
      } else {
        sortKeyRef.value = null
        sortOrderRef.value = null
      }
    },
    getClass(key: string) {
      if (sortKeyRef.value !== key) return ''
      return sortOrderRef.value === 'asc' ? 'sort-asc' : 'sort-desc'
    },
  }
}

const gammaSort = createSortHandler(gammaSortKey, gammaSortOrder)
const cycleSort = createSortHandler(cycleSortKey, cycleSortOrder)
const prodSort = createSortHandler(prodSortKey, prodSortOrder)
const utilSort = createSortHandler(utilSortKey, utilSortOrder)

function sortData<T>(data: T[], sortKey: string | null, sortOrder: 'asc' | 'desc' | null): T[] {
  if (!sortKey || !sortOrder) return data
  return [...data].sort((a, b) => {
    const aVal = (a as Record<string, unknown>)[sortKey]
    const bVal = (b as Record<string, unknown>)[sortKey]
    if (aVal == null) return 1
    if (bVal == null) return -1
    if (typeof aVal === 'string' && typeof bVal === 'string') {
      return sortOrder === 'asc' ? aVal.localeCompare(bVal, 'ru') : bVal.localeCompare(aVal, 'ru')
    }
    const diff = (aVal as number) - (bVal as number)
    return sortOrder === 'asc' ? diff : -diff
  })
}

// Load factor data
const gammaGroupBy = ref<'vehicle' | 'driver' | 'date'>('vehicle')
const gammaData = ref<{
  overall: {
    total_trips_analyzed: number
    avg_gamma: number | null
    status: string
    distribution?: {
      critical_underload: number
      underload: number
      optimal: number
      high_load: number
      above_p95: number
    }
  }
  items: LoadFactorItem[]
} | null>(null)

// Cycle time data
const cycleGroupBy = ref<'driver' | 'vehicle' | 'hour'>('driver')
const cycleData = ref<{
  overall: {
    total_intervals: number
    avg_cycle_min: number | null
    median_cycle_min: number | null
    p5_cycle_min: number | null
    p95_cycle_min: number | null
    potential_trips_per_shift: number | null
  }
  items: CycleTimeItem[]
} | null>(null)

// Cycle time distribution (histogram)
const cycleDistribution = ref<{
  statistics: {
    mean: number
    median: number
    std: number
    min: number
    max: number
    mode_bin: string | null
  }
  bins: CycleTimeDistributionBin[]
} | null>(null)

// Productivity data
const prodGroupBy = ref<'driver' | 'vehicle' | 'date'>('driver')
const prodShift = ref<'day' | 'night' | ''>('')
const prodData = ref<{
  overall: { total_trips: number; total_tonnage: number; work_days: number; avg_trips_per_day: number; avg_tonnage_per_day: number }
  items: ProductivityItem[]
} | null>(null)

// Utilization data
const utilizationData = ref<{ avg_utilization_pct: number; vehicles: VehicleUtilization[] } | null>(null)

// Chart refs for PNG export
const gammaPieRef = ref<InstanceType<typeof VChart> | null>(null)
const gammaBarRef = ref<InstanceType<typeof VChart> | null>(null)
const cycleBarRef = ref<InstanceType<typeof VChart> | null>(null)
const cycleHistRef = ref<InstanceType<typeof VChart> | null>(null)
const prodBarRef = ref<InstanceType<typeof VChart> | null>(null)
const utilizationBarRef = ref<InstanceType<typeof VChart> | null>(null)

type ChartInstance = InstanceType<typeof VChart> | null

function exportChart(chartInstance: ChartInstance, filename: string) {
  if (chartInstance?.chart) {
    exportChartToPNG(chartInstance.chart, filename)
  }
}

const formatNumber = (n: number) => n.toLocaleString('ru-RU')
const formatGamma = (g: number | null) => g ? (g * 100).toFixed(1) + '%' : '-'
const translateVehicleClass = (cls: string | null | undefined): string => {
  const map: Record<string, string> = { light: 'Лёгкий', medium: 'Средний', heavy: 'Тяжёлый' }
  return cls ? (map[cls.toLowerCase()] || cls) : '-'
}

async function loadGammaData() {
  loading.value = true
  try {
    const res = await getLoadFactorAnalysis(startDate.value, endDate.value, gammaGroupBy.value)
    gammaData.value = {
      overall: res.data.overall,
      items: res.data.items as LoadFactorItem[],
    }
  } catch (e) {
    console.error('Error loading gamma data:', e)
  } finally {
    loading.value = false
  }
}

async function loadCycleData() {
  loading.value = true
  try {
    // Загружаем данные и распределение параллельно
    const [cycleRes, distRes] = await Promise.all([
      getCycleTimeAnalysis(startDate.value, endDate.value, cycleGroupBy.value, 5),
      getCycleTimeDistribution(startDate.value, endDate.value, 10),
    ])

    const overall = cycleRes.data.overall as {
      total_intervals: number
      avg_cycle_min: number | null
      median_cycle_min: number | null
      p5_cycle_min?: number | null
      p95_cycle_min?: number | null
      potential_trips_per_shift: number | null
    }
    cycleData.value = {
      overall: {
        total_intervals: overall.total_intervals,
        avg_cycle_min: overall.avg_cycle_min,
        median_cycle_min: overall.median_cycle_min,
        p5_cycle_min: overall.p5_cycle_min ?? null,
        p95_cycle_min: overall.p95_cycle_min ?? null,
        potential_trips_per_shift: overall.potential_trips_per_shift,
      },
      items: cycleRes.data.items,
    }

    cycleDistribution.value = {
      statistics: distRes.data.statistics,
      bins: distRes.data.bins,
    }
  } catch (e) {
    console.error('Error loading cycle data:', e)
  } finally {
    loading.value = false
  }
}

async function loadProdData() {
  loading.value = true
  try {
    const shift = prodShift.value || undefined
    const res = await getProductivityAnalysis(startDate.value, endDate.value, prodGroupBy.value, shift as 'day' | 'night' | undefined)
    prodData.value = {
      overall: res.data.overall,
      items: res.data.items,
    }
  } catch (e) {
    console.error('Error loading productivity data:', e)
  } finally {
    loading.value = false
  }
}

async function loadUtilization() {
  loading.value = true
  try {
    const res = await getVehicleUtilization(startDate.value, endDate.value)
    utilizationData.value = {
      avg_utilization_pct: res.data.avg_utilization_pct,
      vehicles: res.data.vehicles,
    }
  } catch (e) {
    console.error('Error loading utilization:', e)
  } finally {
    loading.value = false
  }
}

async function loadTabData() {
  if (activeTab.value === 'gamma') await loadGammaData()
  else if (activeTab.value === 'cycle') await loadCycleData()
  else if (activeTab.value === 'productivity') await loadProdData()
  else if (activeTab.value === 'utilization') await loadUtilization()
}

onMounted(async () => {
  const periodRes = await getPeriod()
  if (!periodRes.data.min_date || !periodRes.data.max_date) {
    noData.value = true
    loading.value = false
    return
  }
  startDate.value = periodRes.data.min_date
  endDate.value = periodRes.data.max_date
  await loadTabData()
})

watch([startDate, endDate], () => {
  if (startDate.value && endDate.value) loadTabData()
})

watch(activeTab, () => loadTabData())
watch(gammaGroupBy, () => { if (activeTab.value === 'gamma') loadGammaData() })
watch(cycleGroupBy, () => { if (activeTab.value === 'cycle') loadCycleData() })
watch(prodGroupBy, () => { if (activeTab.value === 'productivity') loadProdData() })
watch(prodShift, () => { if (activeTab.value === 'productivity') loadProdData() })

// Charts
const gammaPieOption = computed(() => {
  if (!gammaData.value) return {}

  // Используем distribution из overall (подсчёт по отдельным рейсам на бэкенде)
  const dist = gammaData.value.overall.distribution
  if (!dist) return {}

  const data = [
    { value: dist.critical_underload, name: '< 70% (критический)', itemStyle: { color: '#ff4d4f' } },
    { value: dist.underload, name: '70-85% (недогруз)', itemStyle: { color: '#faad14' } },
    { value: dist.optimal, name: '85-95% (норма)', itemStyle: { color: '#52c41a' } },
    { value: dist.high_load, name: '95-100%', itemStyle: { color: '#1890ff' } },
    { value: dist.above_p95, name: '> 100% (выше P95)', itemStyle: { color: '#722ed1' } },
  ].filter(d => d.value > 0)

  return {
    tooltip: {
      trigger: 'item',
      formatter: (params: { name: string; value: number; percent: number }) =>
        `${params.name}<br/><b>${params.value.toLocaleString('ru-RU')}</b> рейсов (${params.percent}%)`,
    },
    legend: { orient: 'vertical', right: 10, top: 'center' },
    series: [{
      type: 'pie',
      radius: ['40%', '70%'],
      avoidLabelOverlap: false,
      itemStyle: { borderRadius: 4, borderColor: '#fff', borderWidth: 2 },
      label: { show: false },
      emphasis: {
        label: { show: true, fontSize: 14, fontWeight: 'bold' },
      },
      labelLine: { show: false },
      data,
    }],
  }
})

const gammaBarOption = computed(() => {
  if (!gammaData.value || gammaGroupBy.value === 'date') return {}
  const items = gammaData.value.items.slice(0, 15) as LoadFactorItem[]
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'value', max: 1.1, axisLabel: { formatter: (v: number) => (v * 100) + '%' } },
    yAxis: { type: 'category', data: items.map(i => i.name).reverse(), axisLabel: { fontSize: 11 } },
    series: [{
      type: 'bar',
      data: items.map(i => i.avg_gamma).reverse(),
      itemStyle: {
        color: (params: { value: number }) => {
          const v = params.value
          if (v < 0.7) return '#ff4d4f'
          if (v < 0.85) return '#faad14'
          if (v <= 0.95) return '#52c41a'
          if (v <= 1.0) return '#faad14'
          return '#ff4d4f'
        },
      },
      markLine: {
        silent: true,
        lineStyle: { type: 'dashed' },
        data: [
          { xAxis: 0.85, label: { formatter: '85%', position: 'end' } },
          { xAxis: 0.95, label: { formatter: '95%', position: 'end' } },
        ],
      },
    }],
  }
})

const cycleBarOption = computed(() => {
  if (!cycleData.value) return {}
  const items = cycleData.value.items.slice(0, 15)
  const labelKey = cycleGroupBy.value === 'hour' ? 'label' : 'name'
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'value', name: 'мин', nameLocation: 'end' },
    yAxis: {
      type: 'category',
      data: items.map(i => (i as Record<string, unknown>)[labelKey] as string).reverse(),
      axisLabel: { fontSize: 11 },
    },
    series: [{
      type: 'bar',
      data: items.map(i => i.median_cycle_min).reverse(),
      itemStyle: { color: '#1890ff' },
    }],
  }
})

// Гистограмма распределения времени цикла
const cycleHistOption = computed(() => {
  if (!cycleDistribution.value?.bins.length) return {}
  const bins = cycleDistribution.value.bins
  const stats = cycleDistribution.value.statistics

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params: { name: string; value: number }[]) => {
        const p = params[0]
        return `${p.name} мин<br/><b>${p.value.toLocaleString('ru-RU')}</b> интервалов`
      },
    },
    grid: { left: '3%', right: '4%', bottom: '10%', containLabel: true },
    xAxis: {
      type: 'category',
      data: bins.map(b => b.label),
      name: 'Время цикла (мин)',
      nameLocation: 'middle',
      nameGap: 30,
      axisLabel: { rotate: 45, fontSize: 11 },
    },
    yAxis: {
      type: 'value',
      name: 'Кол-во интервалов',
    },
    series: [{
      type: 'bar',
      data: bins.map(b => b.count),
      itemStyle: {
        color: '#1890ff',
      },
      markLine: {
        silent: true,
        symbol: 'none',
        lineStyle: { type: 'dashed', width: 2 },
        data: [
          {
            xAxis: bins.findIndex(b => b.bin_start <= stats.mean && stats.mean < b.bin_end),
            label: { formatter: `Ср: ${stats.mean} мин`, position: 'end' },
            lineStyle: { color: '#ff4d4f' },
          },
          {
            xAxis: bins.findIndex(b => b.bin_start <= stats.median && stats.median < b.bin_end),
            label: { formatter: `Мед: ${stats.median} мин`, position: 'end' },
            lineStyle: { color: '#52c41a' },
          },
        ].filter(d => d.xAxis >= 0),
      },
    }],
  }
})

const prodBarOption = computed(() => {
  if (!prodData.value || prodGroupBy.value === 'date') return {}
  // Сортируем по tonnage_per_day по убыванию и берём топ-15
  const items = [...(prodData.value.items as ProductivityItem[])]
    .sort((a, b) => (b.tonnage_per_day ?? 0) - (a.tonnage_per_day ?? 0))
    .slice(0, 15)
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'value', name: 'т/день' },
    yAxis: { type: 'category', data: items.map(i => i.name ?? '').reverse(), axisLabel: { fontSize: 11 } },
    series: [{
      type: 'bar',
      data: items.map(i => i.tonnage_per_day ?? 0).reverse(),
      itemStyle: { color: '#722ed1' },
    }],
  }
})

const utilizationBarOption = computed(() => {
  if (!utilizationData.value?.vehicles.length) return {}
  const vehicles = utilizationData.value.vehicles.slice(0, 15)
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%' } },
    yAxis: {
      type: 'category',
      data: vehicles.map(v => v.reg_number).reverse(),
      axisLabel: { fontSize: 11 },
    },
    series: [{
      type: 'bar',
      data: vehicles.map(v => v.utilization_pct).reverse(),
      itemStyle: {
        color: (params: { value: number }) => {
          if (params.value >= 80) return '#22c55e'
          if (params.value >= 50) return '#eab308'
          return '#ef4444'
        },
      },
      label: { show: true, position: 'right', formatter: '{c}%' },
    }],
  }
})

function getStatusLabel(status: string): string {
  const map: Record<string, string> = {
    critical_underload: 'Критический недогруз',
    underload: 'Недогруз',
    optimal: 'Оптимально',
    overload: 'Перегруз',
    critical_overload: 'Критический перегруз',
  }
  return map[status] || status
}

function getStatusClass(status: string): string {
  if (status.includes('critical')) return 'status-critical'
  if (status === 'underload' || status === 'overload') return 'status-warning'
  return 'status-ok'
}

// Sorted data computed properties
const sortedGammaItems = computed(() => {
  if (!gammaData.value) return []
  return sortData(gammaData.value.items as LoadFactorItem[], gammaSortKey.value, gammaSortOrder.value)
})

const sortedCycleItems = computed(() => {
  if (!cycleData.value) return []
  return sortData(cycleData.value.items, cycleSortKey.value, cycleSortOrder.value)
})

const sortedProdItems = computed(() => {
  if (!prodData.value) return []
  return sortData(prodData.value.items, prodSortKey.value, prodSortOrder.value)
})

const sortedUtilization = computed(() => {
  if (!utilizationData.value) return []
  return sortData(utilizationData.value.vehicles, utilSortKey.value, utilSortOrder.value)
})

// Export columns for each tab
const gammaExportColumns = computed<ExportColumn[]>(() => {
  const cols: ExportColumn[] = [
    { key: 'name', label: gammaGroupBy.value === 'vehicle' ? 'ТС' : 'Водитель' },
  ]
  if (gammaGroupBy.value === 'vehicle') {
    cols.push({ key: 'vehicle_class', label: 'Класс', format: (v) => translateVehicleClass(v as string) })
  }
  cols.push(
    { key: 'trips_count', label: 'Рейсов' },
    { key: 'avg_gamma', label: 'Средний γ', format: (v) => ((v as number) * 100).toFixed(1) + '%' },
    { key: 'in_norm_pct', label: 'В норме (%)', format: (v) => v + '%' },
  )
  if (gammaGroupBy.value === 'vehicle') {
    cols.push(
      { key: 'underload_pct', label: 'Недогруз (%)', format: (v) => v + '%' },
      { key: 'overload_pct', label: 'Перегруз (%)', format: (v) => v + '%' },
    )
  }
  cols.push({ key: 'status', label: 'Статус', format: (v) => getStatusLabel(v as string) })
  return cols
})

const cycleExportColumns = computed<ExportColumn[]>(() => [
  { key: cycleGroupBy.value === 'hour' ? 'label' : 'name', label: cycleGroupBy.value === 'driver' ? 'Водитель' : cycleGroupBy.value === 'vehicle' ? 'ТС' : 'Час' },
  { key: 'intervals_count', label: 'Интервалов' },
  { key: 'median_cycle_min', label: 'Медиана (мин)' },
  { key: 'avg_cycle_min', label: 'Среднее (мин)' },
  { key: 'min_cycle_min', label: 'Мин' },
  { key: 'max_cycle_min', label: 'Макс' },
  { key: 'potential_trips_per_shift', label: 'Рейсов/смену' },
])

const prodExportColumns = computed<ExportColumn[]>(() => {
  const cols: ExportColumn[] = [
    { key: prodGroupBy.value === 'date' ? 'date' : 'name', label: prodGroupBy.value === 'driver' ? 'Водитель' : prodGroupBy.value === 'vehicle' ? 'ТС' : 'Дата' },
  ]
  if (prodGroupBy.value === 'vehicle') {
    cols.push({ key: 'vehicle_class', label: 'Класс', format: (v) => translateVehicleClass(v as string) })
  }
  if (prodGroupBy.value !== 'date') {
    cols.push({ key: 'work_days', label: 'Раб. дней' })
  }
  cols.push(
    { key: 'total_trips', label: 'Рейсов' },
    { key: 'total_tonnage', label: 'Тоннаж (т)', format: (v) => Math.round(v as number) },
    { key: 'avg_load', label: 'Ср. загрузка (т)', format: (v) => (v as number)?.toFixed(1) },
  )
  if (prodGroupBy.value !== 'date') {
    cols.push(
      { key: 'trips_per_day', label: 'Рейсов/день' },
      { key: 'tonnage_per_day', label: 'Тоннаж/день', format: (v) => Math.round(v as number) },
    )
  }
  if (prodGroupBy.value === 'date') {
    cols.push(
      { key: 'active_vehicles', label: 'Активных ТС' },
      { key: 'tonnage_per_vehicle', label: 'Тоннаж/ТС', format: (v) => Math.round(v as number) },
    )
  }
  return cols
})

const utilizationExportColumns: ExportColumn[] = [
  { key: 'reg_number', label: 'Госномер' },
  { key: 'vehicle_class', label: 'Класс', format: (v) => translateVehicleClass(v as string) },
  { key: 'work_days', label: 'Раб. дней' },
  { key: 'total_days', label: 'Всего дней' },
  { key: 'utilization_pct', label: 'Использование (%)', format: (v) => (v as number).toFixed(1) + '%' },
  { key: 'trips_count', label: 'Рейсов' },
  { key: 'tonnage', label: 'Тоннаж (т)', format: (v) => Math.round(v as number) },
  { key: 'trips_per_work_day', label: 'Рейсов/раб.день', format: (v) => (v as number).toFixed(1) },
]
</script>

<template>
  <div>
    <div class="page-header">
      <h2>Показатели</h2>
      <div class="filters" v-if="!noData">
        <input type="date" v-model="startDate" />
        <input type="date" v-model="endDate" />
      </div>
    </div>

    <div v-if="noData" class="no-data">
      <p>В базе данных нет рейсов.</p>
      <p>Выполните импорт данных для начала работы.</p>
    </div>

    <!-- Tabs -->
    <template v-if="!noData">
    <div class="tabs">
      <button
        :class="{ active: activeTab === 'gamma' }"
        @click="activeTab = 'gamma'"
      >
        Загрузка (γ)
      </button>
      <button
        :class="{ active: activeTab === 'cycle' }"
        @click="activeTab = 'cycle'"
      >
        Время цикла (Tц)
      </button>
      <button
        :class="{ active: activeTab === 'productivity' }"
        @click="activeTab = 'productivity'"
      >
        Производительность
      </button>
      <button
        :class="{ active: activeTab === 'utilization' }"
        @click="activeTab = 'utilization'"
      >
        Использование ТС
      </button>
    </div>

    <div v-if="loading" class="loading">Загрузка...</div>

    <!-- Gamma Tab -->
    <template v-else-if="activeTab === 'gamma' && gammaData">
      <div class="tab-controls">
        <label>Группировка:</label>
        <select v-model="gammaGroupBy">
          <option value="vehicle">По ТС</option>
          <option value="driver">По водителям</option>
          <option value="date">По датам</option>
        </select>
      </div>

      <div class="metric-explanation">
        <strong>γ (гамма)</strong> — коэффициент использования грузоподъёмности.
        <code>γ = q<sub>ф</sub> / q<sub>н</sub></code>, где q<sub>ф</sub> — фактическая масса груза, q<sub>н</sub> — номинальная грузоподъёмность (в данной работе: P95).
        <span class="norm">Норма: 85–95%</span>
      </div>

      <div class="grid grid-3">
        <div class="card stat-card">
          <div class="stat-value">{{ formatNumber(gammaData.overall.total_trips_analyzed) }}</div>
          <div class="stat-label">Рейсов проанализировано</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value" :class="getStatusClass(gammaData.overall.status)">
            {{ formatGamma(gammaData.overall.avg_gamma) }}
          </div>
          <div class="stat-label">Средний γ</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value" :class="getStatusClass(gammaData.overall.status)">
            {{ getStatusLabel(gammaData.overall.status) }}
          </div>
          <div class="stat-label">Статус</div>
        </div>
      </div>

      <div class="grid grid-2" v-if="gammaGroupBy !== 'date'">
        <div class="card">
          <div class="card-header">
            <div class="card-title">Распределение по зонам загрузки</div>
            <button class="chart-export-btn" @click="exportChart(gammaPieRef, 'gamma-distribution')" title="Скачать PNG">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
              </svg>
            </button>
          </div>
          <v-chart ref="gammaPieRef" class="chart-tall" :option="gammaPieOption" autoresize />
        </div>
        <div class="card">
          <div class="card-header">
            <div class="card-title">γ по {{ gammaGroupBy === 'vehicle' ? 'ТС' : 'водителям' }} (топ-15)</div>
            <button class="chart-export-btn" @click="exportChart(gammaBarRef, `gamma-${gammaGroupBy}`)" title="Скачать PNG">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
              </svg>
            </button>
          </div>
          <v-chart ref="gammaBarRef" class="chart-tall" :option="gammaBarOption" autoresize />
        </div>
      </div>

      <div class="card" v-if="gammaGroupBy !== 'date'">
        <div class="card-header">
          <div class="card-title">Детализация</div>
          <ExportButtons
            v-if="sortedGammaItems.length"
            :data="sortedGammaItems"
            :columns="gammaExportColumns"
            :filename="`gamma-${gammaGroupBy}`"
            sheetName="Загрузка γ"
          />
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="gammaSort.getClass('name')" @click="gammaSort.toggle('name')">
                  {{ gammaGroupBy === 'vehicle' ? 'ТС' : 'Водитель' }} <span class="sort-icon"></span>
                </th>
                <th v-if="gammaGroupBy === 'vehicle'" class="sortable" :class="gammaSort.getClass('vehicle_class')" @click="gammaSort.toggle('vehicle_class')">
                  Класс <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="gammaSort.getClass('trips_count')" @click="gammaSort.toggle('trips_count')">
                  Рейсов <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="gammaSort.getClass('avg_gamma')" @click="gammaSort.toggle('avg_gamma')">
                  Средний γ <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="gammaSort.getClass('in_norm_pct')" @click="gammaSort.toggle('in_norm_pct')">
                  В норме <span class="sort-icon"></span>
                </th>
                <th v-if="gammaGroupBy === 'vehicle'" class="sortable" :class="gammaSort.getClass('underload_pct')" @click="gammaSort.toggle('underload_pct')">
                  Недогруз <span class="sort-icon"></span>
                </th>
                <th v-if="gammaGroupBy === 'vehicle'" class="sortable" :class="gammaSort.getClass('overload_pct')" @click="gammaSort.toggle('overload_pct')">
                  Перегруз <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="gammaSort.getClass('status')" @click="gammaSort.toggle('status')">
                  Статус <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in sortedGammaItems" :key="item.entity_id">
                <td>{{ item.name }}</td>
                <td v-if="gammaGroupBy === 'vehicle'">{{ translateVehicleClass(item.vehicle_class) }}</td>
                <td>{{ item.trips_count }}</td>
                <td>{{ formatGamma(item.avg_gamma) }}</td>
                <td>{{ item.in_norm_pct }}%</td>
                <td v-if="gammaGroupBy === 'vehicle'">{{ item.underload_pct }}%</td>
                <td v-if="gammaGroupBy === 'vehicle'">{{ item.overload_pct }}%</td>
                <td :class="getStatusClass(item.status)">{{ getStatusLabel(item.status) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="note-block">
        <strong>Примечание:</strong> Показатель γ может варьироваться в зависимости от точки погрузки (экскаватора) и типа груза.
        Подробный анализ — на странице <router-link to="/analysis">Анализ</router-link>, вкладка «Маршруты и погрузка».
      </div>
    </template>

    <!-- Cycle Time Tab -->
    <template v-else-if="activeTab === 'cycle' && cycleData">
      <div class="tab-controls">
        <label>Группировка:</label>
        <select v-model="cycleGroupBy">
          <option value="driver">По водителям</option>
          <option value="vehicle">По ТС</option>
          <option value="hour">По часам</option>
        </select>
      </div>

      <div class="metric-explanation">
        <strong>Tц</strong> — время цикла рейса (интервал между последовательными регистрациями).
        Включает погрузку, движение, разгрузку, возврат.
        <span class="norm">Анализируются интервалы 10–180 мин.</span>
      </div>

      <div class="grid grid-3">
        <div class="card stat-card">
          <div class="stat-value">{{ formatNumber(cycleData.overall.total_intervals) }}</div>
          <div class="stat-label">Интервалов</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value">{{ cycleData.overall.avg_cycle_min?.toFixed(1) ?? '-' }} мин</div>
          <div class="stat-label">Средний Tц</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value">{{ cycleData.overall.median_cycle_min?.toFixed(1) ?? '-' }} мин</div>
          <div class="stat-label">Медианный Tц</div>
        </div>
      </div>
      <div class="grid grid-3">
        <div class="card stat-card">
          <div class="stat-value">{{ cycleData.overall.p5_cycle_min?.toFixed(1) ?? '-' }} мин</div>
          <div class="stat-label">P5 (быстрые 5%)</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value">{{ cycleData.overall.p95_cycle_min?.toFixed(1) ?? '-' }} мин</div>
          <div class="stat-label">P95 (медленные 5%)</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value">{{ cycleData.overall.potential_trips_per_shift?.toFixed(1) ?? '-' }}</div>
          <div class="stat-label">Рейсов/смену (потенц.)</div>
        </div>
      </div>

      <!-- Гистограмма распределения времени цикла -->
      <div class="card" v-if="cycleDistribution?.bins.length">
        <div class="card-header">
          <div class="card-title">Распределение времени цикла</div>
          <button class="chart-export-btn" @click="exportChart(cycleHistRef, 'cycle-time-distribution')" title="Скачать PNG">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
          </button>
        </div>
        <div class="histogram-legend">
          <span class="legend-item"><span class="legend-color mean"></span> Среднее: {{ cycleDistribution.statistics.mean }} мин</span>
          <span class="legend-item"><span class="legend-color median"></span> Медиана: {{ cycleDistribution.statistics.median }} мин</span>
          <span class="legend-item">Мода: {{ cycleDistribution.statistics.mode_bin ?? '-' }} мин</span>
        </div>
        <v-chart ref="cycleHistRef" class="chart-tall" :option="cycleHistOption" autoresize />
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Медианное время цикла по {{ cycleGroupBy === 'driver' ? 'водителям' : cycleGroupBy === 'vehicle' ? 'ТС' : 'часам' }} (топ-15)</div>
          <button class="chart-export-btn" @click="exportChart(cycleBarRef, `cycle-${cycleGroupBy}`)" title="Скачать PNG">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
          </button>
        </div>
        <v-chart ref="cycleBarRef" class="chart-tall" :option="cycleBarOption" autoresize />
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Детализация</div>
          <ExportButtons
            v-if="sortedCycleItems.length"
            :data="sortedCycleItems"
            :columns="cycleExportColumns"
            :filename="`cycle-time-${cycleGroupBy}`"
            sheetName="Время цикла"
          />
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="cycleSort.getClass(cycleGroupBy === 'hour' ? 'label' : 'name')" @click="cycleSort.toggle(cycleGroupBy === 'hour' ? 'label' : 'name')">
                  {{ cycleGroupBy === 'driver' ? 'Водитель' : cycleGroupBy === 'vehicle' ? 'ТС' : 'Час' }} <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="cycleSort.getClass('intervals_count')" @click="cycleSort.toggle('intervals_count')">
                  Интервалов <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="cycleSort.getClass('median_cycle_min')" @click="cycleSort.toggle('median_cycle_min')">
                  Медиана (мин) <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="cycleSort.getClass('avg_cycle_min')" @click="cycleSort.toggle('avg_cycle_min')">
                  Среднее (мин) <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="cycleSort.getClass('min_cycle_min')" @click="cycleSort.toggle('min_cycle_min')">
                  Мин <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="cycleSort.getClass('max_cycle_min')" @click="cycleSort.toggle('max_cycle_min')">
                  Макс <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="cycleSort.getClass('potential_trips_per_shift')" @click="cycleSort.toggle('potential_trips_per_shift')">
                  Рейсов/смену <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(item, idx) in sortedCycleItems" :key="idx">
                <td>{{ cycleGroupBy === 'hour' ? item.label : item.name }}</td>
                <td>{{ item.intervals_count }}</td>
                <td>{{ item.median_cycle_min }}</td>
                <td>{{ item.avg_cycle_min }}</td>
                <td>{{ item.min_cycle_min }}</td>
                <td>{{ item.max_cycle_min }}</td>
                <td>{{ item.potential_trips_per_shift }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- Productivity Tab -->
    <template v-else-if="activeTab === 'productivity' && prodData">
      <div class="tab-controls">
        <label>Группировка:</label>
        <select v-model="prodGroupBy">
          <option value="driver">По водителям</option>
          <option value="vehicle">По ТС</option>
          <option value="date">По датам</option>
        </select>
        <label>Смена:</label>
        <select v-model="prodShift">
          <option value="">Все смены</option>
          <option value="day">1 смена (08:00-20:00)</option>
          <option value="night">2 смена (20:00-08:00)</option>
        </select>
      </div>

      <div class="metric-explanation">
        <strong>Псм</strong> — производительность за смену.
        Показывает эффективность работы водителей и техники.
      </div>

      <div class="grid grid-4">
        <div class="card stat-card">
          <div class="stat-value">{{ formatNumber(prodData.overall.total_trips) }}</div>
          <div class="stat-label">Всего рейсов</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value">{{ formatNumber(Math.round(prodData.overall.total_tonnage)) }} т</div>
          <div class="stat-label">Общий тоннаж</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value">{{ prodData.overall.avg_trips_per_day }}</div>
          <div class="stat-label">Рейсов/день</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value">{{ formatNumber(Math.round(prodData.overall.avg_tonnage_per_day)) }} т</div>
          <div class="stat-label">Тоннаж/день</div>
        </div>
      </div>

      <div class="card" v-if="prodGroupBy !== 'date'">
        <div class="card-header">
          <div class="card-title">Производительность по {{ prodGroupBy === 'driver' ? 'водителям' : 'ТС' }} (топ-15)</div>
          <button class="chart-export-btn" @click="exportChart(prodBarRef, `productivity-${prodGroupBy}`)" title="Скачать PNG">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
          </button>
        </div>
        <v-chart ref="prodBarRef" class="chart-tall" :option="prodBarOption" autoresize />
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Детализация</div>
          <ExportButtons
            v-if="sortedProdItems.length"
            :data="sortedProdItems"
            :columns="prodExportColumns"
            :filename="`productivity-${prodGroupBy}`"
            sheetName="Производительность"
          />
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="prodSort.getClass(prodGroupBy === 'date' ? 'date' : 'name')" @click="prodSort.toggle(prodGroupBy === 'date' ? 'date' : 'name')">
                  {{ prodGroupBy === 'driver' ? 'Водитель' : prodGroupBy === 'vehicle' ? 'ТС' : 'Дата' }} <span class="sort-icon"></span>
                </th>
                <th v-if="prodGroupBy === 'vehicle'" class="sortable" :class="prodSort.getClass('vehicle_class')" @click="prodSort.toggle('vehicle_class')">
                  Класс <span class="sort-icon"></span>
                </th>
                <th v-if="prodGroupBy !== 'date'" class="sortable" :class="prodSort.getClass('work_days')" @click="prodSort.toggle('work_days')">
                  Раб. дней <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="prodSort.getClass('total_trips')" @click="prodSort.toggle('total_trips')">
                  Рейсов <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="prodSort.getClass('total_tonnage')" @click="prodSort.toggle('total_tonnage')">
                  Тоннаж <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="prodSort.getClass('avg_load')" @click="prodSort.toggle('avg_load')">
                  Ср. загрузка <span class="sort-icon"></span>
                </th>
                <th v-if="prodGroupBy !== 'date'" class="sortable" :class="prodSort.getClass('trips_per_day')" @click="prodSort.toggle('trips_per_day')">
                  Рейсов/день <span class="sort-icon"></span>
                </th>
                <th v-if="prodGroupBy !== 'date'" class="sortable" :class="prodSort.getClass('tonnage_per_day')" @click="prodSort.toggle('tonnage_per_day')">
                  Тоннаж/день <span class="sort-icon"></span>
                </th>
                <th v-if="prodGroupBy === 'date'" class="sortable" :class="prodSort.getClass('active_vehicles')" @click="prodSort.toggle('active_vehicles')">
                  Активных ТС <span class="sort-icon"></span>
                </th>
                <th v-if="prodGroupBy === 'date'" class="sortable" :class="prodSort.getClass('tonnage_per_vehicle')" @click="prodSort.toggle('tonnage_per_vehicle')">
                  Тоннаж/ТС <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(item, idx) in sortedProdItems" :key="idx">
                <td>{{ prodGroupBy === 'date' ? item.date : item.name }}</td>
                <td v-if="prodGroupBy === 'vehicle'">{{ translateVehicleClass(item.vehicle_class) }}</td>
                <td v-if="prodGroupBy !== 'date'">{{ item.work_days }}</td>
                <td>{{ item.total_trips ?? item.trips_count }}</td>
                <td>{{ formatNumber(Math.round(item.total_tonnage ?? item.tonnage ?? 0)) }} т</td>
                <td>{{ item.avg_load?.toFixed(1) }} т</td>
                <td v-if="prodGroupBy !== 'date'">{{ item.trips_per_day }}</td>
                <td v-if="prodGroupBy !== 'date'">{{ formatNumber(Math.round(item.tonnage_per_day ?? 0)) }} т</td>
                <td v-if="prodGroupBy === 'date'">{{ item.active_vehicles }}</td>
                <td v-if="prodGroupBy === 'date'">{{ formatNumber(Math.round(item.tonnage_per_vehicle ?? 0)) }} т</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- Utilization Tab -->
    <template v-else-if="activeTab === 'utilization' && utilizationData">
      <div class="metric-explanation">
        <strong>Использование ТС</strong> — доля рабочих дней от общего периода (аппроксимация КТГ).
        Средний показатель: <strong>{{ utilizationData.avg_utilization_pct }}%</strong>
      </div>
      <div class="card">
        <div class="card-header">
          <div class="card-title">Коэффициент использования по ТС</div>
          <button class="chart-export-btn" @click="exportChart(utilizationBarRef, 'vehicle-utilization')" title="Скачать PNG">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
          </button>
        </div>
        <v-chart ref="utilizationBarRef" class="chart-tall" :option="utilizationBarOption" autoresize />
      </div>
      <div class="card">
        <div class="card-header">
          <div class="card-title">Детализация</div>
          <ExportButtons
            v-if="sortedUtilization.length"
            :data="sortedUtilization"
            :columns="utilizationExportColumns"
            filename="vehicle-utilization"
            sheetName="Использование ТС"
          />
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="utilSort.getClass('reg_number')" @click="utilSort.toggle('reg_number')">
                  ТС <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="utilSort.getClass('vehicle_class')" @click="utilSort.toggle('vehicle_class')">
                  Класс <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="utilSort.getClass('work_days')" @click="utilSort.toggle('work_days')">
                  Раб. дней <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="utilSort.getClass('total_days')" @click="utilSort.toggle('total_days')">
                  Всего дней <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="utilSort.getClass('utilization_pct')" @click="utilSort.toggle('utilization_pct')">
                  Использование <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="utilSort.getClass('trips_count')" @click="utilSort.toggle('trips_count')">
                  Рейсов <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="utilSort.getClass('tonnage')" @click="utilSort.toggle('tonnage')">
                  Тоннаж <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="utilSort.getClass('trips_per_work_day')" @click="utilSort.toggle('trips_per_work_day')">
                  Рейсов/раб.день <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="v in sortedUtilization" :key="v.vehicle_id">
                <td><strong>{{ v.reg_number }}</strong></td>
                <td>{{ translateVehicleClass(v.vehicle_class) }}</td>
                <td>{{ v.work_days }}</td>
                <td>{{ v.total_days }}</td>
                <td :class="v.utilization_pct >= 80 ? 'status-ok' : v.utilization_pct >= 50 ? 'status-warning' : 'status-critical'">
                  <strong>{{ v.utilization_pct }}%</strong>
                </td>
                <td>{{ formatNumber(v.trips_count) }}</td>
                <td>{{ formatNumber(Math.round(v.tonnage)) }} т</td>
                <td>{{ v.trips_per_work_day }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
    </template>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  flex-wrap: wrap;
  gap: 10px;
}

.page-header h2 {
  font-size: 24px;
}

.tabs {
  display: flex;
  gap: 8px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}

.tabs button {
  padding: 10px 20px;
  border: 1px solid var(--border-color);
  background: var(--bg-secondary);
  cursor: pointer;
  border-radius: 4px;
  font-size: 14px;
  transition: all 0.2s;
}

.tabs button:hover {
  background: var(--bg-primary);
}

.tabs button.active {
  background: var(--primary-color);
  color: white;
  border-color: var(--primary-color);
}

.tab-controls {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
}

.tab-controls select {
  padding: 8px 12px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: white;
}

.metric-explanation {
  background: #f0f5ff;
  border: 1px solid #adc6ff;
  border-radius: 4px;
  padding: 12px 16px;
  margin-bottom: 20px;
  font-size: 14px;
}

.metric-explanation code {
  background: #e6f4ff;
  padding: 2px 6px;
  border-radius: 3px;
  font-family: monospace;
}

.metric-explanation .norm {
  color: #52c41a;
  font-weight: 500;
  margin-left: 8px;
}

.note-block {
  margin-top: 16px;
  padding: 12px 16px;
  background: var(--bg);
  border-left: 3px solid var(--primary);
  border-radius: 4px;
  font-size: 0.9rem;
  color: var(--text-secondary);
}

.note-block a {
  color: var(--primary);
  text-decoration: none;
}

.note-block a:hover {
  text-decoration: underline;
}

.chart-export-btn {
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

.chart-export-btn:hover {
  background: var(--bg);
  color: var(--primary);
  border-color: var(--primary);
}

.loading {
  text-align: center;
  padding: 40px;
  color: var(--text-secondary);
}

.stat-card {
  text-align: center;
  padding: 20px;
}

.stat-value {
  font-size: 28px;
  font-weight: 600;
  color: var(--text-primary);
}

.stat-value small {
  font-size: 14px;
  font-weight: normal;
  color: var(--text-secondary);
}

.stat-label {
  font-size: 13px;
  color: var(--text-secondary);
  margin-top: 4px;
}

.chart-tall {
  height: 400px;
}

.histogram-legend {
  display: flex;
  gap: 20px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--text-secondary);
  flex-wrap: wrap;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
}

.legend-color {
  width: 16px;
  height: 3px;
  border-radius: 1px;
}

.legend-color.mean {
  background: #ff4d4f;
}

.legend-color.median {
  background: #52c41a;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  flex-wrap: wrap;
  gap: 12px;
}

.card-header .card-title {
  margin-bottom: 0;
}

.status-ok {
  color: #52c41a;
}

.status-warning {
  color: #faad14;
}

.status-critical {
  color: #ff4d4f;
}

.grid-3 {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 20px;
}

.grid-4 {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 20px;
}

@media (max-width: 768px) {
  .tabs {
    flex-direction: column;
  }

  .tabs button {
    width: 100%;
  }

  .grid-3,
  .grid-4 {
    grid-template-columns: repeat(2, 1fr);
  }

  .stat-value {
    font-size: 22px;
  }

  .chart-tall {
    height: 300px;
  }
}

@media (max-width: 480px) {
  .grid-3,
  .grid-4 {
    grid-template-columns: 1fr;
  }
}

.no-data {
  text-align: center;
  padding: 60px 20px;
  background: var(--card-bg);
  border-radius: 8px;
  color: var(--text-secondary);
}

.no-data p {
  margin: 8px 0;
}
</style>
