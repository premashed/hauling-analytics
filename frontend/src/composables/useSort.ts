import { ref, computed, type Ref } from 'vue'

export type SortOrder = 'asc' | 'desc' | null

export function useSort<T extends Record<string, unknown>>(data: Ref<T[]>) {
  const sortKey = ref<keyof T | null>(null) as Ref<keyof T | null>
  const sortOrder = ref<SortOrder>(null)

  function toggle(key: keyof T) {
    if (sortKey.value !== key) {
      sortKey.value = key
      sortOrder.value = 'asc'
    } else if (sortOrder.value === 'asc') {
      sortOrder.value = 'desc'
    } else {
      sortKey.value = null
      sortOrder.value = null
    }
  }

  function getClass(key: keyof T): string {
    if (sortKey.value !== key) return ''
    return sortOrder.value === 'asc' ? 'sort-asc' : 'sort-desc'
  }

  function reset() {
    sortKey.value = null
    sortOrder.value = null
  }

  const sorted = computed(() => {
    if (!sortKey.value || !sortOrder.value) return data.value

    return [...data.value].sort((a, b) => {
      const key = sortKey.value!
      const aVal = a[key]
      const bVal = b[key]

      if (aVal == null) return 1
      if (bVal == null) return -1

      if (typeof aVal === 'string' && typeof bVal === 'string') {
        return sortOrder.value === 'asc'
          ? aVal.localeCompare(bVal, 'ru')
          : bVal.localeCompare(aVal, 'ru')
      }

      const diff = (aVal as number) - (bVal as number)
      return sortOrder.value === 'asc' ? diff : -diff
    })
  })

  return {
    sortKey,
    sortOrder,
    toggle,
    getClass,
    reset,
    sorted,
  }
}

// Для случаев с несколькими таблицами на странице
export function createSortHandler() {
  const sortKey = ref<string | null>(null)
  const sortOrder = ref<SortOrder>(null)

  return {
    sortKey,
    sortOrder,
    toggle(key: string) {
      if (sortKey.value !== key) {
        sortKey.value = key
        sortOrder.value = 'asc'
      } else if (sortOrder.value === 'asc') {
        sortOrder.value = 'desc'
      } else {
        sortKey.value = null
        sortOrder.value = null
      }
    },
    getClass(key: string): string {
      if (sortKey.value !== key) return ''
      return sortOrder.value === 'asc' ? 'sort-asc' : 'sort-desc'
    },
    reset() {
      sortKey.value = null
      sortOrder.value = null
    },
  }
}

export function sortData<T extends Record<string, unknown>>(
  data: T[],
  sortKey: string | null,
  sortOrder: SortOrder
): T[] {
  if (!sortKey || !sortOrder) return data

  return [...data].sort((a, b) => {
    const aVal = a[sortKey]
    const bVal = b[sortKey]

    if (aVal == null) return 1
    if (bVal == null) return -1

    if (typeof aVal === 'string' && typeof bVal === 'string') {
      return sortOrder === 'asc'
        ? aVal.localeCompare(bVal, 'ru')
        : bVal.localeCompare(aVal, 'ru')
    }

    const diff = (aVal as number) - (bVal as number)
    return sortOrder === 'asc' ? diff : -diff
  })
}
