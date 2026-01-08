<script setup lang="ts">
import { ref } from 'vue'
import { exportToCSV, exportToXLSX, type ExportColumn } from '../utils/export'

const props = defineProps<{
  visible: boolean
  currentPageData: object[]
  currentPageCount: number
  totalCount: number
  columns: ExportColumn[]
  filename: string
  sheetName?: string
  loadAllData: () => Promise<object[]>
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

const loading = ref(false)
const exportScope = ref<'current' | 'all'>('current')
const exportFormat = ref<'csv' | 'xlsx'>('xlsx')

async function handleExport() {
  loading.value = true
  try {
    let data = props.currentPageData

    if (exportScope.value === 'all') {
      data = await props.loadAllData()
    }

    if (exportFormat.value === 'csv') {
      exportToCSV(data, props.columns, props.filename)
    } else {
      exportToXLSX(data, props.columns, props.filename, props.sheetName)
    }

    emit('close')
  } catch (e) {
    console.error('Export error:', e)
    alert('Ошибка экспорта. Попробуйте ещё раз.')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="visible" class="modal-overlay" @click.self="emit('close')">
      <div class="modal-content">
        <div class="modal-header">
          <h3>Экспорт данных</h3>
          <button class="modal-close" @click="emit('close')">&times;</button>
        </div>

        <div class="modal-body">
          <div class="export-option">
            <label class="option-label">Объём данных:</label>
            <div class="radio-group">
              <label class="radio-label">
                <input type="radio" v-model="exportScope" value="current" :disabled="loading" />
                <span>Текущая страница ({{ currentPageCount }} записей)</span>
              </label>
              <label class="radio-label">
                <input type="radio" v-model="exportScope" value="all" :disabled="loading" />
                <span>Все записи ({{ totalCount.toLocaleString('ru-RU') }})</span>
              </label>
            </div>
          </div>

          <div class="export-option">
            <label class="option-label">Формат:</label>
            <div class="radio-group">
              <label class="radio-label">
                <input type="radio" v-model="exportFormat" value="xlsx" :disabled="loading" />
                <span>Excel (.xlsx)</span>
              </label>
              <label class="radio-label">
                <input type="radio" v-model="exportFormat" value="csv" :disabled="loading" />
                <span>CSV</span>
              </label>
            </div>
          </div>

          <div v-if="exportScope === 'all'" class="warning-box">
            Экспорт всех записей может занять некоторое время.
          </div>
        </div>

        <div class="modal-footer">
          <button class="btn-cancel" @click="emit('close')" :disabled="loading">
            Отмена
          </button>
          <button class="btn-export" @click="handleExport" :disabled="loading">
            <span v-if="loading" class="spinner"></span>
            <span v-else>Экспортировать</span>
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9999;
}

.modal-content {
  background: white;
  border-radius: 8px;
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.2);
  max-width: 400px;
  width: 90%;
  animation: modalFadeIn 0.2s ease;
}

@keyframes modalFadeIn {
  from {
    opacity: 0;
    transform: scale(0.95);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
}

.modal-header h3 {
  margin: 0;
  font-size: 18px;
}

.modal-close {
  background: none;
  border: none;
  font-size: 24px;
  cursor: pointer;
  color: var(--text-secondary);
  padding: 0;
  line-height: 1;
}

.modal-close:hover {
  color: var(--text);
}

.modal-body {
  padding: 20px;
}

.export-option {
  margin-bottom: 20px;
}

.export-option:last-child {
  margin-bottom: 0;
}

.option-label {
  display: block;
  font-weight: 500;
  margin-bottom: 8px;
  color: var(--text);
}

.radio-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.radio-label {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 4px;
  transition: all 0.2s;
}

.radio-label:hover {
  background: var(--bg);
  border-color: var(--primary);
}

.radio-label input {
  margin: 0;
}

.radio-label input:checked + span {
  color: var(--primary);
  font-weight: 500;
}

.warning-box {
  background: #fffbe6;
  border: 1px solid #ffe58f;
  color: #ad6800;
  padding: 10px 12px;
  border-radius: 4px;
  font-size: 13px;
  margin-top: 16px;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 16px 20px;
  border-top: 1px solid var(--border);
}

.btn-cancel {
  padding: 8px 16px;
  background: white;
  border: 1px solid var(--border);
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
}

.btn-cancel:hover:not(:disabled) {
  background: var(--bg);
}

.btn-cancel:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-export {
  padding: 8px 20px;
  background: var(--primary);
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 120px;
  justify-content: center;
}

.btn-export:hover:not(:disabled) {
  opacity: 0.9;
}

.btn-export:disabled {
  opacity: 0.7;
  cursor: wait;
}

.spinner {
  width: 16px;
  height: 16px;
  border: 2px solid rgba(255, 255, 255, 0.3);
  border-top-color: white;
  border-radius: 50%;
  animation: spin 0.6s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

@media (max-width: 480px) {
  .modal-content {
    width: 95%;
    margin: 10px;
  }
}
</style>
