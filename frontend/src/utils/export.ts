/**
 * Утилиты для экспорта данных
 */
import * as XLSX from 'xlsx'

export interface ExportColumn {
  key: string
  label: string
  format?: (value: unknown) => string | number
}

// Интерфейс для ECharts-подобных объектов с getDataURL
interface ChartWithDataURL {
  getDataURL: (opts?: {
    type?: 'png' | 'jpeg' | 'svg'
    pixelRatio?: number
    backgroundColor?: string
  }) => string
}

/**
 * Скачать файл через временную ссылку
 */
function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

/**
 * Экспорт данных в CSV
 */
export function exportToCSV<T extends object>(
  data: T[],
  columns: ExportColumn[],
  filename: string
) {
  // Заголовки
  const header = columns.map(c => c.label).join(';')

  // Строки данных
  const rows = data.map(row => {
    const rowObj = row as Record<string, unknown>
    return columns.map(col => {
      const value = rowObj[col.key]
      if (col.format) {
        return col.format(value)
      }
      if (value == null) return ''
      if (typeof value === 'number') {
        return value.toString().replace('.', ',') // Русская локаль
      }
      return String(value)
    }).join(';')
  })

  const csv = [header, ...rows].join('\n')

  // BOM для корректного открытия в Excel
  const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' })
  downloadBlob(blob, filename.endsWith('.csv') ? filename : `${filename}.csv`)
}

/**
 * Экспорт данных в XLSX (Excel)
 */
export function exportToXLSX<T extends object>(
  data: T[],
  columns: ExportColumn[],
  filename: string,
  sheetName = 'Данные'
) {
  // Преобразуем данные в формат для xlsx
  const exportData = data.map(row => {
    const rowObj = row as Record<string, unknown>
    const obj: Record<string, unknown> = {}
    columns.forEach(col => {
      const value = rowObj[col.key]
      if (col.format) {
        obj[col.label] = col.format(value)
      } else {
        obj[col.label] = value ?? ''
      }
    })
    return obj
  })

  // Создаём workbook
  const ws = XLSX.utils.json_to_sheet(exportData)
  const wb = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(wb, ws, sheetName)

  // Автоширина колонок
  const colWidths = columns.map(col => ({
    wch: Math.max(
      col.label.length,
      ...data.map(row => {
        const rowObj = row as Record<string, unknown>
        const val = rowObj[col.key]
        return val != null ? String(val).length : 0
      })
    ) + 2
  }))
  ws['!cols'] = colWidths

  // Скачиваем
  XLSX.writeFile(wb, filename.endsWith('.xlsx') ? filename : `${filename}.xlsx`)
}

/**
 * Экспорт графика ECharts в PNG
 */
export function exportChartToPNG(
  chart: ChartWithDataURL | null,
  filename: string,
  options?: {
    pixelRatio?: number
    backgroundColor?: string
  }
) {
  if (!chart) {
    console.warn('Chart instance is null')
    return
  }

  const url = chart.getDataURL({
    type: 'png' as const,
    pixelRatio: options?.pixelRatio ?? 2,
    backgroundColor: options?.backgroundColor ?? '#ffffff',
  })

  // Конвертируем base64 в blob и скачиваем
  const link = document.createElement('a')
  link.href = url
  link.download = filename.endsWith('.png') ? filename : `${filename}.png`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}

/**
 * Форматирование даты для экспорта
 */
export function formatDateForExport(isoDate: string): string {
  if (!isoDate) return ''
  const date = new Date(isoDate)
  return date.toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/**
 * Форматирование числа для экспорта
 */
export function formatNumberForExport(value: number | null | undefined, decimals = 0): string {
  if (value == null) return ''
  return value.toFixed(decimals).replace('.', ',')
}
