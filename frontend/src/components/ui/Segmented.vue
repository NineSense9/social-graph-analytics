<script setup lang="ts" generic="T extends string | number">
/** Apple-style segmented control. */
defineProps<{
  options: Array<{ label: string; value: T; tourId?: string }>
  size?: 'sm' | 'md'
}>()
const model = defineModel<T>({ required: true })
</script>

<template>
  <div class="seg" :class="`seg--${size ?? 'md'}`" role="tablist">
    <button
      v-for="opt in options"
      :key="String(opt.value)"
      type="button"
      role="tab"
      class="seg__item"
      :class="{ 'is-active': model === opt.value }"
      :aria-selected="model === opt.value"
      :data-tour="opt.tourId"
      @click="model = opt.value"
    >
      {{ opt.label }}
    </button>
  </div>
</template>

<style scoped>
.seg {
  display: inline-flex;
  padding: 3px;
  gap: 2px;
  border-radius: var(--r-pill);
  background: var(--bg-raised-2);
  border: 1px solid var(--hairline);
}
.seg__item {
  border: 0;
  background: transparent;
  color: var(--text-2);
  border-radius: var(--r-pill);
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease);
}
.seg--md .seg__item {
  height: 34px;
  padding: 0 16px;
  font-size: 15px;
}
.seg--sm .seg__item {
  height: 28px;
  padding: 0 12px;
  font-size: 13px;
}
.seg__item:hover {
  color: var(--text);
}
.seg__item.is-active {
  background: var(--bg-raised);
  color: var(--text);
  font-weight: 600;
  box-shadow:
    0 1px 2px rgba(0, 0, 0, 0.12),
    0 0 0 1px var(--hairline);
}
:root[data-theme='dark'] .seg__item.is-active {
  background: var(--bg-active);
  box-shadow: none;
}
</style>
