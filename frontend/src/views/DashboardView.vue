<script setup lang="ts">
import { ref, onMounted, watch, computed } from 'vue'
import StatCard from '../components/StatCard.vue'
import LineChart from '../components/LineChart.vue'
import BarChart from '../components/BarChart.vue'
import InfoTooltip from '../components/InfoTooltip.vue'
import ErrorAlert from '../components/ErrorAlert.vue'
import { createSortHandler, sortData } from '../composables/useSort'
import { getErrorMessage } from '../composables/useAsync'
import {
  getPeriod,
  getSummary,
  getDriverStats,
  getVehicleStats,
  getTimeSeries,
  getDistribution,
  type Summary,
  type DriverStats,
  type VehicleStats,
  type TimeSeriesPoint,
  type DistributionItem,
} from '../services/api'

const loading = ref(true)
const error = ref<string | null>(null)
const startDate = ref('')
const endDate = ref('')
const noData = ref(false)

const summary = ref<Summary['metrics'] | null>(null)
const topDrivers = ref<DriverStats[]>([])
const topVehicles = ref<VehicleStats[]>([])
const timeSeriesTrips = ref<TimeSeriesPoint[]>([])
const timeSeriesTonnage = ref<TimeSeriesPoint[]>([])
const hourDistribution = ref<DistributionItem[]>([])

const formatNumber = (n: number) => n.toLocaleString('ru-RU')

// Sorting for tables (using composable)
const driversSort = createSortHandler()
const vehiclesSort = createSortHandler()

const sortedDrivers = computed(() => sortData(topDrivers.value, driversSort.sortKey.value, driversSort.sortOrder.value))
const sortedVehicles = computed(() => sortData(topVehicles.value, vehiclesSort.sortKey.value, vehiclesSort.sortOrder.value))

// Валидация дат
const dateError = computed(() => {
  if (startDate.value && endDate.value && startDate.value > endDate.value) {
    return 'Начальная дата не может быть позже конечной'
  }
  return null
})

async function loadData() {
  if (dateError.value) return

  loading.value = true
  error.value = null
  try {
    const [summaryRes, driversRes, vehiclesRes, tripsTimeRes, tonnageTimeRes, hourRes] = await Promise.all([
      getSummary(startDate.value, endDate.value),
      getDriverStats(startDate.value, endDate.value, 5),
      getVehicleStats(startDate.value, endDate.value, 5),
      getTimeSeries(startDate.value, endDate.value, 'day', 'trips'),
      getTimeSeries(startDate.value, endDate.value, 'day', 'tonnage'),
      getDistribution(startDate.value, endDate.value, 'hour', 'trips'),
    ])

    summary.value = summaryRes.data.metrics
    topDrivers.value = driversRes.data.items
    topVehicles.value = vehiclesRes.data.items
    timeSeriesTrips.value = tripsTimeRes.data.data
    timeSeriesTonnage.value = tonnageTimeRes.data.data
    hourDistribution.value = hourRes.data.data
  } catch (e) {
    error.value = getErrorMessage(e)
    console.error('Error loading data:', e)
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    const periodRes = await getPeriod()
    if (!periodRes.data.min_date || !periodRes.data.max_date) {
      noData.value = true
      loading.value = false
      return
    }
    startDate.value = periodRes.data.min_date
    endDate.value = periodRes.data.max_date
    await loadData()
  } catch (e) {
    error.value = getErrorMessage(e)
    loading.value = false
  }
})

watch([startDate, endDate], () => {
  if (startDate.value && endDate.value && !dateError.value) {
    loadData()
  }
})

// Driver drill-down state
const selectedDriverId = ref<number | null>(null)
const driverDrilldownLoading = ref(false)
const driverDrilldownData = ref<TimeSeriesPoint[]>([])

async function toggleDriverDrilldown(driverId: number) {
  if (selectedDriverId.value === driverId) {
    selectedDriverId.value = null
    driverDrilldownData.value = []
    return
  }

  const wasOpen = selectedDriverId.value !== null
  selectedDriverId.value = driverId

  if (!wasOpen) {
    driverDrilldownLoading.value = true
  }

  try {
    const res = await getTimeSeries(startDate.value, endDate.value, 'day', 'tonnage', driverId)
    driverDrilldownData.value = res.data.data.filter(d => d.value > 0)
  } catch (e) {
    console.error('Error loading driver drill-down:', e)
    driverDrilldownData.value = []
  } finally {
    driverDrilldownLoading.value = false
  }
}

// Vehicle drill-down state
const selectedVehicleId = ref<number | null>(null)
const vehicleDrilldownLoading = ref(false)
const vehicleDrilldownData = ref<TimeSeriesPoint[]>([])

async function toggleVehicleDrilldown(vehicleId: number) {
  if (selectedVehicleId.value === vehicleId) {
    selectedVehicleId.value = null
    vehicleDrilldownData.value = []
    return
  }

  const wasOpen = selectedVehicleId.value !== null
  selectedVehicleId.value = vehicleId

  if (!wasOpen) {
    vehicleDrilldownLoading.value = true
  }

  try {
    const res = await getTimeSeries(startDate.value, endDate.value, 'day', 'tonnage', undefined, vehicleId)
    vehicleDrilldownData.value = res.data.data.filter(d => d.value > 0)
  } catch (e) {
    console.error('Error loading vehicle drill-down:', e)
    vehicleDrilldownData.value = []
  } finally {
    vehicleDrilldownLoading.value = false
  }
}

// Drill-down statistics
const driverDrilldownStats = computed(() => {
  if (!driverDrilldownData.value.length) return null
  const data = driverDrilldownData.value
  const totalTonnage = data.reduce((s, d) => s + d.value, 0)
  const totalTrips = data.reduce((s, d) => s + d.trips_count, 0)
  const avgTonnagePerDay = totalTonnage / data.length
  return { workDays: data.length, totalTonnage, totalTrips, avgTonnagePerDay }
})

const vehicleDrilldownStats = computed(() => {
  if (!vehicleDrilldownData.value.length) return null
  const data = vehicleDrilldownData.value
  const totalTonnage = data.reduce((s, d) => s + d.value, 0)
  const totalTrips = data.reduce((s, d) => s + d.trips_count, 0)
  const avgTonnagePerDay = totalTonnage / data.length
  return { workDays: data.length, totalTonnage, totalTrips, avgTonnagePerDay }
})

// Get selected driver/vehicle name
const selectedDriverName = computed(() => {
  if (!selectedDriverId.value) return ''
  const driver = topDrivers.value.find(d => d.driver_id === selectedDriverId.value)
  return driver?.full_name || ''
})

const selectedVehicleName = computed(() => {
  if (!selectedVehicleId.value) return ''
  const vehicle = topVehicles.value.find(v => v.vehicle_id === selectedVehicleId.value)
  return vehicle?.reg_number || ''
})

// Day drill-down state
const selectedDay = ref<string | null>(null)
const dayDrilldownLoading = ref(false)
const dayDrilldownSummary = ref<Summary['metrics'] | null>(null)
const dayTopDrivers = ref<DriverStats[]>([])
const dayTopVehicles = ref<VehicleStats[]>([])

async function handleDayClick(period: string) {
  // Toggle if same day clicked
  if (selectedDay.value === period) {
    selectedDay.value = null
    dayDrilldownSummary.value = null
    dayTopDrivers.value = []
    dayTopVehicles.value = []
    return
  }

  // Check if panel was already open (switching days)
  const wasOpen = selectedDay.value !== null
  selectedDay.value = period

  // Only show loading if panel wasn't open (to avoid flicker)
  if (!wasOpen) {
    dayDrilldownLoading.value = true
  }

  try {
    const [summaryRes, driversRes, vehiclesRes] = await Promise.all([
      getSummary(period, period),
      getDriverStats(period, period, 5),
      getVehicleStats(period, period, 5),
    ])
    dayDrilldownSummary.value = summaryRes.data.metrics
    dayTopDrivers.value = driversRes.data.items
    dayTopVehicles.value = vehiclesRes.data.items
  } catch (e) {
    console.error('Error loading day drill-down:', e)
    dayDrilldownSummary.value = null
    dayTopDrivers.value = []
    dayTopVehicles.value = []
  } finally {
    dayDrilldownLoading.value = false
  }
}

const formattedSelectedDay = computed(() => {
  if (!selectedDay.value) return ''
  return new Date(selectedDay.value).toLocaleDateString('ru-RU', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
})
</script>

<template>
  <div>
    <div class="page-header">
      <h2>Дашборд</h2>
      <div class="filters">
        <input type="date" v-model="startDate" :class="{ 'input-error': dateError }" />
        <input type="date" v-model="endDate" :class="{ 'input-error': dateError }" />
      </div>
    </div>

    <div v-if="dateError" class="date-error">{{ dateError }}</div>

    <ErrorAlert
      v-if="error"
      :message="error"
      @retry="loadData"
      @dismiss="error = null"
    />

    <div v-if="loading" class="loading">Загрузка...</div>

    <div v-else-if="noData" class="no-data">
      <p>В базе данных нет рейсов.</p>
      <p>Выполните импорт данных для начала работы.</p>
    </div>

    <template v-else-if="summary">
      <!-- KPI Cards -->
      <div class="grid grid-4">
        <StatCard
          :value="formatNumber(summary.total_trips)"
          :subtitle="`${summary.avg_trips_per_day} рейсов/день`"
        >
          <template #title>
            Всего рейсов
            <InfoTooltip text="Количество выполненных рейсов (поездок с грузом) за период" />
          </template>
        </StatCard>
        <StatCard
          :value="`${formatNumber(Math.round(summary.total_tonnage))} т`"
          :subtitle="`${formatNumber(Math.round(summary.avg_tonnage_per_day))} т/день`"
        >
          <template #title>
            Общий тоннаж
            <InfoTooltip text="Суммарная масса перевезённого груза (нетто) в тоннах" />
          </template>
        </StatCard>
        <StatCard
          :value="summary.unique_drivers"
          :subtitle="`${summary.work_days} рабочих дней`"
        >
          <template #title>
            Водителей
            <InfoTooltip text="Количество уникальных водителей, выполнивших хотя бы один рейс" />
          </template>
        </StatCard>
        <StatCard
          :value="`${summary.avg_load_per_trip} т`"
          subtitle="на рейс"
        >
          <template #title>
            Средняя загрузка
            <InfoTooltip
              text="Средняя масса груза на один рейс"
              formula="Σ нетто / кол-во рейсов"
            />
          </template>
        </StatCard>
      </div>

      <!-- Charts Row 1: Time Series -->
      <div class="grid grid-2">
        <LineChart
          :data="timeSeriesTrips"
          title="Динамика рейсов по дням"
          yAxisName="рейсов"
          clickable
          @point-click="handleDayClick"
        />
        <LineChart
          :data="timeSeriesTonnage"
          title="Динамика тоннажа по дням"
          yAxisName="тонн"
          clickable
          @point-click="handleDayClick"
        />
      </div>

      <!-- Day Drill-down Panel -->
      <div v-if="selectedDay" class="day-drilldown-panel">
        <div class="drilldown-header">
          <span class="drilldown-title">{{ formattedSelectedDay }}</span>
          <button class="drilldown-close" @click="selectedDay = null">✕</button>
        </div>

        <div v-if="dayDrilldownLoading" class="drilldown-loading">Загрузка...</div>

        <template v-else-if="dayDrilldownSummary">
          <div class="day-summary">
            <div class="day-stat">
              <span class="day-stat-value">{{ dayDrilldownSummary.total_trips }}</span>
              <span class="day-stat-label">рейсов</span>
            </div>
            <div class="day-stat">
              <span class="day-stat-value">{{ formatNumber(Math.round(dayDrilldownSummary.total_tonnage)) }} т</span>
              <span class="day-stat-label">тоннаж</span>
            </div>
            <div class="day-stat">
              <span class="day-stat-value">{{ dayDrilldownSummary.unique_drivers }}</span>
              <span class="day-stat-label">водителей</span>
            </div>
            <div class="day-stat">
              <span class="day-stat-value">{{ dayDrilldownSummary.unique_vehicles }}</span>
              <span class="day-stat-label">ТС</span>
            </div>
            <div class="day-stat">
              <span class="day-stat-value">{{ dayDrilldownSummary.avg_load_per_trip }} т</span>
              <span class="day-stat-label">ср. загрузка</span>
            </div>
          </div>

          <div class="day-tables" v-if="dayTopDrivers.length || dayTopVehicles.length">
            <div class="day-table-block" v-if="dayTopDrivers.length">
              <div class="day-table-title">Топ водителей за день</div>
              <table class="day-table">
                <tbody>
                  <tr v-for="d in dayTopDrivers" :key="d.driver_id">
                    <td>{{ d.full_name }}</td>
                    <td class="text-right">{{ d.total_trips }} рейсов</td>
                    <td class="text-right">{{ formatNumber(Math.round(d.total_tonnage)) }} т</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="day-table-block" v-if="dayTopVehicles.length">
              <div class="day-table-title">Топ ТС за день</div>
              <table class="day-table">
                <tbody>
                  <tr v-for="v in dayTopVehicles" :key="v.vehicle_id">
                    <td>{{ v.reg_number }}</td>
                    <td class="text-right">{{ v.total_trips }} рейсов</td>
                    <td class="text-right">{{ formatNumber(Math.round(v.total_tonnage)) }} т</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>

        <div v-else class="drilldown-empty">Нет данных за этот день</div>
      </div>

      <!-- Charts Row 2: Distribution -->
      <BarChart
        :data="hourDistribution"
        title="Распределение рейсов по часам"
        class="chart-full-width"
      />

      <!-- Tables Row -->
      <div class="grid grid-2">
        <!-- Drivers Table -->
        <div class="card">
          <div class="card-title">Топ-5 водителей по тоннажу</div>
          <div class="card-subtitle">Кликните для статистики</div>
          <div class="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th class="sortable" :class="driversSort.getClass('full_name')" @click="driversSort.toggle('full_name')">
                    Водитель <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="driversSort.getClass('total_tonnage')" @click="driversSort.toggle('total_tonnage')">
                    Тоннаж <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="driversSort.getClass('total_trips')" @click="driversSort.toggle('total_trips')">
                    Рейсов <span class="sort-icon"></span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="d in sortedDrivers"
                  :key="d.driver_id"
                  class="clickable-row"
                  :class="{ 'row-selected': selectedDriverId === d.driver_id }"
                  @click="toggleDriverDrilldown(d.driver_id)"
                >
                  <td>{{ d.full_name }}</td>
                  <td>{{ formatNumber(Math.round(d.total_tonnage)) }} т</td>
                  <td>{{ d.total_trips }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Driver Drill-down Panel -->
          <div v-if="selectedDriverId" class="drilldown-panel">
            <div class="drilldown-header">
              <span class="drilldown-title">{{ selectedDriverName }}</span>
              <button class="drilldown-close" @click="selectedDriverId = null; driverDrilldownData = []">✕</button>
            </div>

            <div v-if="driverDrilldownLoading" class="drilldown-loading">Загрузка...</div>

            <div v-else-if="driverDrilldownStats" class="drilldown-stats">
              <span>Рабочих дней: <strong>{{ driverDrilldownStats.workDays }}</strong></span>
              <span>Всего рейсов: <strong>{{ driverDrilldownStats.totalTrips }}</strong></span>
              <span>Ср. тоннаж/день: <strong>{{ formatNumber(Math.round(driverDrilldownStats.avgTonnagePerDay)) }} т</strong></span>
            </div>

            <div v-else class="drilldown-empty">Нет данных</div>
          </div>
        </div>

        <!-- Vehicles Table -->
        <div class="card">
          <div class="card-title">Топ-5 ТС по тоннажу</div>
          <div class="card-subtitle">Кликните для статистики</div>
          <div class="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th class="sortable" :class="vehiclesSort.getClass('reg_number')" @click="vehiclesSort.toggle('reg_number')">
                    Госномер <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="vehiclesSort.getClass('total_tonnage')" @click="vehiclesSort.toggle('total_tonnage')">
                    Тоннаж <span class="sort-icon"></span>
                  </th>
                  <th class="sortable" :class="vehiclesSort.getClass('total_trips')" @click="vehiclesSort.toggle('total_trips')">
                    Рейсов <span class="sort-icon"></span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="v in sortedVehicles"
                  :key="v.vehicle_id"
                  class="clickable-row"
                  :class="{ 'row-selected': selectedVehicleId === v.vehicle_id }"
                  @click="toggleVehicleDrilldown(v.vehicle_id)"
                >
                  <td>{{ v.reg_number }}</td>
                  <td>{{ formatNumber(Math.round(v.total_tonnage)) }} т</td>
                  <td>{{ v.total_trips }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Vehicle Drill-down Panel -->
          <div v-if="selectedVehicleId" class="drilldown-panel">
            <div class="drilldown-header">
              <span class="drilldown-title">{{ selectedVehicleName }}</span>
              <button class="drilldown-close" @click="selectedVehicleId = null; vehicleDrilldownData = []">✕</button>
            </div>

            <div v-if="vehicleDrilldownLoading" class="drilldown-loading">Загрузка...</div>

            <div v-else-if="vehicleDrilldownStats" class="drilldown-stats">
              <span>Рабочих дней: <strong>{{ vehicleDrilldownStats.workDays }}</strong></span>
              <span>Всего рейсов: <strong>{{ vehicleDrilldownStats.totalTrips }}</strong></span>
              <span>Ср. тоннаж/день: <strong>{{ formatNumber(Math.round(vehicleDrilldownStats.avgTonnagePerDay)) }} т</strong></span>
            </div>

            <div v-else class="drilldown-empty">Нет данных</div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.page-header h2 {
  font-size: 24px;
}

.loading {
  text-align: center;
  padding: 40px;
  color: var(--text-secondary);
}

.date-error {
  background: #fef2f2;
  color: #dc2626;
  padding: 10px 16px;
  border-radius: 4px;
  margin-bottom: 16px;
  font-size: 14px;
}

.input-error {
  border-color: #dc2626 !important;
  background: #fef2f2 !important;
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

.chart-full-width {
  margin-bottom: 20px;
}

.card-subtitle {
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: -8px;
  margin-bottom: 12px;
}

/* Clickable rows */
.clickable-row {
  cursor: pointer;
  transition: background-color 0.15s;
}

.clickable-row:hover {
  background-color: rgba(59, 130, 246, 0.08);
}

.row-selected {
  background-color: rgba(59, 130, 246, 0.12) !important;
}

/* Drill-down panel */
.drilldown-panel {
  margin-top: 16px;
  padding: 16px;
  background: #f8fafc;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
}

.drilldown-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.drilldown-title {
  font-weight: 600;
  font-size: 14px;
  color: var(--text-primary);
}

.drilldown-close {
  background: none;
  border: none;
  font-size: 18px;
  cursor: pointer;
  color: var(--text-secondary);
  padding: 4px 8px;
  border-radius: 4px;
}

.drilldown-close:hover {
  background: #e2e8f0;
}

.drilldown-loading {
  text-align: center;
  padding: 20px;
  color: var(--text-secondary);
  font-size: 14px;
}

.drilldown-stats {
  display: flex;
  gap: 20px;
  flex-wrap: wrap;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--text-secondary);
}

.drilldown-stats strong {
  color: var(--text-primary);
}

.drilldown-empty {
  text-align: center;
  padding: 20px;
  color: var(--text-secondary);
  font-size: 14px;
}

/* Day drill-down panel */
.day-drilldown-panel {
  background: var(--card-bg);
  border-radius: 8px;
  padding: 20px;
  margin-bottom: 20px;
  border: 1px solid var(--border);
}

.day-summary {
  display: flex;
  gap: 24px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}

.day-stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.day-stat-value {
  font-size: 24px;
  font-weight: 600;
  color: var(--text-primary);
}

.day-stat-label {
  font-size: 12px;
  color: var(--text-secondary);
}

.day-tables {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 20px;
}

@media (max-width: 768px) {
  .day-tables {
    grid-template-columns: 1fr;
  }
}

.day-table-block {
  background: #f8fafc;
  border-radius: 6px;
  padding: 12px;
}

.day-table-title {
  font-weight: 500;
  font-size: 13px;
  margin-bottom: 8px;
  color: var(--text-secondary);
}

.day-table {
  width: 100%;
  font-size: 13px;
}

.day-table td {
  padding: 6px 8px;
  border-bottom: 1px solid #e2e8f0;
}

.day-table tr:last-child td {
  border-bottom: none;
}

.text-right {
  text-align: right;
}
</style>
