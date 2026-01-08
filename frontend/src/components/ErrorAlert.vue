<script setup lang="ts">
defineProps<{
  message: string
}>()

const emit = defineEmits<{
  retry: []
  dismiss: []
}>()
</script>

<template>
  <div class="error-alert" role="alert">
    <div class="error-content">
      <span class="error-icon">⚠</span>
      <span class="error-message">{{ message }}</span>
    </div>
    <div class="error-actions">
      <button class="btn-retry" @click="emit('retry')">Повторить</button>
      <button class="btn-dismiss" @click="emit('dismiss')" title="Закрыть">×</button>
    </div>
  </div>
</template>

<style scoped>
.error-alert {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 16px;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 6px;
  margin-bottom: 20px;
}

.error-content {
  display: flex;
  align-items: center;
  gap: 10px;
}

.error-icon {
  font-size: 18px;
  color: #dc2626;
}

.error-message {
  color: #991b1b;
  font-size: 14px;
}

.error-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.btn-retry {
  padding: 6px 12px;
  background: #dc2626;
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  transition: background 0.2s;
}

.btn-retry:hover {
  background: #b91c1c;
}

.btn-dismiss {
  padding: 4px 8px;
  background: transparent;
  border: none;
  color: #991b1b;
  cursor: pointer;
  font-size: 20px;
  line-height: 1;
  opacity: 0.7;
}

.btn-dismiss:hover {
  opacity: 1;
}

@media (max-width: 768px) {
  .error-alert {
    flex-direction: column;
    align-items: stretch;
    text-align: center;
  }

  .error-content {
    justify-content: center;
  }

  .error-actions {
    justify-content: center;
  }
}
</style>
