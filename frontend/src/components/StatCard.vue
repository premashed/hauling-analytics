<script setup lang="ts">
defineProps<{
  title?: string
  value: string | number
  subtitle?: string
}>()
</script>

<template>
  <div class="card stat-card">
    <div class="stat-label">
      <slot name="title">{{ title }}</slot>
    </div>
    <div class="stat-value">{{ value }}</div>
    <div v-if="subtitle" class="stat-subtitle">{{ subtitle }}</div>
  </div>
</template>

<style scoped>
.stat-card {
  text-align: center;
}

.stat-subtitle {
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 4px;
}
</style>
