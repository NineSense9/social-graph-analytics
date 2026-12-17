<script setup lang="ts">
/** Compact person pill: avatar + name (+ “互关” tag). Click opens that user's circle. */
import { useRouter } from 'vue-router'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'

const props = withDefaults(
  defineProps<{
    id: string
    name: string
    dept?: string
    anomaly?: boolean
    mutual?: boolean
    hint?: string
  }>(),
  { dept: '', anomaly: false, mutual: false, hint: '' },
)

const router = useRouter()
function open() {
  router.push({ path: '/circle', query: { user: props.id } })
}
</script>

<template>
  <button
    type="button"
    class="chip"
    :title="`${name}（${id}）${dept ? ' · ' + dept : ''}${hint ? ' · ' + hint : ''} — 点击查看社交圈`"
    @click="open"
  >
    <PersonAvatar :name="name" :dept="dept" :size="28" :anomaly="anomaly" />
    <span class="chip__name">{{ name }}</span>
    <span v-if="mutual" class="chip__tag">互关</span>
  </button>
</template>

<style scoped>
.chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  padding: 0 14px 0 5px;
  border-radius: var(--r-pill);
  border: 1px solid var(--hairline);
  background: var(--bg-raised-2);
  color: var(--text);
  font-size: var(--fs-small);
  font-weight: 500;
  cursor: pointer;
  max-width: 100%;
  transition:
    background-color var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.chip:hover {
  background: var(--bg-active);
  border-color: var(--hairline-strong);
}
.chip:active {
  transform: scale(0.97);
}
.chip__name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.chip__tag {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 7px;
  border-radius: var(--r-pill);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
}
</style>
