<script setup lang="ts">
import { ref } from 'vue'
import { exportToCSV, exportToXLSX, type ExportColumn } from '../utils/export'

const props = defineProps<{
  data: object[]
  columns: ExportColumn[]
  filename: string
  sheetName?: string
}>()

const loading = ref<'csv' | 'xlsx' | null>(null)

async function handleCSV() {
  loading.value = 'csv'
  // Небольшая задержка для показа индикатора
  await new Promise(resolve => setTimeout(resolve, 50))
  try {
    exportToCSV(props.data, props.columns, props.filename)
  } finally {
    loading.value = null
  }
}

async function handleXLSX() {
  loading.value = 'xlsx'
  await new Promise(resolve => setTimeout(resolve, 50))
  try {
    exportToXLSX(props.data, props.columns, props.filename, props.sheetName)
  } finally {
    loading.value = null
  }
}
</script>

<template>
  <div class="export-buttons">
    <button
      class="export-btn"
      @click="handleCSV"
      :disabled="loading !== null"
      title="Экспорт в CSV"
    >
      <span v-if="loading === 'csv'" class="spinner"></span>
      <svg v-else width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
        <polyline points="7 10 12 15 17 10"/>
        <line x1="12" y1="15" x2="12" y2="3"/>
      </svg>
      <span>CSV</span>
    </button>
    <button
      class="export-btn export-btn-primary"
      @click="handleXLSX"
      :disabled="loading !== null"
      title="Экспорт в Excel"
    >
      <span v-if="loading === 'xlsx'" class="spinner spinner-white"></span>
      <svg v-else width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
        <polyline points="7 10 12 15 17 10"/>
        <line x1="12" y1="15" x2="12" y2="3"/>
      </svg>
      <span>Excel</span>
    </button>
  </div>
</template>

<style scoped>
.export-buttons {
  display: flex;
  gap: 8px;
}

.export-btn {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 10px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  color: var(--text-secondary);
  transition: all 0.2s;
}

.export-btn:hover:not(:disabled) {
  background: var(--bg);
  color: var(--text);
  border-color: var(--text-secondary);
}

.export-btn:disabled {
  opacity: 0.7;
  cursor: wait;
}

.export-btn-primary {
  background: var(--primary);
  color: #fff;
  border-color: var(--primary);
}

.export-btn-primary:hover:not(:disabled) {
  opacity: 0.9;
  background: var(--primary);
  color: #fff;
}

.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--border);
  border-top-color: var(--primary);
  border-radius: 50%;
  animation: spin 0.6s linear infinite;
}

.spinner-white {
  border-color: rgba(255, 255, 255, 0.3);
  border-top-color: #fff;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
