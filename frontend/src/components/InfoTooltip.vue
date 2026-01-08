<script setup lang="ts">
import { ref } from 'vue'

defineProps<{
  text: string
  formula?: string
}>()

const iconRef = ref<HTMLElement | null>(null)
const tooltipRef = ref<HTMLElement | null>(null)
const tooltipStyle = ref({ top: '0px', left: '0px' })
const isVisible = ref(false)

function showTooltip() {
  if (!iconRef.value || !tooltipRef.value) return

  const iconRect = iconRef.value.getBoundingClientRect()
  const tooltipRect = tooltipRef.value.getBoundingClientRect()

  // Позиция снизу от иконки
  let top = iconRect.bottom + 8
  let left = iconRect.left + iconRect.width / 2 - tooltipRect.width / 2

  // Проверка выхода за границы экрана
  if (left < 8) left = 8
  if (left + tooltipRect.width > window.innerWidth - 8) {
    left = window.innerWidth - tooltipRect.width - 8
  }

  // Если не помещается снизу — показать сверху
  if (top + tooltipRect.height > window.innerHeight - 8) {
    top = iconRect.top - tooltipRect.height - 8
  }

  tooltipStyle.value = { top: `${top}px`, left: `${left}px` }
  isVisible.value = true
}

function hideTooltip() {
  isVisible.value = false
}
</script>

<template>
  <span
    class="info-tooltip"
    @mouseenter="showTooltip"
    @mouseleave="hideTooltip"
    @focus="showTooltip"
    @blur="hideTooltip"
    @keydown.escape="hideTooltip"
    tabindex="0"
    role="button"
    :aria-label="text"
    aria-describedby="tooltip-content"
  >
    <span ref="iconRef" class="info-icon" aria-hidden="true">i</span>
    <Teleport to="body">
      <span
        ref="tooltipRef"
        id="tooltip-content"
        class="tooltip-content"
        :class="{ 'tooltip-visible': isVisible }"
        :style="tooltipStyle"
        role="tooltip"
      >
        <span class="tooltip-text">{{ text }}</span>
        <code v-if="formula" class="tooltip-formula">{{ formula }}</code>
      </span>
    </Teleport>
  </span>
</template>

<style scoped>
.info-tooltip {
  position: relative;
  display: inline-flex;
  align-items: center;
  margin-left: 4px;
  cursor: help;
}

.info-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  font-size: 11px;
  font-weight: 600;
  font-style: italic;
  color: var(--primary);
  background: #e6f4ff;
  border: 1px solid #91caff;
  border-radius: 50%;
  transition: all 0.2s;
}

.info-tooltip:hover .info-icon,
.info-tooltip:focus .info-icon {
  background: var(--primary);
  color: #fff;
  border-color: var(--primary);
}

.info-tooltip:focus {
  outline: none;
}

.info-tooltip:focus .info-icon {
  box-shadow: 0 0 0 2px rgba(24, 144, 255, 0.3);
}
</style>

<style>
/* Глобальные стили для телепортированного контента */
.tooltip-content {
  position: fixed;
  min-width: 200px;
  max-width: 320px;
  padding: 10px 12px;
  background: #475569;
  color: #fff;
  font-size: 13px;
  font-weight: 400;
  font-style: normal;
  line-height: 1.5;
  border-radius: 6px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.2);
  opacity: 0;
  visibility: hidden;
  transition: opacity 0.15s, visibility 0.15s;
  z-index: 10000;
  text-align: left;
  pointer-events: none;
}

.tooltip-content.tooltip-visible {
  opacity: 1;
  visibility: visible;
}

.tooltip-content .tooltip-text {
  display: block;
}

.tooltip-content .tooltip-formula {
  display: block;
  margin-top: 6px;
  padding: 6px 8px;
  background: rgba(255, 255, 255, 0.15);
  border-radius: 4px;
  font-family: 'Consolas', 'Monaco', monospace;
  font-size: 12px;
  color: #e2e8f0;
}
</style>
