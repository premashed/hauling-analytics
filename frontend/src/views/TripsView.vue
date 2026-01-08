<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { getTrips, getPeriod, getDrivers, getVehicles, exportTrips, type Trip } from '../services/api'
import ExportDialog from '../components/ExportDialog.vue'
import SearchableSelect from '../components/SearchableSelect.vue'
import InfoTooltip from '../components/InfoTooltip.vue'
import ErrorAlert from '../components/ErrorAlert.vue'
import EmptyState from '../components/EmptyState.vue'
import { getErrorMessage } from '../composables/useAsync'
import type { ExportColumn } from '../utils/export'

const loading = ref(true)
const error = ref<string | null>(null)
const noData = ref(false)
const trips = ref<Trip[]>([])
const pagination = ref({ total: 0, page: 1, pages: 0 })

const startDate = ref('')
const endDate = ref('')
const driverId = ref<number | undefined>()
const vehicleId = ref<number | undefined>()
const page = ref(1)
const perPage = ref(20)
const perPageOptions = [10, 20, 50, 100]
const goToPage = ref('')

// Sorting state
const sortKey = ref<string | null>(null)
const sortOrder = ref<'asc' | 'desc' | null>(null)

const drivers = ref<{ id: number; full_name: string }[]>([])
const vehicles = ref<{ id: number; reg_number: string }[]>([])

// Options for SearchableSelect
const driverOptions = computed(() =>
  drivers.value.map(d => ({ value: d.id, label: d.full_name }))
)
const vehicleOptions = computed(() =>
  vehicles.value.map(v => ({ value: v.id, label: v.reg_number }))
)

// Валидация дат
const dateError = computed(() => {
  if (startDate.value && endDate.value && startDate.value > endDate.value) {
    return 'Начальная дата не может быть позже конечной'
  }
  return null
})

const formatNumber = (n: number) => n.toLocaleString('ru-RU')

// Column mapping for API sort_by parameter
const columnToField: Record<string, string> = {
  trip_timestamp: 'trip_timestamp',
  driver: 'driver_id',
  vehicle: 'vehicle_id',
  origin: 'origin_id',
  destination: 'destination_id',
  net_weight: 'net_weight',
  gross_weight: 'gross_weight',
}

function toggleSort(key: string) {
  if (sortKey.value !== key) {
    sortKey.value = key
    sortOrder.value = 'asc'
  } else if (sortOrder.value === 'asc') {
    sortOrder.value = 'desc'
  } else if (sortOrder.value === 'desc') {
    sortKey.value = null
    sortOrder.value = null
  }
  page.value = 1
  loadTrips()
}

function getSortClass(key: string) {
  if (sortKey.value !== key) return ''
  return sortOrder.value === 'asc' ? 'sort-asc' : 'sort-desc'
}

async function loadTrips() {
  if (dateError.value) return

  loading.value = true
  error.value = null
  try {
    const res = await getTrips({
      start_date: startDate.value || undefined,
      end_date: endDate.value || undefined,
      driver_id: driverId.value,
      vehicle_id: vehicleId.value,
      page: page.value,
      per_page: perPage.value,
      sort_by: sortKey.value ? columnToField[sortKey.value] || sortKey.value : undefined,
      order: sortOrder.value || undefined,
    })
    trips.value = res.data.items
    pagination.value = res.data.pagination
  } catch (e) {
    error.value = getErrorMessage(e)
    console.error(e)
  } finally {
    loading.value = false
  }
}

function handleGoToPage() {
  const p = parseInt(goToPage.value)
  if (p >= 1 && p <= pagination.value.pages) {
    page.value = p
  }
  goToPage.value = ''
}

function resetFilters() {
  driverId.value = undefined
  vehicleId.value = undefined
  sortKey.value = null
  sortOrder.value = null
  page.value = 1
}

onMounted(async () => {
  try {
    const [periodRes, driversRes, vehiclesRes] = await Promise.all([
      getPeriod(),
      getDrivers(),
      getVehicles(),
    ])
    if (!periodRes.data.min_date || !periodRes.data.max_date) {
      noData.value = true
      loading.value = false
      return
    }
    startDate.value = periodRes.data.min_date
    endDate.value = periodRes.data.max_date
    drivers.value = driversRes.data.items
    vehicles.value = vehiclesRes.data.items
    await loadTrips()
  } catch (e) {
    error.value = getErrorMessage(e)
    loading.value = false
  }
})

watch([startDate, endDate, driverId, vehicleId], () => {
  page.value = 1
  loadTrips()
})

watch(perPage, () => {
  page.value = 1
  loadTrips()
})

watch(page, loadTrips)

function formatDate(iso: string) {
  return new Date(iso).toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

// Данные для экспорта (плоская структура)
const exportData = computed(() =>
  trips.value.map(t => ({
    trip_timestamp: t.trip_timestamp,
    driver: t.driver?.full_name || '',
    vehicle: t.vehicle?.reg_number || '',
    origin: t.origin?.name || '',
    destination: t.destination?.name || '',
    net_weight: t.net_weight,
    gross_weight: t.gross_weight,
    tare_weight: t.tare_weight,
  }))
)

// Колонки для экспорта
const exportColumns: ExportColumn[] = [
  { key: 'trip_timestamp', label: 'Дата/время', format: (v) => formatDate(v as string) },
  { key: 'driver', label: 'Водитель' },
  { key: 'vehicle', label: 'ТС' },
  { key: 'origin', label: 'Откуда' },
  { key: 'destination', label: 'Куда' },
  { key: 'net_weight', label: 'Нетто (т)' },
  { key: 'gross_weight', label: 'Брутто (т)' },
  { key: 'tare_weight', label: 'Тара (т)' },
]

// Export dialog
const showExportDialog = ref(false)

async function loadAllTripsForExport(): Promise<object[]> {
  const res = await exportTrips({
    start_date: startDate.value || undefined,
    end_date: endDate.value || undefined,
    driver_id: driverId.value,
    vehicle_id: vehicleId.value,
    sort_by: sortKey.value ? columnToField[sortKey.value] || sortKey.value : undefined,
    order: sortOrder.value || undefined,
    limit: pagination.value.total,
  })
  return res.data.items.map(t => ({
    trip_timestamp: t.trip_timestamp,
    driver: t.driver || '',
    vehicle: t.vehicle || '',
    origin: t.origin || '',
    destination: t.destination || '',
    net_weight: t.net_weight,
    gross_weight: t.gross_weight,
    tare_weight: t.tare_weight,
  }))
}
</script>

<template>
  <div>
    <div class="page-header">
      <h2>Рейсы</h2>
      <button
        v-if="!loading && trips.length"
        class="btn-export-open"
        @click="showExportDialog = true"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
          <polyline points="7 10 12 15 17 10"/>
          <line x1="12" y1="15" x2="12" y2="3"/>
        </svg>
        Экспорт
      </button>
    </div>

    <ExportDialog
      :visible="showExportDialog"
      :current-page-data="exportData"
      :current-page-count="trips.length"
      :total-count="pagination.total"
      :columns="exportColumns"
      filename="trips"
      sheet-name="Рейсы"
      :load-all-data="loadAllTripsForExport"
      @close="showExportDialog = false"
    />

    <div class="filters">
      <input type="date" v-model="startDate" :class="{ 'input-error': dateError }" />
      <input type="date" v-model="endDate" :class="{ 'input-error': dateError }" />
      <SearchableSelect
        v-model="driverId"
        :options="driverOptions"
        placeholder="Поиск водителя..."
        all-label="Все водители"
      />
      <SearchableSelect
        v-model="vehicleId"
        :options="vehicleOptions"
        placeholder="Поиск ТС..."
        all-label="Все ТС"
      />
      <button class="btn-reset" @click="resetFilters" v-if="driverId || vehicleId || sortKey">
        ✕ Сбросить
      </button>
    </div>

    <div v-if="dateError" class="date-error">{{ dateError }}</div>

    <div v-if="noData" class="no-data">
      <p>В базе данных нет рейсов.</p>
      <p>Выполните импорт данных для начала работы.</p>
    </div>

    <ErrorAlert
      v-if="error && !noData"
      :message="error"
      @retry="loadTrips"
      @dismiss="error = null"
    />

    <div class="card" v-if="!noData">
      <div v-if="loading" class="loading">Загрузка...</div>
      <EmptyState
        v-else-if="!trips.length"
        message="Рейсы не найдены"
        icon="🚚"
      />
      <template v-else>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th class="sortable" :class="getSortClass('trip_timestamp')" @click="toggleSort('trip_timestamp')">
                  Дата/время <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="getSortClass('driver')" @click="toggleSort('driver')">
                  Водитель <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="getSortClass('vehicle')" @click="toggleSort('vehicle')">
                  ТС <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="getSortClass('origin')" @click="toggleSort('origin')">
                  Откуда <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="getSortClass('destination')" @click="toggleSort('destination')">
                  Куда <span class="sort-icon"></span>
                </th>
                <th class="sortable" :class="getSortClass('net_weight')" @click="toggleSort('net_weight')">
                  Нетто, т
                  <InfoTooltip text="Чистая масса груза без учёта веса тары (пустого ТС)" formula="Нетто = Брутто − Тара" />
                  <span class="sort-icon"></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="t in trips" :key="t.id">
                <td>{{ formatDate(t.trip_timestamp) }}</td>
                <td>{{ t.driver?.full_name || '—' }}</td>
                <td>{{ t.vehicle?.reg_number || '—' }}</td>
                <td>{{ t.origin?.name || '—' }}</td>
                <td>{{ t.destination?.name || '—' }}</td>
                <td>{{ formatNumber(t.net_weight) }} т</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="pagination">
          <div class="pagination-left">
            <label>Показывать:</label>
            <select v-model="perPage" class="per-page-select">
              <option v-for="opt in perPageOptions" :key="opt" :value="opt">{{ opt }}</option>
            </select>
          </div>

          <div class="pagination-center">
            <button :disabled="page <= 1" @click="page = 1" title="В начало">⇤</button>
            <button :disabled="page <= 1" @click="page--" title="Назад">←</button>
            <span class="page-info">{{ page }} / {{ pagination.pages }}</span>
            <button :disabled="page >= pagination.pages" @click="page++" title="Вперёд">→</button>
            <button :disabled="page >= pagination.pages" @click="page = pagination.pages" title="В конец">⇥</button>
          </div>

          <div class="pagination-right">
            <input
              type="number"
              v-model="goToPage"
              :min="1"
              :max="pagination.pages"
              placeholder="№"
              class="goto-input"
              @keyup.enter="handleGoToPage"
            />
            <button @click="handleGoToPage" class="goto-btn">Перейти</button>
            <span class="total">Всего: {{ pagination.total.toLocaleString('ru-RU') }}</span>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  flex-wrap: wrap;
  gap: 12px;
}

.page-header h2 {
  margin: 0;
}

.btn-export-open {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: var(--primary);
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.2s;
}

.btn-export-open:hover {
  opacity: 0.9;
}

.btn-export-open svg {
  flex-shrink: 0;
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

.btn-reset {
  padding: 8px 12px;
  background: #fff;
  border: 1px solid var(--error);
  color: var(--error);
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
}

.btn-reset:hover {
  background: var(--error);
  color: #fff;
}

.pagination {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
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
  border: 1px solid var(--border);
  border-radius: 4px;
  font-size: 13px;
  min-width: 70px;
}

.page-info {
  font-size: 14px;
  min-width: 80px;
  text-align: center;
}

.goto-input {
  width: 60px;
  padding: 6px 8px;
  border: 1px solid var(--border);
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
  background: var(--primary);
  color: #fff;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}

.goto-btn:hover {
  opacity: 0.9;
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

@media (max-width: 768px) {
  h2 { margin-bottom: 16px; }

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
</style>
