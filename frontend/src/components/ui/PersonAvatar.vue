<script setup lang="ts">
import { computed } from 'vue'
import { deptColorVar } from '@/utils/palette'

const props = withDefaults(
  defineProps<{
    name?: string
    dept?: string
    size?: number
    anomaly?: boolean
  }>(),
  { name: '', dept: '', size: 36, anomaly: false },
)

const initial = computed(() => (props.name || '?').trim().slice(0, 1).toUpperCase())
const style = computed(() => ({
  width: `${props.size}px`,
  height: `${props.size}px`,
  fontSize: `${Math.round(props.size * 0.42)}px`,
  background: props.anomaly ? 'var(--danger)' : deptColorVar(props.dept),
}))
</script>

<template>
  <span class="avatar" :class="{ 'avatar--anomaly': anomaly }" :style="style" aria-hidden="true">{{ initial }}</span>
</template>

<style scoped>
.avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border-radius: 50%;
  color: #fff;
  font-weight: 600;
  line-height: 1;
  user-select: none;
}
.avatar--anomaly {
  box-shadow:
    0 0 0 2px var(--bg-raised),
    0 0 0 4px var(--danger);
}
</style>
