import axios from 'axios'
import { getAccessToken, refreshTokens, clearTokens } from './auth'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000, // 30 секунд для аналитических запросов
})

// Request interceptor: добавляем Authorization header
api.interceptors.request.use(
  (config) => {
    const token = getAccessToken()
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

// Response interceptor: обрабатываем 401 и пробуем refresh
let isRefreshing = false
let failedQueue: { resolve: (token: string) => void; reject: (error: unknown) => void }[] = []

const processQueue = (error: unknown, token: string | null = null) => {
  failedQueue.forEach((prom) => {
    if (token) {
      prom.resolve(token)
    } else {
      prom.reject(error)
    }
  })
  failedQueue = []
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config

    // Если 401 и это не retry и не auth endpoint
    if (
      error.response?.status === 401 &&
      !originalRequest._retry &&
      !originalRequest.url?.includes('/auth/')
    ) {
      if (isRefreshing) {
        // Если уже идёт refresh, ждём в очереди
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject })
        }).then((token) => {
          originalRequest.headers.Authorization = `Bearer ${token}`
          return api(originalRequest)
        })
      }

      originalRequest._retry = true
      isRefreshing = true

      try {
        const newToken = await refreshTokens()
        if (newToken) {
          processQueue(null, newToken)
          originalRequest.headers.Authorization = `Bearer ${newToken}`
          return api(originalRequest)
        } else {
          processQueue(error, null)
          // Редирект на login
          window.location.href = '/login'
          return Promise.reject(error)
        }
      } catch (refreshError) {
        processQueue(refreshError, null)
        clearTokens()
        window.location.href = '/login'
        return Promise.reject(refreshError)
      } finally {
        isRefreshing = false
      }
    }

    return Promise.reject(error)
  }
)

export interface PeriodInfo {
  min_date: string
  max_date: string
  total_days: number
  total_trips: number
}

export interface Summary {
  period: { start: string; end: string }
  metrics: {
    total_trips: number
    total_tonnage: number
    unique_drivers: number
    unique_vehicles: number
    work_days: number
    avg_trips_per_day: number
    avg_tonnage_per_day: number
    avg_load_per_trip: number
  }
}

export interface DriverStats {
  driver_id: number
  full_name: string
  total_trips: number
  total_tonnage: number
  avg_load: number
  work_days: number
  avg_trips_per_day: number
}

export interface VehicleStats {
  vehicle_id: number
  reg_number: string
  vehicle_class: string
  total_trips: number
  total_tonnage: number
  avg_load: number
  work_days: number
}

export interface TimeSeriesPoint {
  period: string
  value: number
  trips_count: number
}

export interface DistributionItem {
  label: string
  value: number
  share_pct: number
}

export interface Trip {
  id: number
  external_id: string
  trip_timestamp: string
  driver: { id: number; full_name: string } | null
  vehicle: { id: number; reg_number: string; vehicle_class: string } | null
  cargo_type: { id: number; name: string } | null
  origin: { id: number; name: string } | null
  destination: { id: number; name: string } | null
  gross_weight: number
  tare_weight: number
  net_weight: number
  is_suspicious: boolean
}

// API-функции
export const getPeriod = () => api.get<PeriodInfo>('/meta/period')

export const getSummary = (startDate: string, endDate: string) =>
  api.get<Summary>('/stats/summary', { params: { start_date: startDate, end_date: endDate } })

export const getDriverStats = (startDate: string, endDate: string, limit = 10) =>
  api.get<{ items: DriverStats[]; total_count: number }>('/stats/by-driver', {
    params: { start_date: startDate, end_date: endDate, limit },
  })

export const getVehicleStats = (startDate: string, endDate: string, limit = 10) =>
  api.get<{ items: VehicleStats[]; total_count: number }>('/stats/by-vehicle', {
    params: { start_date: startDate, end_date: endDate, limit },
  })

export const getTimeSeries = (
  startDate: string,
  endDate: string,
  groupBy: 'day' | 'week' | 'month' = 'day',
  metric: 'trips' | 'tonnage' = 'tonnage',
  driverId?: number,
  vehicleId?: number
) =>
  api.get<{ data: TimeSeriesPoint[] }>('/stats/time-series', {
    params: {
      start_date: startDate,
      end_date: endDate,
      group_by: groupBy,
      metric,
      driver_id: driverId,
      vehicle_id: vehicleId,
    },
  })

export const getDistribution = (
  startDate: string,
  endDate: string,
  dimension: 'hour' | 'weekday' | 'shift',
  metric: 'trips' | 'tonnage' = 'trips'
) =>
  api.get<{ data: DistributionItem[] }>('/stats/distribution', {
    params: { start_date: startDate, end_date: endDate, dimension, metric },
  })

export const getTrips = (params: {
  start_date?: string
  end_date?: string
  driver_id?: number
  vehicle_id?: number
  page?: number
  per_page?: number
  sort_by?: string
  order?: 'asc' | 'desc'
}) =>
  api.get<{ items: Trip[]; pagination: { total: number; page: number; pages: number } }>('/trips', {
    params,
  })

export interface ExportTrip {
  id: number
  trip_timestamp: string
  driver: string | null
  vehicle: string | null
  origin: string | null
  destination: string | null
  gross_weight: number
  tare_weight: number
  net_weight: number
}

export const exportTrips = (params: {
  start_date?: string
  end_date?: string
  driver_id?: number
  vehicle_id?: number
  sort_by?: string
  order?: 'asc' | 'desc'
  limit?: number
}) =>
  api.get<{ items: ExportTrip[]; total: number }>('/trips/export', { params })

export const getDrivers = () => api.get<{ items: { id: number; full_name: string }[] }>('/drivers')

export const getVehicles = () =>
  api.get<{ items: { id: number; reg_number: string; vehicle_class: string }[] }>('/vehicles')

// API аналитики
export interface LoadFactorItem {
  entity_id: number
  name: string
  vehicle_class?: string
  max_load?: number
  trips_count: number
  avg_gamma: number | null
  min_gamma?: number | null
  max_gamma?: number | null
  std_gamma?: number | null
  in_norm_pct: number
  underload_pct?: number
  overload_pct?: number
  status: string
}

export interface LoadFactorDateItem {
  date: string
  trips_count: number
  avg_gamma: number | null
  min_gamma: number | null
  max_gamma: number | null
}

export interface CycleTimeItem {
  driver_id?: number
  vehicle_id?: number
  name?: string
  hour?: number
  label?: string
  intervals_count: number
  avg_cycle_min: number
  median_cycle_min: number
  min_cycle_min: number
  max_cycle_min: number
  std_cycle_min: number
  potential_trips_per_shift: number
}

export interface ProductivityItem {
  entity_id?: number
  name?: string
  date?: string
  vehicle_class?: string
  work_days?: number
  total_trips?: number
  trips_count?: number
  total_tonnage?: number
  tonnage?: number
  avg_load: number
  trips_per_day?: number
  tonnage_per_day?: number
  active_drivers?: number
  active_vehicles?: number
  trips_per_vehicle?: number
  tonnage_per_vehicle?: number
}

export interface AnomalySummary {
  total_trips_analyzed: number
  critical_underloads: number
  critical_underloads_pct: number
  above_p95: number
  above_p95_pct: number
  note: string
}

export interface LoadAnomaly {
  trip_id: number
  timestamp: string
  driver_name: string
  reg_number: string
  net_weight: number
  max_load: number
  gamma: number
  anomaly_type: string
}

export const getLoadFactorAnalysis = (
  startDate: string,
  endDate: string,
  groupBy: 'vehicle' | 'driver' | 'date' = 'vehicle'
) =>
  api.get<{
    period: { start: string; end: string }
    group_by: string
    norm: { min: number; max: number; description: string }
    overall: { total_trips_analyzed: number; avg_gamma: number | null; status: string }
    items: LoadFactorItem[] | LoadFactorDateItem[]
  }>('/analytics/load-factor', {
    params: { start_date: startDate, end_date: endDate, group_by: groupBy },
  })

export const getCycleTimeAnalysis = (
  startDate: string,
  endDate: string,
  groupBy: 'driver' | 'vehicle' | 'route' | 'hour' = 'driver',
  minTrips = 5
) =>
  api.get<{
    period: { start: string; end: string }
    group_by: string
    filter: { min_cycle_min: number; max_cycle_min: number; min_trips: number }
    overall: {
      total_intervals: number
      avg_cycle_min: number | null
      median_cycle_min: number | null
      potential_trips_per_shift: number | null
    }
    items: CycleTimeItem[]
  }>('/analytics/cycle-time', {
    params: { start_date: startDate, end_date: endDate, group_by: groupBy, min_trips: minTrips },
  })

export interface CycleTimeDistributionBin {
  bin_start: number
  bin_end: number
  label: string
  count: number
}

export const getCycleTimeDistribution = (startDate: string, endDate: string, binSize = 10) =>
  api.get<{
    period: { start: string; end: string }
    bin_size: number
    total_intervals: number
    statistics: {
      mean: number
      median: number
      std: number
      min: number
      max: number
      mode_bin: string | null
    }
    bins: CycleTimeDistributionBin[]
  }>('/analytics/cycle-time-distribution', {
    params: { start_date: startDate, end_date: endDate, bin_size: binSize },
  })

export const getProductivityAnalysis = (
  startDate: string,
  endDate: string,
  groupBy: 'driver' | 'vehicle' | 'date' = 'driver',
  shift?: 'day' | 'night'
) =>
  api.get<{
    period: { start: string; end: string }
    group_by: string
    shift_filter: string | null
    overall: {
      total_trips: number
      total_tonnage: number
      work_days: number
      unique_drivers: number
      unique_vehicles: number
      avg_trips_per_day: number
      avg_tonnage_per_day: number
    }
    items: ProductivityItem[]
  }>('/analytics/productivity', {
    params: { start_date: startDate, end_date: endDate, group_by: groupBy, shift },
  })

export const getAnomalies = (startDate: string, endDate: string, limit: number = 1000) =>
  api.get<{
    period: { start: string; end: string }
    summary: AnomalySummary
    load_anomalies: LoadAnomaly[]
  }>('/analytics/anomalies', {
    params: { start_date: startDate, end_date: endDate, limit },
  })

// Расширенная аналитика
export interface HeatmapData {
  period: { start: string; end: string }
  metric: string
  weekdays: string[]
  hours: string[]
  max_value: number
  data: [number, number, number][] // [hour, weekday, value]
}

export interface ShiftData {
  shift: string
  label: string
  trips_count: number
  trips_share_pct: number
  tonnage: number
  avg_load: number
  avg_gamma: number
  unique_drivers: number
  unique_vehicles: number
  trips_per_day: number
  tonnage_per_day: number
}

export interface RouteData {
  origin_id: number
  destination_id: number
  origin_name: string
  destination_name: string
  trips_count: number
  tonnage: number
  tonnage_share_pct: number
  avg_load: number
  avg_gamma: number | null
}

export interface DriverRating {
  rank: number
  driver_id: number
  full_name: string
  trips_count: number
  tonnage: number
  work_days: number
  trips_per_day: number
  tonnage_per_day: number
  avg_load: number
  avg_gamma: number
  score: number
  gamma_norm: number
  trips_norm: number
  tonnage_norm: number
  work_days_norm: number
}

export interface SankeyNode {
  name: string
  type: string
  location_type: string
  total_tonnage: number
}

export interface SankeyLink {
  source: number
  target: number
  value: number
  trips_count: number
}

export interface VehicleUtilization {
  vehicle_id: number
  reg_number: string
  vehicle_class: string
  work_days: number
  total_days: number
  utilization: number
  utilization_pct: number
  trips_count: number
  tonnage: number
  trips_per_work_day: number
}

export interface LoadingPoint {
  origin_id: number
  name: string
  location_type: string
  trips_count: number
  tonnage: number
  avg_load: number
  deviation_pct: number
  status: 'critical' | 'warning' | 'normal' | 'excellent'
}

export interface CargoLoading {
  cargo_type_id: number
  name: string
  trips_count: number
  tonnage: number
  avg_load: number
}

export const getHeatmap = (startDate: string, endDate: string, metric: 'trips' | 'tonnage' = 'trips') =>
  api.get<HeatmapData>('/analytics/heatmap', {
    params: { start_date: startDate, end_date: endDate, metric },
  })

export const getShiftComparison = (startDate: string, endDate: string) =>
  api.get<{
    period: { start: string; end: string }
    shifts: ShiftData[]
  }>('/analytics/shift-comparison', {
    params: { start_date: startDate, end_date: endDate },
  })

export const getRoutes = (startDate: string, endDate: string, limit = 20) =>
  api.get<{
    period: { start: string; end: string }
    total_routes: number
    routes: RouteData[]
  }>('/analytics/routes', {
    params: { start_date: startDate, end_date: endDate, limit },
  })

export const getDriverRating = (startDate: string, endDate: string, minWorkDays = 10) =>
  api.get<{
    period: { start: string; end: string }
    min_work_days_filter: number
    formula: string
    total_drivers: number
    drivers: DriverRating[]
  }>('/analytics/driver-rating', {
    params: { start_date: startDate, end_date: endDate, min_work_days: minWorkDays },
  })

export const getCargoFlow = (startDate: string, endDate: string, minTonnage = 100) =>
  api.get<{
    period: { start: string; end: string }
    min_tonnage_filter: number
    total_tonnage: number
    nodes_count: number
    links_count: number
    nodes: SankeyNode[]
    links: SankeyLink[]
  }>('/analytics/cargo-flow', {
    params: { start_date: startDate, end_date: endDate, min_tonnage: minTonnage },
  })

export const getVehicleUtilization = (startDate: string, endDate: string) =>
  api.get<{
    period: { start: string; end: string }
    total_period_days: number
    avg_utilization: number
    avg_utilization_pct: number
    vehicles: VehicleUtilization[]
  }>('/analytics/vehicle-utilization', {
    params: { start_date: startDate, end_date: endDate },
  })

export const getLoadingPoints = (startDate: string, endDate: string) =>
  api.get<{
    period: { start: string; end: string }
    overall_avg_load: number
    total_points: number
    loading_points: LoadingPoint[]
  }>('/analytics/loading-points', {
    params: { start_date: startDate, end_date: endDate },
  })

export const getCargoLoading = (startDate: string, endDate: string) =>
  api.get<{
    period: { start: string; end: string }
    total_cargo_types: number
    cargo_types: CargoLoading[]
  }>('/analytics/cargo-loading', {
    params: { start_date: startDate, end_date: endDate },
  })

export default api
