<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'

interface Option {
  value: string | number
  label: string
}

const props = defineProps<{
  modelValue: string | number | undefined
  options: Option[]
  placeholder?: string
  allLabel?: string
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string | number | undefined): void
}>()

const searchQuery = ref('')
const isOpen = ref(false)
const inputRef = ref<HTMLInputElement | null>(null)
const containerRef = ref<HTMLDivElement | null>(null)
const highlightedIndex = ref(-1)

// Отображаемый текст в инпуте
const displayText = computed(() => {
  if (!props.modelValue) return ''
  const option = props.options.find(o => o.value === props.modelValue)
  return option?.label || ''
})

// Фильтрованные опции
const filteredOptions = computed(() => {
  if (!searchQuery.value.trim()) return props.options
  const query = searchQuery.value.toLowerCase().trim()
  return props.options.filter(o => o.label.toLowerCase().includes(query))
})

// При открытии показываем текущее значение
watch(isOpen, (open) => {
  if (open) {
    searchQuery.value = displayText.value
    highlightedIndex.value = -1
  }
})

function handleFocus() {
  isOpen.value = true
  searchQuery.value = ''
}

function handleBlur(e: FocusEvent) {
  // Не закрываем если клик внутри контейнера
  const relatedTarget = e.relatedTarget as HTMLElement
  if (containerRef.value?.contains(relatedTarget)) return

  setTimeout(() => {
    isOpen.value = false
    searchQuery.value = ''
  }, 150)
}

function selectOption(option: Option | null) {
  emit('update:modelValue', option?.value)
  isOpen.value = false
  searchQuery.value = ''
  inputRef.value?.blur()
}

function clearSelection() {
  emit('update:modelValue', undefined)
  searchQuery.value = ''
  isOpen.value = false
}

function handleKeydown(e: KeyboardEvent) {
  if (!isOpen.value) {
    if (e.key === 'ArrowDown' || e.key === 'Enter') {
      isOpen.value = true
      e.preventDefault()
    }
    return
  }

  switch (e.key) {
    case 'ArrowDown':
      e.preventDefault()
      highlightedIndex.value = Math.min(
        highlightedIndex.value + 1,
        filteredOptions.value.length - 1
      )
      break
    case 'ArrowUp':
      e.preventDefault()
      highlightedIndex.value = Math.max(highlightedIndex.value - 1, -1)
      break
    case 'Enter':
      e.preventDefault()
      if (highlightedIndex.value >= 0 && highlightedIndex.value < filteredOptions.value.length) {
        selectOption(filteredOptions.value[highlightedIndex.value])
      } else if (highlightedIndex.value === -1 && props.allLabel) {
        clearSelection()
      }
      break
    case 'Escape':
      isOpen.value = false
      searchQuery.value = ''
      break
  }
}

// Закрытие при клике вне компонента
function handleClickOutside(e: MouseEvent) {
  if (!containerRef.value?.contains(e.target as Node)) {
    isOpen.value = false
    searchQuery.value = ''
  }
}

onMounted(() => {
  document.addEventListener('click', handleClickOutside)
})

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside)
})
</script>

<template>
  <div ref="containerRef" class="searchable-select" :class="{ open: isOpen }">
    <div class="select-input-wrapper">
      <input
        ref="inputRef"
        type="text"
        class="select-input"
        :placeholder="modelValue ? '' : (placeholder || allLabel || 'Выберите...')"
        :value="isOpen ? searchQuery : displayText"
        @input="searchQuery = ($event.target as HTMLInputElement).value"
        @focus="handleFocus"
        @blur="handleBlur"
        @keydown="handleKeydown"
      />
      <button
        v-if="modelValue"
        type="button"
        class="clear-btn"
        @mousedown.prevent="clearSelection"
        tabindex="-1"
      >
        ×
      </button>
      <span class="select-arrow" :class="{ rotated: isOpen }">▼</span>
    </div>

    <div v-if="isOpen" class="dropdown">
      <div
        v-if="allLabel"
        class="dropdown-item all-item"
        :class="{ highlighted: highlightedIndex === -1 }"
        @mousedown.prevent="clearSelection"
        @mouseenter="highlightedIndex = -1"
      >
        {{ allLabel }}
      </div>

      <div v-if="filteredOptions.length === 0" class="dropdown-empty">
        Не найдено
      </div>

      <div
        v-for="(option, index) in filteredOptions"
        :key="option.value"
        class="dropdown-item"
        :class="{
          selected: option.value === modelValue,
          highlighted: index === highlightedIndex
        }"
        @mousedown.prevent="selectOption(option)"
        @mouseenter="highlightedIndex = index"
      >
        {{ option.label }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.searchable-select {
  position: relative;
  min-width: 180px;
}

.select-input-wrapper {
  position: relative;
  display: flex;
  align-items: center;
}

.select-input {
  width: 100%;
  padding: 8px 50px 8px 12px;
  border: 1px solid var(--border);
  border-radius: 4px;
  font-size: 14px;
  background: white;
  cursor: pointer;
}

.select-input:focus {
  outline: none;
  border-color: var(--primary);
  cursor: text;
}

.select-input::placeholder {
  color: var(--text-secondary);
}

.clear-btn {
  position: absolute;
  right: 28px;
  background: none;
  border: none;
  font-size: 18px;
  color: var(--text-secondary);
  cursor: pointer;
  padding: 0 4px;
  line-height: 1;
}

.clear-btn:hover {
  color: var(--error);
}

.select-arrow {
  position: absolute;
  right: 10px;
  font-size: 10px;
  color: var(--text-secondary);
  pointer-events: none;
  transition: transform 0.2s;
}

.select-arrow.rotated {
  transform: rotate(180deg);
}

.dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  max-height: 250px;
  overflow-y: auto;
  background: white;
  border: 1px solid var(--border);
  border-top: none;
  border-radius: 0 0 4px 4px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  z-index: 1000;
}

.dropdown-item {
  padding: 8px 12px;
  cursor: pointer;
  font-size: 14px;
  transition: background 0.1s;
}

.dropdown-item:hover,
.dropdown-item.highlighted {
  background: var(--bg);
}

.dropdown-item.selected {
  color: var(--primary);
  font-weight: 500;
}

.dropdown-item.all-item {
  color: var(--text-secondary);
  font-style: italic;
  border-bottom: 1px solid var(--border);
}

.dropdown-empty {
  padding: 12px;
  text-align: center;
  color: var(--text-secondary);
  font-size: 13px;
}

.searchable-select.open .select-input {
  border-radius: 4px 4px 0 0;
}
</style>
