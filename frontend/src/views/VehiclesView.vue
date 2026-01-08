<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { getPeriod, getVehicleStats, type VehicleStats } from '../services/api'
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
const vehicles = ref<VehicleStats[]>([])
const startDate = ref('')
const endDate = ref('')
const filterClass = ref('')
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
  let result = vehicles.value

  // Фильтр по классу
  if (filterClass.value) {
    result = result.filter((v) => v.vehicle_class === filterClass.value)
  }

  // Фильтр по поиску (госномер)
  if (searchQuery.value.trim()) {
    const query = searchQuery.value.toLowerCase().trim()
    result = result.filter(v => v.reg_number.toLowerCase().includes(query))
  }

  return result
})

// Сортировка через composable
const { sortKey, toggle: toggleSort, getClass: getSortClass, reset: resetSort, sorted: filteredVehicles } = useSort(filteredData)

function resetFilters() {
  filterClass.value = ''
  searchQuery.value = ''
  resetSort()
}

async function loadVehicles() {
  if (dateError.value) return

  loading.value = true
  error.value = null
  try {
    const res = await getVehicleStats(startDate.value, endDate.value, 100)
    vehicles.value = res.data.items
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
    await loadVehicles()
  } catch (e) {
    error.value = getErrorMessage(e)
    loading.value = false
  }
})

watch([startDate, endDate], () => {
  if (!dateError.value) loadVehicles()
})

// Итоговые значения
const totals = computed(() => ({
  tonnage: filteredVehicles.value.reduce((sum, v) => sum + v.total_tonnage, 0),
  trips: filteredVehicles.value.reduce((sum, v) => sum + v.total_trips, 0),
  count: filteredVehicles.value.length,
}))

const classLabel = (c: string) => {
  const map: Record<string, string> = {
    heavy: 'Тяжёлый',
    medium: 'Средний',
    light: 'Лёгкий',
  }
  return map[c] || c
}

// Колонки для экспорта
const exportColumns: ExportColumn[] = [
  { key: 'reg_number', label: 'Госномер' },
  { key: 'vehicle_class', label: 'Класс', format: (v) => classLabel(v as string) },
  { key: 'total_tonnage', label: 'Тоннаж (т)', format: (v) => Math.round(v as number) },
  { key: 'total_trips', label: 'Рейсов' },
  { key: 'avg_load', label: 'Ср. загрузка (т)', format: (v) => (v as number).toFixed(1) },
  { key: 'work_days', label: 'Раб. дней' },
]
</script>

<template>
  <div>
    <div class="page-header">
      <h2>Транспортные средства</h2>
      <ExportButtons
        v-if="!loading && filteredVehicles.length"
        :data="filteredVehicles"
        :columns="exportColumns"
        filename="vehicles"
        sheetName="ТС"
      />
    </div>

    <div class="filters">
      <input type="date" v-model="startDate" :class="{ 'input-error': dateError }" />
      <input type="date" v-model="endDate" :class="{ 'input-error': dateError }" />
      <select v-model="filterClass">
        <option value="">Все классы</option>
        <option value="heavy">Тяжёлые</option>
        <option value="medium">Средние</option>
        <option value="light">Лёгкие</option>
      </select>
      <input
        type="text"
        v-model="searchQuery"
        placeholder="Поиск по госномеру..."
        class="search-input"
      />
      <button
        class="btn-reset"
        @click="resetFilters"
        v-if="filterClass || searchQuery || sortKey"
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
      @retry="loadVehicles"
      @dismiss="error = null"
    />

    <div class="card" v-if="!noData">
      <div v-if="loading" class="loading">Загрузка...</div>
      <EmptyState
        v-else-if="!filteredVehicles.length"
        :message="searchQuery || filterClass ? 'ТС не найдены' : 'Нет данных за выбранный период'"
        icon="🚛"
      />
      <div v-else class="table-wrapper">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th class="sortable" :class="getSortClass('reg_number')" @click="toggleSort('reg_number')">
                Госномер <span class="sort-icon"></span>
              </th>
              <th class="sortable" :class="getSortClass('vehicle_class')" @click="toggleSort('vehicle_class')">
                Класс
                <InfoTooltip text="Категория по грузоподъёмности: тяжёлые >40т, средние 30-40т, лёгкие <30т" />
                <span class="sort-icon"></span>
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
                <InfoTooltip text="Количество дней, когда ТС совершило хотя бы один рейс" />
                <span class="sort-icon"></span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(v, i) in filteredVehicles" :key="v.vehicle_id">
              <td>{{ i + 1 }}</td>
              <td>{{ v.reg_number }}</td>
              <td>{{ classLabel(v.vehicle_class) }}</td>
              <td>{{ Math.round(v.total_tonnage).toLocaleString('ru-RU') }} т</td>
              <td>{{ v.total_trips }}</td>
              <td>{{ v.avg_load.toFixed(1) }} т</td>
              <td>{{ v.work_days }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="totals-row">
              <td colspan="3"><strong>Итого: {{ totals.count }} ТС</strong></td>
              <td><strong>{{ Math.round(totals.tonnage).toLocaleString('ru-RU') }} т</strong></td>
              <td><strong>{{ totals.trips.toLocaleString('ru-RU') }}</strong></td>
              <td colspan="2"></td>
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
