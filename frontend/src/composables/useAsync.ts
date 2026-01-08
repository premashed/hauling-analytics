import { ref } from 'vue'

export interface AsyncState {
  loading: boolean
  error: string | null
}

export function useAsync() {
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function execute<T>(fn: () => Promise<T>): Promise<T | null> {
    loading.value = true
    error.value = null
    try {
      const result = await fn()
      return result
    } catch (e) {
      const message = e instanceof Error ? e.message : 'Произошла ошибка при загрузке данных'
      error.value = message
      console.error(e)
      return null
    } finally {
      loading.value = false
    }
  }

  function clearError() {
    error.value = null
  }

  return {
    loading,
    error,
    execute,
    clearError,
  }
}

// Получить понятное сообщение об ошибке из axios
export function getErrorMessage(e: unknown): string {
  if (e && typeof e === 'object') {
    // Axios
    if ('response' in e && e.response && typeof e.response === 'object') {
      const response = e.response as { status?: number; data?: { detail?: string } }
      if (response.status === 404) return 'Данные не найдены'
      if (response.status === 500) return 'Ошибка сервера. Попробуйте позже'
      if (response.status === 503) return 'Сервер недоступен. Попробуйте позже'
      if (response.data?.detail) return response.data.detail
    }
    // Сеть
    if ('code' in e && e.code === 'ECONNABORTED') return 'Превышено время ожидания ответа'
    if ('code' in e && e.code === 'ERR_NETWORK') return 'Нет связи с сервером'
    if ('message' in e && typeof e.message === 'string') return e.message
  }
  return 'Произошла ошибка при загрузке данных'
}
