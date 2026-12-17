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
const outerStyle = computed(() => ({
  width: `${props.size}px`,
  height: `${props.size}px`,
  fontSize: `${Math.round(props.size * (props.anomaly ? 0.38 : 0.42))}px`,
  padding: props.anomaly ? `${props.size >= 56 ? 3 : 2.5}px` : undefined,
}))
const coreStyle = computed(() => ({
  background: props.anomaly ? 'var(--danger)' : deptColorVar(props.dept),
}))
</script>

<template>
  <span class="avatar" :class="{ 'avatar--anomaly': anomaly }" :style="outerStyle" aria-hidden="true">
    <span class="avatar__core" :style="coreStyle">{{ initial }}</span>
  </span>
</template>

<style scoped>
.avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  flex-shrink: 0;
  border-radius: 50%;
  user-select: none;
}
.avatar--anomaly {
  border: 1.5px solid var(--danger);
}
.avatar__core {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  border-radius: 50%;
  color: #fff;
  font-weight: 600;
  line-height: 1;
}
</style>
