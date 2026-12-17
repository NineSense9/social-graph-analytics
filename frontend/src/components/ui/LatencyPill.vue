<script setup lang="ts">
import { Timer } from 'lucide-vue-next'
defineProps<{ ms: number | null | undefined; label?: string }>()
</script>

<template>
  <span v-if="ms !== null && ms !== undefined" class="latency num">
    <Timer :size="14" :stroke-width="2" />
    <span v-if="label" class="latency__label">{{ label }}</span>
    {{ Number(ms).toFixed(1) }} ms
  </span>
</template>

<style scoped>
.latency {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 12px;
  border-radius: var(--r-pill);
  background: var(--success-soft);
  color: var(--success);
  font-size: 13px;
  font-weight: 600;
}
.latency__label {
  font-weight: 500;
  opacity: 0.85;
}
</style>
