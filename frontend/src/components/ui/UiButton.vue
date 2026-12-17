<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    variant?: 'primary' | 'accent' | 'secondary' | 'ghost' | 'danger'
    size?: 'sm' | 'md' | 'lg'
    loading?: boolean
    disabled?: boolean
    block?: boolean
    type?: 'button' | 'submit'
  }>(),
  { variant: 'secondary', size: 'md', loading: false, disabled: false, block: false, type: 'button' },
)

defineEmits<{ click: [e: MouseEvent] }>()

const cls = computed(() => [
  'ui-btn',
  `ui-btn--${props.variant}`,
  `ui-btn--${props.size}`,
  { 'ui-btn--block': props.block, 'is-loading': props.loading },
])
</script>

<template>
  <button :type="type" :class="cls" :disabled="disabled || loading" @click="$emit('click', $event)">
    <span v-if="loading" class="ui-btn__spinner" aria-hidden="true" />
    <slot />
  </button>
</template>

<style scoped>
.ui-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border-radius: var(--r-pill);
  border: 1px solid transparent;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease),
    opacity var(--dur-1) var(--ease);
}
.ui-btn:active:not(:disabled) {
  transform: scale(0.97);
}
.ui-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.ui-btn--sm {
  height: 32px;
  padding: 0 14px;
  font-size: 14px;
}
.ui-btn--md {
  height: 40px;
  padding: 0 20px;
  font-size: 15px;
}
.ui-btn--lg {
  height: 52px;
  padding: 0 28px;
  font-size: 17px;
}
.ui-btn--block {
  width: 100%;
}
.ui-btn--primary {
  background: var(--cta-bg);
  color: var(--cta-text);
}
.ui-btn--primary:hover:not(:disabled) {
  background: var(--cta-hover);
}
.ui-btn--accent {
  background: var(--accent);
  color: var(--on-accent);
}
.ui-btn--accent:hover:not(:disabled) {
  background: var(--accent-hover);
}
.ui-btn--secondary {
  background: var(--bg-raised-2);
  color: var(--text);
  border-color: var(--hairline);
}
.ui-btn--secondary:hover:not(:disabled) {
  background: var(--bg-active);
}
.ui-btn--ghost {
  background: transparent;
  color: var(--accent);
}
.ui-btn--ghost:hover:not(:disabled) {
  background: var(--accent-soft);
}
.ui-btn--danger {
  background: var(--danger-soft);
  color: var(--danger);
}
.ui-btn--danger:hover:not(:disabled) {
  background: var(--danger);
  color: #fff;
}
.ui-btn__spinner {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 2px solid currentColor;
  border-right-color: transparent;
  animation: ui-spin 0.7s linear infinite;
}
@keyframes ui-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
