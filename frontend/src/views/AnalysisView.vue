<script setup lang="ts">
import { ref, onMounted, watch, computed } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { HeatmapChart, BarChart as EBarChart, SankeyChart, PieChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  VisualMapComponent,
  LegendComponent,
} from 'echarts/components'
import VChart from 'vue-echarts'
import {
  getPeriod,
  getHeatmap,
  getShiftComparison,
  getRoutes,
  getDriverRating,
  getCargoFlow,
  getAnomalies,
  getProductivityAnalysis,
  getLoadingPoints,
  getCargoLoading,
  type HeatmapData,
  type ShiftData,
  type RouteData,
  type DriverRating,
  type SankeyNode,
  type SankeyLink,
  type AnomalySummary,
  type LoadAnomaly,
  type LoadingPoint,
  type CargoLoading,
} from '../services/api'
import SearchableSelect from '../components/SearchableSelect.vue'
import ExportButtons from '../components/ExportButtons.vue'
import { exportChartToPNG, type ExportColumn } from '../utils/export'

use([CanvasRenderer, HeatmapChart, EBarChart, SankeyChart, PieChart, GridComponent, TooltipComponent, VisualMapComponent, LegendComponent])

const loading = ref(true)
const noData = ref(false)
const startDate = ref('')
const endDate = ref('')
const activeTab = ref<'anomalies' | 'heatmap' | 'shifts' | 'routes' | 'rating' | 'sankey'>('anomalies')

// Sorting state for tables
const shiftsSortKey = ref<string | null>(null)
const shiftsSortOrder = ref<'asc' | 'desc' | null>(null)
const routesSortKey = ref<string | null>(null)
const routesSortOrder = ref<'asc' | 'desc' | null>(null)
const ratingSortKey = ref<string | null>(null)
const ratingSortOrder = ref<'asc' | 'desc' | null>(null)
const anomalySortKey = ref<string | null>(null)
const anomalySortOrder = ref<'asc' | 'desc' | null>(null)

function createSortHandler(sortKeyRef: typeof shiftsSortKey, sortOrderRef: typeof shiftsSortOrder) {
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

const shiftsSort = createSortHandler(shiftsSortKey, shiftsSortOrder)
const routesSort = createSortHandler(routesSortKey, routesSortOrder)
const ratingSort = createSortHandler(ratingSortKey, ratingSortOrder)
const anomalySort = createSortHandler(anomalySortKey, anomalySortOrder)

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

// Data
const heatmapData = ref<HeatmapData | null>(null)
const shiftsData = ref<ShiftData[]>([])

// Shift drill-down state
const selectedShift = ref<'day' | 'night' | null>(null)
const shiftDrilldownLoading = ref(false)
const shiftDrilldownData = ref<{
  date: string
  trips_count: number
  tonnage: number
  avg_load: number
  avg_gamma: number | null
}[]>([])

// Drill-down sorting
const drilldownSortKey = ref<string | null>('date')
const drilldownSortOrder = ref<'asc' | 'desc' | null>('desc')
const drilldownSort = createSortHandler(drilldownSortKey, drilldownSortOrder)

const routesData = ref<RouteData[]>([])
const loadingPointsData = ref<{ overall_avg_load: number; loading_points: LoadingPoint[] } | null>(null)
const cargoLoadingData = ref<CargoLoading[]>([])
const ratingData = ref<{ formula: string; min_work_days_filter: number; drivers: DriverRating[] } | null>(null)
const sankeyData = ref<{ nodes: SankeyNode[]; links: SankeyLink[]; total_tonnage: number } | null>(null)

// Loading points sorting
const loadingPointsSortKey = ref<string | null>(null)
const loadingPointsSortOrder = ref<'asc' | 'desc' | null>(null)
const loadingPointsSort = createSortHandler(loadingPointsSortKey, loadingPointsSortOrder)

// Anomalies data
const anomaliesData = ref<{
  summary: AnomalySummary
  load_anomalies: LoadAnomaly[]
} | null>(null)

// Anomaly filters and pagination
const anomalyTypeFilter = ref<'all' | 'critical_underload' | 'above_p95'>('all')
const anomalyDriverFilter = ref('')
const anomalyVehicleFilter = ref('')
const anomalyPage = ref(1)
const anomalyPerPage = ref(20)
const anomalyPerPageOptions = [10, 20, 50, 100]
const anomalyGoToPage = ref('')

// Unique drivers and vehicles for filter dropdowns (SearchableSelect format)
const anomalyDriverOptions = computed(() => {
  if (!anomaliesData.value) return []
  const names = new Set(anomaliesData.value.load_anomalies.map(a => a.driver_name))
  return [...names]
    .sort((a, b) => a.localeCompare(b, 'ru'))
    .map(name => ({ value: name, label: name }))
})

const anomalyVehicleOptions = computed(() => {
  if (!anomaliesData.value) return []
  const regs = new Set(anomaliesData.value.load_anomalies.map(a => a.reg_number))
  return [...regs]
    .sort((a, b) => a.localeCompare(b, 'ru'))
    .map(reg => ({ value: reg, label: reg }))
})

// Filter and paginate anomalies
const filteredAnomalies = computed(() => {
  if (!anomaliesData.value) return []
  let result = anomaliesData.value.load_anomalies

  // Filter by type
  if (anomalyTypeFilter.value !== 'all') {
    result = result.filter(a => a.anomaly_type === anomalyTypeFilter.value)
  }

  // Filter by driver
  if (anomalyDriverFilter.value) {
    result = result.filter(a => a.driver_name === anomalyDriverFilter.value)
  }

  // Filter by vehicle
  if (anomalyVehicleFilter.value) {
    result = result.filter(a => a.reg_number === anomalyVehicleFilter.value)
  }

  return result
})

const sortedFilteredAnomalies = computed(() => {
  return sortData(filteredAnomalies.value, anomalySortKey.value, anomalySortOrder.value)
})

const anomalyPagination = computed(() => {
  const total = sortedFilteredAnomalies.value.length
  const pages = Math.ceil(total / anomalyPerPage.value) || 1
  return { total, pages, page: anomalyPage.value }
})

const paginatedAnomalies = computed(() => {
  const start = (anomalyPage.value - 1) * anomalyPerPage.value
  const end = start + anomalyPerPage.value
  return sortedFilteredAnomalies.value.slice(start, end)
})

function handleAnomalyGoToPage() {
  const p = parseInt(anomalyGoToPage.value)
  if (p >= 1 && p <= anomalyPagination.value.pages) {
    anomalyPage.value = p
  }
  anomalyGoToPage.value = ''
}

function resetAnomalyFilters() {
  anomalyTypeFilter.value = 'all'
  anomalyDriverFilter.value = ''
  anomalyVehicleFilter.value = ''
  anomalySortKey.value = null
  anomalySortOrder.value = null
  anomalyPage.value = 1
}

// Reset page when filters change
watch([anomalyTypeFilter, anomalyDriverFilter, anomalyVehicleFilter, anomalyPerPage], () => {
  anomalyPage.value = 1
})

// Filter for driver rating
const ratingMinWorkDays = ref(10)

// Chart refs for PNG export
const heatmapRef = ref<InstanceType<typeof VChart> | null>(null)
const shiftsTripsPieRef = ref<InstanceType<typeof VChart> | null>(null)
const shiftsTonnagePieRef = ref<InstanceType<typeof VChart> | null>(null)
const shiftsEfficiencyRef = ref<InstanceType<typeof VChart> | null>(null)
const ratingBarRef = ref<InstanceType<typeof VChart> | null>(null)
const sankeyRef = ref<InstanceType<typeof VChart> | null>(null)

type ChartInstance = InstanceType<typeof VChart> | null

function exportChart(chartInstance: ChartInstance, filename: string) {
  if (chartInstance?.chart) {
    exportChartToPNG(chartInstance.chart, filename)
  }
}

const formatNumber = (n: number) => n.toLocaleString('ru-RU')
const formatGamma = (g: number | null) => g ? (g * 100).toFixed(1) + '%' : '-'
const formatDeviation = (d: number) => d > 0 ? `+${d.toFixed(1)}%` : `${d.toFixed(1)}%`

function getLoadingPointStatusLabel(status: string) {
  switch (status) {
    case 'critical': return 'Критично'
    case 'warning': return 'Внимание'
    case 'excellent': return 'Отлично'
    default: return 'Норма'
  }
}

function getLoadingPointStatusClass(status: string) {
  switch (status) {
    case 'critical': return 'status-critical'
    case 'warning': return 'status-warning'
    case 'excellent': return 'status-excellent'
    default: return 'status-normal'
  }
}

async function loadHeatmap() {
  loading.value = true
  try {
    const res = await getHeatmap(startDate.value, endDate.value, 'trips')
    heatmapData.value = res.data
  } catch (e) {
    console.error('Error loading heatmap:', e)
  } finally {
    loading.value = false
  }
}

async function loadShifts() {
  loading.value = true
  selectedShift.value = null // Reset drill-down when reloading
  shiftDrilldownData.value = []
  try {
    const res = await getShiftComparison(startDate.value, endDate.value)
    shiftsData.value = res.data.shifts
  } catch (e) {
    console.error('Error loading shifts:', e)
  } finally {
    loading.value = false
  }
}

async function toggleShiftDrilldown(shift: 'day' | 'night') {
  // If clicking the same shift, collapse
  if (selectedShift.value === shift) {
    selectedShift.value = null
    shiftDrilldownData.value = []
    return
  }

  // If switching shifts, don't collapse - just update
  const wasOpen = selectedShift.value !== null
  selectedShift.value = shift

  // Only show loading if panel wasn't open (to avoid flicker)
  if (!wasOpen) {
    shiftDrilldownLoading.value = true
  }

  try {
    const res = await getProductivityAnalysis(startDate.value, endDate.value, 'date', shift)
    // Transform items to our drill-down format
    shiftDrilldownData.value = res.data.items.map(item => ({
      date: item.date || '',
      trips_count: item.trips_count || item.total_trips || 0,
      tonnage: item.tonnage || item.total_tonnage || 0,
      avg_load: item.avg_load || 0,
      avg_gamma: null, // Not available in productivity endpoint, will compute if needed
    }))
  } catch (e) {
    console.error('Error loading shift drill-down:', e)
    shiftDrilldownData.value = []
  } finally {
    shiftDrilldownLoading.value = false
  }
}

// Computed for drill-down statistics
const shiftDrilldownStats = computed(() => {
  if (!shiftDrilldownData.value.length) return null
  const data = shiftDrilldownData.value
  const avgTrips = data.reduce((s, d) => s + d.trips_count, 0) / data.length
  const avgTonnage = data.reduce((s, d) => s + d.tonnage, 0) / data.length
  const avgLoad = data.reduce((s, d) => s + d.avg_load, 0) / data.length
  return { avgTrips, avgTonnage, avgLoad }
})

// Drill-down data with computed deviation
const drilldownDataWithDeviation = computed(() => {
  const avgTonnage = shiftDrilldownStats.value?.avgTonnage || 0
  return shiftDrilldownData.value.map(d => ({
    ...d,
    deviation: avgTonnage ? ((d.tonnage - avgTonnage) / avgTonnage * 100) : 0,
  }))
})

// Sorted drill-down data
const sortedDrilldownData = computed(() => {
  return sortData(drilldownDataWithDeviation.value, drilldownSortKey.value, drilldownSortOrder.value)
})

async function loadRoutes() {
  loading.value = true
  try {
    // Load all data for routes tab in parallel
    const [routesRes, loadingPointsRes, cargoRes] = await Promise.all([
      getRoutes(startDate.value, endDate.value, 15),
      getLoadingPoints(startDate.value, endDate.value),
      getCargoLoading(startDate.value, endDate.value),
    ])
    routesData.value = routesRes.data.routes
    loadingPointsData.value = {
      overall_avg_load: loadingPointsRes.data.overall_avg_load,
      loading_points: loadingPointsRes.data.loading_points,
    }
    cargoLoadingData.value = cargoRes.data.cargo_types
  } catch (e) {
    console.error('Error loading routes:', e)
  } finally {
    loading.value = false
  }
}

async function loadRating() {
  loading.value = true
  try {
    const res = await getDriverRating(startDate.value, endDate.value, ratingMinWorkDays.value)
    ratingData.value = {
      formula: res.data.formula,
      min_work_days_filter: res.data.min_work_days_filter,
      drivers: res.data.drivers,
    }
  } catch (e) {
    console.error('Error loading rating:', e)
  } finally {
    loading.value = false
  }
}

async function loadSankey() {
  loading.value = true
  try {
    const res = await getCargoFlow(startDate.value, endDate.value, 100)
    sankeyData.value = {
      nodes: res.data.nodes,
      links: res.data.links,
      total_tonnage: res.data.total_tonnage,
    }
  } catch (e) {
    console.error('Error loading sankey:', e)
  } finally {
    loading.value = false
  }
}

async function loadAnomaliesData() {
  loading.value = true
  try {
    const res = await getAnomalies(startDate.value, endDate.value)
    anomaliesData.value = res.data
  } catch (e) {
    console.error('Error loading anomalies data:', e)
  } finally {
    loading.value = false
  }
}

async function loadTabData() {
  if (activeTab.value === 'anomalies') await loadAnomaliesData()
  else if (activeTab.value === 'heatmap') await loadHeatmap()
  else if (activeTab.value === 'shifts') await loadShifts()
  else if (activeTab.value === 'routes') await loadRoutes()
  else if (activeTab.value === 'rating') await loadRating()
  else if (activeTab.value === 'sankey') await loadSankey()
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
watch(ratingMinWorkDays, () => {
  if (activeTab.value === 'rating') loadRating()
})

// Charts
const heatmapOption = computed(() => {
  if (!heatmapData.value) return {}
  const data = heatmapData.value
  return {
    tooltip: {
      position: 'top',
      formatter: (params: { value: number[] }) => {
        const hour = params.value[0]
        const weekday = data.weekdays[params.value[1]]
        const value = params.value[2]
        return `${weekday} ${hour}:00<br/>Рейсов: <b>${value}</b>`
      },
    },
    grid: { top: 30, bottom: 80, left: 60, right: 30 },
    xAxis: {
      type: 'category',
      data: data.hours,
      splitArea: { show: true },
      axisLabel: { fontSize: 10 },
    },
    yAxis: {
      type: 'category',
      data: data.weekdays,
      splitArea: { show: true },
    },
    visualMap: {
      min: 0,
      max: data.max_value,
      calculable: true,
      orient: 'horizontal',
      left: 'center',
      bottom: 10,
      inRange: {
        color: ['#f0f9ff', '#bae6fd', '#38bdf8', '#0284c7', '#0c4a6e'],
      },
    },
    series: [{
      type: 'heatmap',
      data: data.data,
      label: { show: false },
      emphasis: {
        itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0, 0, 0, 0.5)' },
      },
    }],
  }
})

// Pie chart for trips distribution by shift
const shiftsTripsPieOption = computed(() => {
  if (!shiftsData.value.length) return {}
  return {
    tooltip: {
      trigger: 'item',
      formatter: '{b}: {c} ({d}%)',
    },
    legend: { orient: 'horizontal', bottom: 0 },
    series: [{
      type: 'pie',
      radius: ['40%', '70%'],
      avoidLabelOverlap: false,
      itemStyle: {
        borderRadius: 4,
        borderColor: '#fff',
        borderWidth: 2,
      },
      label: {
        show: true,
        formatter: '{d}%',
        fontSize: 14,
        fontWeight: 'bold',
      },
      emphasis: {
        label: { show: true, fontSize: 16, fontWeight: 'bold' },
      },
      data: shiftsData.value.map((s, i) => ({
        name: s.label,
        value: s.trips_count,
        itemStyle: { color: i === 0 ? '#3b82f6' : '#8b5cf6' },
      })),
    }],
  }
})

// Pie chart for tonnage distribution by shift
const shiftsTonnagePieOption = computed(() => {
  if (!shiftsData.value.length) return {}
  return {
    tooltip: {
      trigger: 'item',
      formatter: (params: { name: string; value: number; percent: number }) =>
        `${params.name}: ${Math.round(params.value).toLocaleString('ru-RU')} т (${params.percent}%)`,
    },
    legend: { orient: 'horizontal', bottom: 0 },
    series: [{
      type: 'pie',
      radius: ['40%', '70%'],
      avoidLabelOverlap: false,
      itemStyle: {
        borderRadius: 4,
        borderColor: '#fff',
        borderWidth: 2,
      },
      label: {
        show: true,
        formatter: (params: { percent: number }) => `${params.percent.toFixed(1)}%`,
        fontSize: 14,
        fontWeight: 'bold',
      },
      emphasis: {
        label: { show: true, fontSize: 16, fontWeight: 'bold' },
      },
      data: shiftsData.value.map((s, i) => ({
        name: s.label,
        value: s.tonnage,
        itemStyle: { color: i === 0 ? '#10b981' : '#f59e0b' },
      })),
    }],
  }
})

// Horizontal bar chart comparing efficiency metrics between shifts
const shiftsEfficiencyOption = computed(() => {
  if (!shiftsData.value.length) return {}
  const shift1 = shiftsData.value[0]
  const shift2 = shiftsData.value[1]
  if (!shift1 || !shift2) return {}

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params: { name: string; seriesName: string; value: number }[]) => {
        const name = params[0].name
        let html = `<strong>${name}</strong><br/>`
        params.forEach(p => {
          const unit = name === 'γ (%)' ? '%' : name === 'Рейсов/день' ? '' : ' т'
          html += `${p.seriesName}: ${p.value.toFixed(1)}${unit}<br/>`
        })
        return html
      },
    },
    legend: { bottom: 0 },
    grid: { left: '3%', right: '4%', bottom: '15%', containLabel: true },
    xAxis: { type: 'value' },
    yAxis: {
      type: 'category',
      data: ['Ср. загрузка (т)', 'γ (%)', 'Рейсов/день'],
      axisLabel: { fontSize: 12 },
    },
    series: [
      {
        name: shift1.label,
        type: 'bar',
        data: [shift1.avg_load, shift1.avg_gamma * 100, shift1.trips_per_day],
        itemStyle: { color: '#3b82f6' },
        label: { show: true, position: 'right', formatter: '{c}' },
      },
      {
        name: shift2.label,
        type: 'bar',
        data: [shift2.avg_load, shift2.avg_gamma * 100, shift2.trips_per_day],
        itemStyle: { color: '#8b5cf6' },
        label: { show: true, position: 'right', formatter: '{c}' },
      },
    ],
  }
})

const ratingBarOption = computed(() => {
  if (!ratingData.value?.drivers.length) return {}
  const top10 = ratingData.value.drivers.slice(0, 10)
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'value', max: 1 },
    yAxis: {
      type: 'category',
      data: top10.map(d => d.full_name).reverse(),
      axisLabel: { fontSize: 11 },
    },
    series: [{
      type: 'bar',
      data: top10.map(d => d.score).reverse(),
      itemStyle: {
        color: (params: { dataIndex: number }) => {
          const colors = ['#fbbf24', '#a3a3a3', '#d97706', '#3b82f6', '#3b82f6', '#3b82f6', '#3b82f6', '#3b82f6', '#3b82f6', '#3b82f6']
          return colors[9 - params.dataIndex] || '#3b82f6'
        },
      },
      label: { show: true, position: 'right', formatter: '{c}' },
    }],
  }
})

const sankeyOption = computed(() => {
  if (!sankeyData.value?.nodes.length) return {}

  // Создаём карту узлов для быстрого доступа к total_tonnage
  const nodeMap = new Map(sankeyData.value.nodes.map(n => [n.name, n]))

  // Узлы с цветами
  const nodes = sankeyData.value.nodes.map(n => ({
    name: n.name,
    itemStyle: {
      color: n.type === 'origin' ? '#3b82f6' : '#10b981',
    },
  }))

  return {
    tooltip: {
      trigger: 'item',
      triggerOn: 'mousemove',
      formatter: (params: { data: { source?: string; target?: string; value?: number; name?: string }; dataType?: string }) => {
        const d = params.data
        if (d.source && d.target) {
          // Link tooltip
          return `${d.source} → ${d.target}<br/><b>${Math.round(d.value || 0).toLocaleString('ru-RU')} т</b>`
        }
        // Node tooltip - show total tonnage from backend
        if (d.name) {
          const nodeData = nodeMap.get(d.name)
          if (nodeData) {
            const direction = nodeData.type === 'origin' ? 'Отправлено' : 'Получено'
            return `<b>${d.name}</b><br/>${direction}: <b>${Math.round(nodeData.total_tonnage || 0).toLocaleString('ru-RU')} т</b>`
          }
        }
        return d.name || ''
      },
    },
    series: [{
      type: 'sankey',
      layoutIterations: 0, // узлы рисуются в порядке массива data (отсортированы по тоннажу на бэкенде)
      emphasis: { focus: 'adjacency' },
      data: nodes,
      links: sankeyData.value.links.map(l => ({
        source: sankeyData.value!.nodes[l.source].name,
        target: sankeyData.value!.nodes[l.target].name,
        value: l.value,
      })),
      lineStyle: { color: 'gradient', curveness: 0.5 },
      label: { fontSize: 10 },
    }],
  }
})

// Sorted data computed properties
const sortedShifts = computed(() => sortData(shiftsData.value, shiftsSortKey.value, shiftsSortOrder.value))
const sortedRoutes = computed(() => sortData(routesData.value, routesSortKey.value, routesSortOrder.value))
const sortedLoadingPoints = computed(() => {
  if (!loadingPointsData.value) return []
  return sortData(loadingPointsData.value.loading_points, loadingPointsSortKey.value, loadingPointsSortOrder.value)
})
const sortedRating = computed(() => {
  if (!ratingData.value) return []
  return sortData(ratingData.value.drivers, ratingSortKey.value, ratingSortOrder.value)
})

// Export columns for each tab
const shiftsExportColumns: ExportColumn[] = [
  { key: 'label', label: 'Смена' },
  { key: 'trips_count', label: 'Рейсов' },
  { key: 'trips_share_pct', label: 'Доля (%)' },
  { key: 'tonnage', label: 'Тоннаж (т)', format: (v) => Math.round(v as number) },
  { key: 'avg_load', label: 'Ср. загрузка (т)', format: (v) => (v as number)?.toFixed(1) },
  { key: 'avg_gamma', label: 'γ', format: (v) => v ? ((v as number) * 100).toFixed(1) + '%' : '-' },
  { key: 'unique_drivers', label: 'Водителей' },
  { key: 'unique_vehicles', label: 'ТС' },
  { key: 'trips_per_day', label: 'Рейсов/день', format: (v) => (v as number)?.toFixed(1) },
  { key: 'tonnage_per_day', label: 'Тонн/день', format: (v) => Math.round(v as number) },
]

const routesExportColumns: ExportColumn[] = [
  { key: 'origin_name', label: 'Откуда' },
  { key: 'destination_name', label: 'Куда' },
  { key: 'trips_count', label: 'Рейсов' },
  { key: 'tonnage', label: 'Тоннаж (т)', format: (v) => Math.round(v as number) },
  { key: 'tonnage_share_pct', label: 'Доля (%)' },
  { key: 'avg_load', label: 'Ср. загрузка (т)', format: (v) => (v as number)?.toFixed(1) },
  { key: 'avg_gamma', label: 'γ', format: (v) => v ? ((v as number) * 100).toFixed(1) + '%' : '-' },
]

const loadingPointsExportColumns: ExportColumn[] = [
  { key: 'name', label: 'Точка погрузки' },
  { key: 'trips_count', label: 'Рейсов' },
  { key: 'tonnage', label: 'Тоннаж (т)', format: (v) => Math.round(v as number) },
  { key: 'avg_load', label: 'Ср. загрузка (т)', format: (v) => (v as number)?.toFixed(2) },
  { key: 'deviation_pct', label: 'Δ от среднего (%)', format: (v) => (v as number) > 0 ? '+' + (v as number).toFixed(1) : (v as number).toFixed(1) },
  { key: 'status', label: 'Статус' },
]

const ratingExportColumns: ExportColumn[] = [
  { key: 'rank', label: 'Место' },
  { key: 'full_name', label: 'Водитель' },
  { key: 'score', label: 'Рейтинг', format: (v) => (v as number).toFixed(3) },
  { key: 'avg_gamma', label: 'γ (%)', format: (v) => v ? ((v as number) * 100).toFixed(1) + '%' : '-' },
  { key: 'trips_per_day', label: 'Рейсов/день', format: (v) => (v as number).toFixed(1) },
  { key: 'tonnage_per_day', label: 'Тоннаж/день', format: (v) => Math.round(v as number) },
  { key: 'work_days', label: 'Раб. дней' },
]

const anomalyExportColumns: ExportColumn[] = [
  { key: 'timestamp', label: 'Дата/время', format: (v) => new Date(v as string).toLocaleString('ru-RU') },
  { key: 'driver_name', label: 'Водитель' },
  { key: 'reg_number', label: 'ТС' },
  { key: 'net_weight', label: 'Нетто (т)', format: (v) => (v as number).toFixed(1) },
  { key: 'max_load', label: 'Max загрузка (т)', format: (v) => (v as number).toFixed(1) },
  { key: 'gamma', label: 'γ', format: (v) => ((v as number) * 100).toFixed(1) + '%' },
  { key: 'anomaly_type', label: 'Тип', format: (v) => v === 'above_p95' ? 'Выше P95' : 'Критический недогруз' },
]
</script>

<template>
  <div>
    <div class="page-header">
      <h2>Анализ</h2>
      <div class="filters" v-if="!noData">
        <input type="date" v-model="startDate" />
        <input type="date" v-model="endDate" />
      </div>
    </div>

    <div v-if="noData" class="no-data">
      <p>В базе данных нет рейсов.</p>
      <p>Выполните импорт данных для начала работы.</p>
    </div>

    <template v-if="!noData">
    <div class="tabs">
      <button :class="{ active: activeTab === 'anomalies' }" @click="activeTab = 'anomalies'">
        Аномалии
      </button>
      <button :class="{ active: activeTab === 'heatmap' }" @click="activeTab = 'heatmap'">
        Тепловая карта
      </button>
      <button :class="{ active: activeTab === 'shifts' }" @click="activeTab = 'shifts'">
        Смены
      </button>
      <button :class="{ active: activeTab === 'routes' }" @click="activeTab = 'routes'">
        Маршруты и погрузка
      </button>
      <button :class="{ active: activeTab === 'rating' }" @click="activeTab = 'rating'">
        Рейтинг
      </button>
      <button :class="{ active: activeTab === 'sankey' }" @click="activeTab = 'sankey'">
        Грузопотоки
      </button>
    </div>

    <div v-if="loading" class="loading">Загрузка...</div>

    <!-- Anomalies Tab -->
    <template v-else-if="activeTab === 'anomalies' && anomaliesData">
      <div class="metric-explanation">
        <strong>Аномалии</strong> — выявление отклонений от нормы.
        Критические недогрузы (γ &lt; 70%) и рейсы выше P95 (γ &gt; 100%).
        <br><small>{{ anomaliesData.summary.note }}</small>
      </div>

      <div class="grid grid-3">
        <div class="card stat-card">
          <div class="stat-value">{{ formatNumber(anomaliesData.summary.total_trips_analyzed) }}</div>
          <div class="stat-label">Проанализировано</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value status-critical">
            {{ anomaliesData.summary.critical_underloads }}
            <small>({{ anomaliesData.summary.critical_underloads_pct }}%)</small>
          </div>
          <div class="stat-label">Критич. недогрузы</div>
        </div>
        <div class="card stat-card">
          <div class="stat-value status-warning">
            {{ anomaliesData.summary.above_p95 }}
            <small>({{ anomaliesData.summary.above_p95_pct }}%)</small>
          </div>
          <div class="stat-label">Выше P95</div>
        </div>
      </div>

      <!-- Filters -->
      <div class="anomaly-filters">
        <select v-model="anomalyTypeFilter">
          <option value="all">Все типы</option>
          <option value="critical_underload">Критические недогрузы</option>
          <option value="above_p95">Выше P95</option>
        </select>
        <SearchableSelect
          v-model="anomalyDriverFilter"
          :options="anomalyDriverOptions"
          placeholder="Поиск водителя..."
          all-label="Все водители"
        />
        <SearchableSelect
          v-model="anomalyVehicleFilter"
          :options="anomalyVehicleOptions"
          placeholder="Поиск ТС..."
          all-label="Все ТС"
        />
        <button
          class="btn-reset"
          @click="resetAnomalyFilters"
          v-if="anomalyTypeFilter !== 'all' || anomalyDriverFilter || anomalyVehicleFilter || anomalySortKey"
        >
          ✕ Сбросить
        </button>
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">
            Аномалии
            <span class="results-count">({{ anomalyPagination.total }} записей)</span>
          </div>
          <ExportButtons
            v-if="sortedFilteredAnomalies.length"
            :data="sortedFilteredAnomalies"
            :columns="anomalyExportColumns"
            filename="anomalies"
            sheetName="Аномалии"
          />
        </div>

        <div v-if="!paginatedAnomalies.length" class="empty-state">
          <div class="empty-icon">🔍</div>
          <div class="empty-message">Аномалии не найдены</div>
        </div>

        <template v-else>
          <div class="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th class="sortable" :class="anomalySort.getClass('timestamp')" @click="anomalySort.toggle('timestamp')">
                    Дата/время <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="anomalySort.getClass('driver_name')" @click="anomalySort.toggle('driver_name')">
                    Водитель <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="anomalySort.getClass('reg_number')" @click="anomalySort.toggle('reg_number')">
                    ТС <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="anomalySort.getClass('net_weight')" @click="anomalySort.toggle('net_weight')">
                    Нетто <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="anomalySort.getClass('max_load')" @click="anomalySort.toggle('max_load')">
                    Max загрузка <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="anomalySort.getClass('gamma')" @click="anomalySort.toggle('gamma')">
                    γ <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="anomalySort.getClass('anomaly_type')" @click="anomalySort.toggle('anomaly_type')">
                    Тип <span class="sort-icon"></span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="a in paginatedAnomalies" :key="a.trip_id">
                  <td>{{ new Date(a.timestamp).toLocaleString('ru-RU') }}</td>
                  <td>{{ a.driver_name }}</td>
                  <td>{{ a.reg_number }}</td>
                  <td>{{ a.net_weight.toFixed(1) }} т</td>
                  <td>{{ a.max_load.toFixed(1) }} т</td>
                  <td :class="a.anomaly_type === 'above_p95' ? 'status-warning' : 'status-critical'">
                    {{ formatGamma(a.gamma) }}
                  </td>
                  <td :class="a.anomaly_type === 'above_p95' ? 'status-warning' : 'status-critical'">
                    {{ a.anomaly_type === 'above_p95' ? 'Выше P95' : 'Критический недогруз' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Pagination -->
          <div class="pagination">
            <div class="pagination-left">
              <label>Показывать:</label>
              <select v-model="anomalyPerPage" class="per-page-select">
                <option v-for="opt in anomalyPerPageOptions" :key="opt" :value="opt">{{ opt }}</option>
              </select>
            </div>

            <div class="pagination-center">
              <button :disabled="anomalyPage <= 1" @click="anomalyPage = 1" title="В начало">⇤</button>
              <button :disabled="anomalyPage <= 1" @click="anomalyPage--" title="Назад">←</button>
              <span class="page-info">{{ anomalyPage }} / {{ anomalyPagination.pages }}</span>
              <button :disabled="anomalyPage >= anomalyPagination.pages" @click="anomalyPage++" title="Вперёд">→</button>
              <button :disabled="anomalyPage >= anomalyPagination.pages" @click="anomalyPage = anomalyPagination.pages" title="В конец">⇥</button>
            </div>

            <div class="pagination-right">
              <input
                type="number"
                v-model="anomalyGoToPage"
                :min="1"
                :max="anomalyPagination.pages"
                placeholder="№"
                class="goto-input"
                @keyup.enter="handleAnomalyGoToPage"
              />
              <button @click="handleAnomalyGoToPage" class="goto-btn">Перейти</button>
              <span class="total">Всего: {{ anomalyPagination.total.toLocaleString('ru-RU') }}</span>
            </div>
          </div>
        </template>
      </div>
    </template>

    <!-- Heatmap -->
    <template v-else-if="activeTab === 'heatmap' && heatmapData">
      <div class="metric-explanation">
        <strong>Тепловая карта</strong> — распределение рейсов по часам и дням недели.
        Позволяет выявить пиковые периоды и "мёртвые зоны".
      </div>
      <div class="card">
        <div class="card-header">
          <div class="card-title">Активность по часам и дням недели</div>
          <button class="chart-export-btn" @click="exportChart(heatmapRef, 'heatmap')" title="Скачать PNG">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
          </button>
        </div>
        <v-chart ref="heatmapRef" class="chart-large" :option="heatmapOption" autoresize />
      </div>
    </template>

    <!-- Shifts -->
    <template v-else-if="activeTab === 'shifts' && shiftsData.length">
      <div class="metric-explanation">
        <strong>Сравнение смен</strong> — анализ эффективности 1 смены (08:00-20:00) и 2 смены (20:00-08:00).
      </div>

      <!-- KPI Cards for each shift -->
      <div class="shifts-kpi-row">
        <div
          v-for="s in shiftsData"
          :key="s.shift"
          class="shift-kpi-card clickable"
          :class="['shift-' + s.shift, { 'selected': selectedShift === s.shift }]"
          @click="toggleShiftDrilldown(s.shift as 'day' | 'night')"
        >
          <div class="shift-kpi-header">
            <span class="shift-name">{{ s.label }}</span>
            <span class="shift-share">{{ s.trips_share_pct }}%</span>
            <span class="drilldown-indicator" :class="{ 'expanded': selectedShift === s.shift }">▼</span>
          </div>
          <div class="shift-kpi-metrics">
            <div class="shift-metric">
              <div class="shift-metric-value">{{ formatNumber(s.trips_count) }}</div>
              <div class="shift-metric-label">рейсов</div>
            </div>
            <div class="shift-metric">
              <div class="shift-metric-value">{{ formatNumber(Math.round(s.tonnage)) }}</div>
              <div class="shift-metric-label">тонн</div>
            </div>
            <div class="shift-metric">
              <div class="shift-metric-value">{{ formatGamma(s.avg_gamma) }}</div>
              <div class="shift-metric-label">γ</div>
            </div>
          </div>
          <div class="shift-kpi-footer">
            <span>{{ s.unique_drivers }} водителей</span>
            <span>{{ s.unique_vehicles }} ТС</span>
            <span>{{ s.trips_per_day.toFixed(1) }} р/день</span>
          </div>
        </div>
      </div>

      <!-- Drill-down Panel -->
      <div v-if="selectedShift" class="drilldown-panel" :class="'drilldown-' + selectedShift">
        <div class="drilldown-header">
          <span class="drilldown-title">
            Детализация: {{ selectedShift === 'day' ? '1 смена (08:00-20:00)' : '2 смена (20:00-08:00)' }}
          </span>
          <button class="drilldown-close" @click="selectedShift = null; shiftDrilldownData = []">✕</button>
        </div>

        <div v-if="shiftDrilldownLoading" class="drilldown-loading">
          Загрузка данных...
        </div>

        <template v-else-if="shiftDrilldownData.length">
          <div class="drilldown-stats" v-if="shiftDrilldownStats">
            <span>Всего дней: <strong>{{ shiftDrilldownData.length }}</strong></span>
            <span>Ср. рейсов/день: <strong>{{ shiftDrilldownStats.avgTrips.toFixed(1) }}</strong></span>
            <span>Ср. тоннаж/день: <strong>{{ formatNumber(Math.round(shiftDrilldownStats.avgTonnage)) }} т</strong></span>
            <span>Ср. загрузка: <strong>{{ shiftDrilldownStats.avgLoad.toFixed(1) }} т</strong></span>
          </div>

          <div class="drilldown-table-wrapper">
            <table class="drilldown-table">
              <thead>
                <tr>
                  <th class="sortable" :class="drilldownSort.getClass('date')" @click="drilldownSort.toggle('date')">
                    Дата <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="drilldownSort.getClass('trips_count')" @click="drilldownSort.toggle('trips_count')">
                    Рейсов <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="drilldownSort.getClass('tonnage')" @click="drilldownSort.toggle('tonnage')">
                    Тоннаж <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="drilldownSort.getClass('avg_load')" @click="drilldownSort.toggle('avg_load')">
                    Ср. загрузка <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="drilldownSort.getClass('deviation')" @click="drilldownSort.toggle('deviation')" title="Отклонение тоннажа от среднего">
                    Откл. тоннажа <span class="sort-icon"></span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="d in sortedDrilldownData" :key="d.date">
                  <td>{{ new Date(d.date).toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric' }) }}</td>
                  <td>{{ d.trips_count }}</td>
                  <td>{{ formatNumber(Math.round(d.tonnage)) }} т</td>
                  <td>{{ d.avg_load.toFixed(1) }} т</td>
                  <td>
                    <span :class="d.deviation >= 0 ? 'deviation-up' : 'deviation-down'">
                      {{ d.deviation >= 0 ? '▲' : '▼' }}
                      {{ d.deviation.toFixed(1) }}%
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>

        <div v-else class="drilldown-empty">
          Нет данных для выбранной смены
        </div>
      </div>

      <!-- Pie Charts Row -->
      <div class="grid grid-2">
        <div class="card">
          <div class="card-header">
            <div class="card-title">Распределение рейсов</div>
            <button class="chart-export-btn" @click="exportChart(shiftsTripsPieRef, 'shifts-trips-pie')" title="Скачать PNG">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
              </svg>
            </button>
          </div>
          <v-chart ref="shiftsTripsPieRef" class="chart-pie" :option="shiftsTripsPieOption" autoresize />
        </div>
        <div class="card">
          <div class="card-header">
            <div class="card-title">Распределение тоннажа</div>
            <button class="chart-export-btn" @click="exportChart(shiftsTonnagePieRef, 'shifts-tonnage-pie')" title="Скачать PNG">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
              </svg>
            </button>
          </div>
          <v-chart ref="shiftsTonnagePieRef" class="chart-pie" :option="shiftsTonnagePieOption" autoresize />
        </div>
      </div>

      <!-- Efficiency Comparison Chart -->
      <div class="card">
        <div class="card-header">
          <div class="card-title">Сравнение эффективности смен</div>
          <button class="chart-export-btn" @click="exportChart(shiftsEfficiencyRef, 'shifts-efficiency')" title="Скачать PNG">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
          </button>
        </div>
        <v-chart ref="shiftsEfficiencyRef" class="chart-efficiency" :option="shiftsEfficiencyOption" autoresize />
      </div>

      <!-- Detail Table -->
      <div class="card">
        <div class="card-header">
          <div class="card-title">Детальная таблица</div>
          <ExportButtons
            v-if="sortedShifts.length"
            :data="sortedShifts"
            :columns="shiftsExportColumns"
            filename="shifts-comparison"
            sheetName="Смены"
          />
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="shiftsSort.getClass('label')" @click="shiftsSort.toggle('label')">
                  Смена <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('trips_count')" @click="shiftsSort.toggle('trips_count')">
                  Рейсов <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('trips_share_pct')" @click="shiftsSort.toggle('trips_share_pct')">
                  Доля <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('tonnage')" @click="shiftsSort.toggle('tonnage')">
                  Тоннаж <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('avg_load')" @click="shiftsSort.toggle('avg_load')">
                  Ср. загрузка <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('avg_gamma')" @click="shiftsSort.toggle('avg_gamma')">
                  γ <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('unique_drivers')" @click="shiftsSort.toggle('unique_drivers')">
                  Водителей <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('unique_vehicles')" @click="shiftsSort.toggle('unique_vehicles')">
                  ТС <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('trips_per_day')" @click="shiftsSort.toggle('trips_per_day')">
                  Рейсов/день <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="shiftsSort.getClass('tonnage_per_day')" @click="shiftsSort.toggle('tonnage_per_day')">
                  Тонн/день <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in sortedShifts" :key="s.shift">
                <td><strong>{{ s.label }}</strong></td>
                <td>{{ formatNumber(s.trips_count) }}</td>
                <td>{{ s.trips_share_pct }}%</td>
                <td>{{ formatNumber(Math.round(s.tonnage)) }} т</td>
                <td>{{ s.avg_load }} т</td>
                <td>{{ formatGamma(s.avg_gamma) }}</td>
                <td>{{ s.unique_drivers }}</td>
                <td>{{ s.unique_vehicles }}</td>
                <td>{{ s.trips_per_day.toFixed(1) }}</td>
                <td>{{ formatNumber(Math.round(s.tonnage_per_day)) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- Routes -->
    <template v-else-if="activeTab === 'routes' && routesData.length">
      <div class="metric-explanation">
        <strong>Анализ маршрутов</strong> — топ направлений по тоннажу с показателями эффективности.
      </div>
      <div class="card">
        <div class="card-header">
          <div class="card-title">Топ-15 маршрутов</div>
          <ExportButtons
            v-if="sortedRoutes.length"
            :data="sortedRoutes"
            :columns="routesExportColumns"
            filename="routes-analysis"
            sheetName="Маршруты"
          />
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="routesSort.getClass('origin_name')" @click="routesSort.toggle('origin_name')">
                  Откуда <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="routesSort.getClass('destination_name')" @click="routesSort.toggle('destination_name')">
                  Куда <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="routesSort.getClass('trips_count')" @click="routesSort.toggle('trips_count')">
                  Рейсов <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="routesSort.getClass('tonnage')" @click="routesSort.toggle('tonnage')">
                  Тоннаж <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="routesSort.getClass('tonnage_share_pct')" @click="routesSort.toggle('tonnage_share_pct')">
                  Доля <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="routesSort.getClass('avg_load')" @click="routesSort.toggle('avg_load')">
                  Ср. загрузка <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="routesSort.getClass('avg_gamma')" @click="routesSort.toggle('avg_gamma')">
                  γ <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, i) in sortedRoutes" :key="i">
                <td>{{ r.origin_name }}</td>
                <td>{{ r.destination_name }}</td>
                <td>{{ formatNumber(r.trips_count) }}</td>
                <td>{{ formatNumber(Math.round(r.tonnage)) }} т</td>
                <td>{{ r.tonnage_share_pct }}%</td>
                <td>{{ r.avg_load }} т</td>
                <td>{{ formatGamma(r.avg_gamma) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Loading Points Section -->
      <div class="section-divider"></div>

      <div class="metric-explanation" v-if="loadingPointsData">
        <strong>Эффективность точек погрузки</strong> — средняя загрузка по каждому экскаватору/точке и отклонение от общего среднего
        ({{ loadingPointsData.overall_avg_load.toFixed(2) }} т).
      </div>

      <div class="card" v-if="loadingPointsData && loadingPointsData.loading_points.length">
        <div class="card-header">
          <div class="card-title">Точки погрузки</div>
          <ExportButtons
            :data="sortedLoadingPoints"
            :columns="loadingPointsExportColumns"
            filename="loading-points"
            sheetName="Точки погрузки"
          />
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="loadingPointsSort.getClass('name')" @click="loadingPointsSort.toggle('name')">
                  Точка погрузки <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="loadingPointsSort.getClass('trips_count')" @click="loadingPointsSort.toggle('trips_count')">
                  Рейсов <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="loadingPointsSort.getClass('tonnage')" @click="loadingPointsSort.toggle('tonnage')">
                  Тоннаж <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="loadingPointsSort.getClass('avg_load')" @click="loadingPointsSort.toggle('avg_load')">
                  Ср. загрузка <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="loadingPointsSort.getClass('deviation_pct')" @click="loadingPointsSort.toggle('deviation_pct')">
                  Δ от среднего <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="loadingPointsSort.getClass('status')" @click="loadingPointsSort.toggle('status')">
                  Статус <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="lp in sortedLoadingPoints" :key="lp.origin_id">
                <td>{{ lp.name }}</td>
                <td>{{ formatNumber(lp.trips_count) }}</td>
                <td>{{ formatNumber(Math.round(lp.tonnage)) }} т</td>
                <td>{{ lp.avg_load.toFixed(2) }} т</td>
                <td :class="lp.deviation_pct < 0 ? 'text-danger' : lp.deviation_pct > 5 ? 'text-success' : ''">
                  {{ formatDeviation(lp.deviation_pct) }}
                </td>
                <td :class="getLoadingPointStatusClass(lp.status)">
                  {{ getLoadingPointStatusLabel(lp.status) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Cargo Loading Section -->
      <div class="section-divider"></div>

      <div class="metric-explanation">
        <strong>Загрузка по типу груза</strong> — разная плотность груза объясняет вариацию γ.
      </div>

      <div class="card" v-if="cargoLoadingData.length">
        <div class="card-header">
          <div class="card-title">Типы груза</div>
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th>Тип груза</th>
                <th>Рейсов</th>
                <th>Тоннаж</th>
                <th>Ср. загрузка</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="c in cargoLoadingData" :key="c.cargo_type_id">
                <td>{{ c.name }}</td>
                <td>{{ formatNumber(c.trips_count) }}</td>
                <td>{{ formatNumber(Math.round(c.tonnage)) }} т</td>
                <td>{{ c.avg_load.toFixed(2) }} т</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="note-block">
          Разные типы груза имеют разную плотность, что влияет на массу при одинаковом объёме загрузки.
        </div>
      </div>
    </template>

    <!-- Rating -->
    <template v-else-if="activeTab === 'rating' && ratingData">
      <div class="tab-controls">
        <label>Мин. раб. дней:</label>
        <select v-model.number="ratingMinWorkDays">
          <option :value="1">1+</option>
          <option :value="5">5+</option>
          <option :value="10">10+</option>
          <option :value="20">20+</option>
          <option :value="30">30+</option>
          <option :value="50">50+</option>
        </select>
        <span class="filter-info">Показано {{ ratingData.drivers.length }} водителей с ≥{{ ratingData.min_work_days_filter }} раб. дней</span>
      </div>
      <div class="metric-explanation">
        <strong>Рейтинг эффективности</strong> — композитный балл водителей.
        <code>{{ ratingData.formula }}</code>
      </div>
      <div class="grid grid-2">
        <div class="card">
          <div class="card-header">
            <div class="card-title">Топ-10 водителей</div>
            <button class="chart-export-btn" @click="exportChart(ratingBarRef, 'driver-rating-top10')" title="Скачать PNG">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
              </svg>
            </button>
          </div>
          <v-chart ref="ratingBarRef" class="chart-medium" :option="ratingBarOption" autoresize />
        </div>
        <div class="card">
          <div class="card-title">Призёры</div>
          <div class="podium">
            <div v-for="(d, i) in ratingData.drivers.slice(0, 3)" :key="d.driver_id" :class="'podium-' + (i + 1)">
              <div class="podium-rank">{{ i + 1 }}</div>
              <div class="podium-name">{{ d.full_name }}</div>
              <div class="podium-score">{{ d.score }}</div>
              <div class="podium-stats">
                γ: {{ formatGamma(d.avg_gamma) }} | {{ d.trips_per_day }} р/д | {{ formatNumber(Math.round(d.tonnage_per_day)) }} т/д
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="card">
        <div class="card-header">
          <div class="card-title">Полный рейтинг</div>
          <ExportButtons
            v-if="sortedRating.length"
            :data="sortedRating"
            :columns="ratingExportColumns"
            filename="driver-rating"
            sheetName="Рейтинг"
          />
        </div>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="ratingSort.getClass('rank')" @click="ratingSort.toggle('rank')">
                  # <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="ratingSort.getClass('full_name')" @click="ratingSort.toggle('full_name')">
                  Водитель <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="ratingSort.getClass('score')" @click="ratingSort.toggle('score')">
                  Балл <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="ratingSort.getClass('avg_gamma')" @click="ratingSort.toggle('avg_gamma')">
                  γ <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="ratingSort.getClass('trips_per_day')" @click="ratingSort.toggle('trips_per_day')">
                  Рейсов/день <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="ratingSort.getClass('tonnage_per_day')" @click="ratingSort.toggle('tonnage_per_day')">
                  Тоннаж/день <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="ratingSort.getClass('work_days')" @click="ratingSort.toggle('work_days')">
                  Раб. дней <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="d in sortedRating" :key="d.driver_id">
                <td><strong>{{ d.rank }}</strong></td>
                <td>{{ d.full_name }}</td>
                <td><strong>{{ d.score }}</strong></td>
                <td>{{ formatGamma(d.avg_gamma) }}</td>
                <td>{{ d.trips_per_day }}</td>
                <td>{{ formatNumber(Math.round(d.tonnage_per_day)) }} т</td>
                <td>{{ d.work_days }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- Sankey -->
    <template v-else-if="activeTab === 'sankey' && sankeyData">
      <div class="metric-explanation">
        <strong>Sankey-диаграмма грузопотоков</strong> — визуализация перемещения грузов между локациями.
        Толщина линии пропорциональна тоннажу. Источники отсортированы по убыванию тоннажа.
        Общий тоннаж: <strong>{{ formatNumber(Math.round(sankeyData.total_tonnage)) }} т</strong>
      </div>
      <div class="card">
        <div class="card-header">
          <div class="card-title">Грузопотоки (фильтр: > 100 т)</div>
          <button class="chart-export-btn" @click="exportChart(sankeyRef, 'cargo-flow-sankey')" title="Скачать PNG">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
          </button>
        </div>
        <v-chart ref="sankeyRef" class="chart-sankey" :option="sankeyOption" autoresize />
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
  flex-wrap: wrap;
}

.tab-controls select {
  padding: 8px 12px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: white;
}

.filter-info {
  font-size: 13px;
  color: var(--text-secondary);
  margin-left: auto;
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
  font-size: 12px;
}

.loading {
  text-align: center;
  padding: 40px;
  color: var(--text-secondary);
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
  margin: 0;
}

.chart-export-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
  background: #fff;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  cursor: pointer;
  color: var(--text-secondary);
  transition: all 0.2s;
}

.chart-export-btn:hover {
  background: var(--primary-color);
  border-color: var(--primary-color);
  color: #fff;
}

.chart-large {
  height: 500px;
}

.chart-medium {
  height: 350px;
}

.chart-sankey {
  height: 600px;
}

.status-ok { color: #22c55e; }
.status-warning { color: #eab308; }
.status-critical { color: #ef4444; }

.podium {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
}

.podium > div {
  padding: 16px;
  border-radius: 8px;
  text-align: center;
}

.podium-1 {
  background: linear-gradient(135deg, #fef3c7, #fcd34d);
  border: 2px solid #f59e0b;
}

.podium-2 {
  background: linear-gradient(135deg, #f3f4f6, #d1d5db);
  border: 2px solid #9ca3af;
}

.podium-3 {
  background: linear-gradient(135deg, #fed7aa, #fb923c);
  border: 2px solid #ea580c;
}

.podium-rank {
  font-size: 32px;
  font-weight: 700;
}

.podium-name {
  font-size: 18px;
  font-weight: 600;
  margin: 8px 0;
}

.podium-score {
  font-size: 24px;
  font-weight: 700;
  color: #1f2937;
}

.podium-stats {
  font-size: 12px;
  color: #6b7280;
  margin-top: 8px;
}

@media (max-width: 768px) {
  .tabs {
    flex-direction: column;
  }

  .tabs button {
    width: 100%;
  }

  .chart-large {
    height: 400px;
  }

  .chart-sankey {
    height: 400px;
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

/* Anomaly-related styles */
.grid-3 {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 20px;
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

.anomaly-filters {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.anomaly-filters select {
  padding: 8px 12px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: white;
  min-width: 150px;
}

.btn-reset {
  padding: 8px 12px;
  background: #fff;
  border: 1px solid #ef4444;
  color: #ef4444;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
}

.btn-reset:hover {
  background: #ef4444;
  color: #fff;
}

.results-count {
  font-size: 14px;
  font-weight: normal;
  color: var(--text-secondary);
  margin-left: 8px;
}

.empty-state {
  text-align: center;
  padding: 40px 20px;
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
}

.empty-message {
  color: var(--text-secondary);
  font-size: 14px;
}

.pagination {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border-color);
}

.pagination-left,
.pagination-center,
.pagination-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.pagination-left label {
  font-size: 13px;
  color: var(--text-secondary);
}

.per-page-select {
  padding: 6px 10px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  font-size: 13px;
  min-width: 70px;
}

.page-info {
  font-size: 14px;
  min-width: 80px;
  text-align: center;
}

.pagination button {
  padding: 6px 10px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: white;
  cursor: pointer;
  transition: all 0.2s;
}

.pagination button:hover:not(:disabled) {
  background: var(--bg-secondary);
  border-color: var(--primary-color);
}

.pagination button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.goto-input {
  width: 60px;
  padding: 6px 8px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  font-size: 13px;
  text-align: center;
}

.goto-input::-webkit-inner-spin-button,
.goto-input::-webkit-outer-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.goto-btn {
  padding: 6px 12px;
  background: var(--primary-color);
  color: #fff;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}

.goto-btn:hover {
  opacity: 0.9;
}

.total {
  font-size: 13px;
  color: var(--text-secondary);
}

@media (max-width: 768px) {
  .grid-3 {
    grid-template-columns: repeat(2, 1fr);
  }

  .stat-value {
    font-size: 22px;
  }

  .anomaly-filters {
    flex-direction: column;
  }

  .anomaly-filters select {
    width: 100%;
  }

  .pagination {
    flex-direction: column;
    align-items: stretch;
  }

  .pagination-left,
  .pagination-center,
  .pagination-right {
    justify-content: center;
  }

  .pagination-right {
    flex-wrap: wrap;
  }

  .total {
    flex-basis: 100%;
    text-align: center;
    margin-top: 4px;
  }
}

@media (max-width: 480px) {
  .grid-3 {
    grid-template-columns: 1fr;
  }
}

/* Shifts Tab Styles */
.shifts-kpi-row {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
  margin-bottom: 20px;
}

.shift-kpi-card {
  background: var(--card-bg);
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  transition: transform 0.2s, box-shadow 0.2s;
}

.shift-kpi-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
}

.shift-day {
  border-left: 4px solid #3b82f6;
  background: linear-gradient(135deg, #eff6ff 0%, #ffffff 100%);
}

.shift-night {
  border-left: 4px solid #8b5cf6;
  background: linear-gradient(135deg, #f5f3ff 0%, #ffffff 100%);
}

.shift-kpi-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border-color);
}

.shift-name {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
  flex-grow: 1;
}

.shift-share {
  font-size: 20px;
  font-weight: 700;
  color: var(--primary-color);
}

.shift-kpi-metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}

.shift-metric {
  text-align: center;
}

.shift-metric-value {
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
}

.shift-metric-label {
  font-size: 12px;
  color: var(--text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-top: 4px;
}

.shift-kpi-footer {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: var(--text-secondary);
  padding-top: 12px;
  border-top: 1px solid var(--border-color);
}

/* Clickable KPI cards */
.shift-kpi-card.clickable {
  cursor: pointer;
  user-select: none;
}

.shift-kpi-card.clickable:active {
  transform: scale(0.98);
}

.shift-kpi-card.selected {
  box-shadow: 0 4px 20px rgba(59, 130, 246, 0.3);
}

.shift-day.selected {
  border-color: #3b82f6;
}

.shift-night.selected {
  border-color: #8b5cf6;
}

.drilldown-indicator {
  font-size: 12px;
  color: var(--text-secondary);
  transition: transform 0.2s;
}

.drilldown-indicator.expanded {
  transform: rotate(180deg);
}

/* Drill-down panel */
.drilldown-panel {
  background: var(--card-bg);
  border-radius: 8px;
  margin-bottom: 20px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  transition: border-color 0.2s;
}

.drilldown-day {
  border-top: 3px solid #3b82f6;
}

.drilldown-night {
  border-top: 3px solid #8b5cf6;
}

.drilldown-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: var(--bg-secondary);
  border-bottom: 1px solid var(--border-color);
}

.drilldown-title {
  font-weight: 600;
  font-size: 14px;
}

.drilldown-close {
  background: none;
  border: none;
  font-size: 18px;
  cursor: pointer;
  color: var(--text-secondary);
  padding: 4px 8px;
  border-radius: 4px;
  transition: background 0.2s;
}

.drilldown-close:hover {
  background: var(--border-color);
  color: var(--text-primary);
}

.drilldown-loading {
  padding: 40px;
  text-align: center;
  color: var(--text-secondary);
}

.drilldown-empty {
  padding: 40px;
  text-align: center;
  color: var(--text-secondary);
}

.drilldown-stats {
  display: flex;
  gap: 24px;
  padding: 12px 16px;
  background: #f8fafc;
  border-bottom: 1px solid var(--border-color);
  font-size: 13px;
  color: var(--text-secondary);
  flex-wrap: wrap;
}

.drilldown-stats strong {
  color: var(--text-primary);
}

.drilldown-table-wrapper {
  max-height: 400px;
  overflow-y: auto;
}

.drilldown-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.drilldown-table th,
.drilldown-table td {
  padding: 10px 16px;
  text-align: left;
  border-bottom: 1px solid var(--border-color);
}

.drilldown-table th {
  background: var(--bg-secondary);
  font-weight: 600;
  position: sticky;
  top: 0;
  z-index: 1;
}

.drilldown-table th.sortable {
  cursor: pointer;
  user-select: none;
}

.drilldown-table th.sortable:hover {
  background: #e2e8f0;
}

.drilldown-table th .sort-icon::after {
  content: '⇅';
  margin-left: 4px;
  opacity: 0.3;
  font-size: 11px;
}

.drilldown-table th.sort-asc .sort-icon::after {
  content: '↑';
  opacity: 1;
}

.drilldown-table th.sort-desc .sort-icon::after {
  content: '↓';
  opacity: 1;
}

.drilldown-table tbody tr:hover {
  background: #f8fafc;
}

.deviation-up {
  color: #22c55e;
  font-weight: 500;
}

.deviation-down {
  color: #ef4444;
  font-weight: 500;
}

.chart-pie {
  height: 280px;
}

.chart-efficiency {
  height: 220px;
}

@media (max-width: 768px) {
  .shifts-kpi-row {
    grid-template-columns: 1fr;
  }

  .shift-kpi-metrics {
    grid-template-columns: repeat(3, 1fr);
  }

  .shift-metric-value {
    font-size: 18px;
  }

  .shift-kpi-footer {
    flex-wrap: wrap;
    gap: 8px;
    justify-content: center;
  }

  .chart-pie {
    height: 250px;
  }
}

/* Loading points styles */
.section-divider {
  height: 1px;
  background: var(--border);
  margin: 24px 0;
}

.text-danger {
  color: #e74c3c;
  font-weight: 500;
}

.text-success {
  color: #27ae60;
  font-weight: 500;
}

.status-critical {
  color: #e74c3c;
  font-weight: 500;
}

.status-warning {
  color: #f39c12;
  font-weight: 500;
}

.status-normal {
  color: var(--text-secondary);
}

.status-excellent {
  color: #27ae60;
  font-weight: 500;
}

.note-block {
  margin-top: 12px;
  padding: 12px 16px;
  background: var(--bg);
  border-left: 3px solid var(--primary);
  border-radius: 4px;
  font-size: 0.9rem;
  color: var(--text-secondary);
}
</style>
