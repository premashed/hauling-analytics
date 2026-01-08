<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { getPeriod, getDriverStats, type DriverStats } from '../services/api'
import ExportButtons from '../components/ExportButtons.vue'
import InfoTooltip from '../components/InfoTooltip.vue'
import ErrorAlert from '../components/ErrorAlert.vue'
import EmptyState from '../components/EmptyState.vue'
import { useSort } from '../composables/useSort'
import { getErrorMessage } from '../composables/useAsync'
import type { ExportColumn } from '../utils/export'

const loading = ref(true)
const error = ref<string | null>(null)
const noData = ref(false)
const drivers = ref<DriverStats[]>([])
const startDate = ref('')
const endDate = ref('')
const searchQuery = ref('')

// Валидация дат
const dateError = computed(() => {
  if (startDate.value && endDate.value && startDate.value > endDate.value) {
    return 'Начальная дата не может быть позже конечной'
  }
  return null
})

// Фильтрованные данные перед сортировкой
const filteredData = computed(() => {
  if (!searchQuery.value.trim()) return drivers.value
  const query = searchQuery.value.toLowerCase().trim()
  return drivers.value.filter(d => d.full_name.toLowerCase().includes(query))
})

// Сортировка через composable
const { sortKey, toggle: toggleSort, getClass: getSortClass, reset: resetSort, sorted: filteredDrivers } = useSort(filteredData)

function resetFilters() {
  searchQuery.value = ''
  resetSort()
}

async function loadDrivers() {
  if (dateError.value) return

  loading.value = true
  error.value = null
  try {
    const res = await getDriverStats(startDate.value, endDate.value, 100)
    drivers.value = res.data.items
  } catch (e) {
    error.value = getErrorMessage(e)
    console.error(e)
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
    await loadDrivers()
  } catch (e) {
    error.value = getErrorMessage(e)
    loading.value = false
  }
})

watch([startDate, endDate], () => {
  if (!dateError.value) loadDrivers()
})

// Итоговые значения
const totals = computed(() => ({
  tonnage: filteredDrivers.value.reduce((sum, d) => sum + d.total_tonnage, 0),
  trips: filteredDrivers.value.reduce((sum, d) => sum + d.total_trips, 0),
  count: filteredDrivers.value.length,
}))

// Колонки для экспорта
const exportColumns: ExportColumn[] = [
  { key: 'full_name', label: 'ФИО' },
  { key: 'total_tonnage', label: 'Тоннаж (т)', format: (v) => Math.round(v as number) },
  { key: 'total_trips', label: 'Рейсов' },
  { key: 'avg_load', label: 'Ср. загрузка (т)', format: (v) => (v as number).toFixed(1) },
  { key: 'work_days', label: 'Раб. дней' },
  { key: 'avg_trips_per_day', label: 'Рейсов/день', format: (v) => (v as number).toFixed(1) },
]
</script>

<template>
  <div>
    <div class="page-header">
      <h2>Водители</h2>
      <ExportButtons
        v-if="!loading && filteredDrivers.length"
        :data="filteredDrivers"
        :columns="exportColumns"
        filename="drivers"
        sheetName="Водители"
      />
    </div>

    <div class="filters">
      <input type="date" v-model="startDate" :class="{ 'input-error': dateError }" />
      <input type="date" v-model="endDate" :class="{ 'input-error': dateError }" />
      <input
        type="text"
        v-model="searchQuery"
        placeholder="Поиск по ФИО..."
        class="search-input"
      />
      <button
        class="btn-reset"
        @click="resetFilters"
        v-if="searchQuery || sortKey"
      >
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
      @retry="loadDrivers"
      @dismiss="error = null"
    />

    <div class="card" v-if="!noData">
      <div v-if="loading" class="loading">Загрузка...</div>
      <EmptyState
        v-else-if="!filteredDrivers.length"
        :message="searchQuery ? 'Водители не найдены' : 'Нет данных за выбранный период'"
        icon="👤"
      />
      <div v-else class="table-wrapper">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th class="sortable" :class="getSortClass('full_name')" @click="toggleSort('full_name')">
                ФИО <span class="sort-icon"></span>
              </th>
              <th class="sortable" :class="getSortClass('total_tonnage')" @click="toggleSort('total_tonnage')">
                Тоннаж <span class="sort-icon"></span>
              </th>
              <th class="sortable" :class="getSortClass('total_trips')" @click="toggleSort('total_trips')">
                Рейсов <span class="sort-icon"></span>
              </th>
              <th class="sortable" :class="getSortClass('avg_load')" @click="toggleSort('avg_load')">
                Ср. загрузка
                <InfoTooltip text="Средняя масса груза на один рейс" formula="Σ нетто / кол-во рейсов" />
                <span class="sort-icon"></span>
              </th>
              <th class="sortable" :class="getSortClass('work_days')" @click="toggleSort('work_days')">
                Раб. дней
                <InfoTooltip text="Количество дней, когда водитель выполнил хотя бы один рейс" />
                <span class="sort-icon"></span>
              </th>
              <th class="sortable" :class="getSortClass('avg_trips_per_day')" @click="toggleSort('avg_trips_per_day')">
                Рейсов/день
                <InfoTooltip text="Среднее количество рейсов за рабочий день" formula="Всего рейсов / раб. дней" />
                <span class="sort-icon"></span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(d, i) in filteredDrivers" :key="d.driver_id">
              <td>{{ i + 1 }}</td>
              <td>{{ d.full_name }}</td>
              <td>{{ Math.round(d.total_tonnage).toLocaleString('ru-RU') }} т</td>
              <td>{{ d.total_trips }}</td>
              <td>{{ d.avg_load.toFixed(1) }} т</td>
              <td>{{ d.work_days }}</td>
              <td>{{ d.avg_trips_per_day.toFixed(1) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="totals-row">
              <td colspan="2"><strong>Итого: {{ totals.count }} водителей</strong></td>
              <td><strong>{{ Math.round(totals.tonnage).toLocaleString('ru-RU') }} т</strong></td>
              <td><strong>{{ totals.trips.toLocaleString('ru-RU') }}</strong></td>
              <td colspan="3"></td>
            </tr>
          </tfoot>
        </table>
      </div>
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

.search-input {
  min-width: 180px;
}

.totals-row {
  background: var(--bg);
  font-weight: 500;
}

.totals-row td {
  border-top: 2px solid var(--border);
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

@media (max-width: 768px) {
  h2 { margin-bottom: 16px; }

  .search-input {
    flex: 1 1 100%;
  }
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
</style>
