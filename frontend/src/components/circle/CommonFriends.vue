<script setup lang="ts">
/** A on the left, B on the right, their common friends gathered in the middle. */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { Route } from 'lucide-vue-next'
import type { CommonFriendsQueryResponse, GraphNode } from '@/types/api'
import { deptColorVar } from '@/utils/palette'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import LatencyPill from '@/components/ui/LatencyPill.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UiButton from '@/components/ui/UiButton.vue'

const props = defineProps<{
  a: GraphNode | null
  b: GraphNode | null
  result: CommonFriendsQueryResponse | null
  loading: boolean
}>()
const emit = defineEmits<{ open: [id: string]; path: [] }>()

const stage = ref<HTMLDivElement | null>(null)
const aEl = ref<HTMLElement | null>(null)
const bEl = ref<HTMLElement | null>(null)
const chipEls = ref<HTMLElement[]>([])
const lines = shallowRef<Array<{ id: string; a: string; b: string }>>([])
const box = ref({ w: 0, h: 0 })
const hot = ref<string | null>(null)
let ro: ResizeObserver | null = null

const friends = computed(() => props.result?.common_friends ?? [])
const flaggedIds = computed(() => {
  const s = new Set<string>()
  for (const n of props.result?.graph.nodes ?? []) if (n.is_anomaly === 1 || n.predicted_anomaly === 1) s.add(n.id)
  return s
})
const nameOf = (n: GraphNode | null) => (n ? n.nickname || n.id : '')
const isFlag = (n: GraphNode | null) => Boolean(n && (n.is_anomaly === 1 || n.predicted_anomaly === 1))

function measure() {
  const st = stage.value
  if (!st || !aEl.value || !bEl.value) {
    lines.value = []
    return
  }
  const sr = st.getBoundingClientRect()
  box.value = { w: sr.width, h: sr.height }
  const ar = aEl.value.getBoundingClientRect()
  const br = bEl.value.getBoundingClientRect()
  const ax = ar.right - sr.left + 6
  const ay = ar.top + ar.height / 2 - sr.top
  const bx = br.left - sr.left - 6
  const by = br.top + br.height / 2 - sr.top
  const out: Array<{ id: string; a: string; b: string }> = []
  for (const el of chipEls.value) {
    if (!el) continue
    const r = el.getBoundingClientRect()
    const cy = r.top + r.height / 2 - sr.top
    const lx = r.left - sr.left + 14
    const rx = r.right - sr.left - 14
    const da = (lx - ax) * 0.55
    const db = (bx - rx) * 0.55
    out.push({
      id: el.dataset.id || '',
      a: `M${ax.toFixed(1)},${ay.toFixed(1)}C${(ax + da).toFixed(1)},${ay.toFixed(1)} ${(lx - da).toFixed(1)},${cy.toFixed(1)} ${lx.toFixed(1)},${cy.toFixed(1)}`,
      b: `M${bx.toFixed(1)},${by.toFixed(1)}C${(bx - db).toFixed(1)},${by.toFixed(1)} ${(rx + db).toFixed(1)},${cy.toFixed(1)} ${rx.toFixed(1)},${cy.toFixed(1)}`,
    })
  }
  lines.value = out
}

watch(
  () => [props.result, props.a, props.b],
  async () => {
    chipEls.value = []
    await nextTick()
    measure()
  },
)
onMounted(() => {
  if (stage.value) {
    ro = new ResizeObserver(() => measure())
    ro.observe(stage.value)
  }
  measure()
})
onBeforeUnmount(() => ro?.disconnect())

function setChip(el: unknown) {
  if (el instanceof HTMLElement && !chipEls.value.includes(el)) chipEls.value.push(el)
}
</script>

<template>
  <div class="cf">
    <header class="cf__head">
      <h2 v-if="result && a && b" class="cf__title">
        {{ nameOf(a) }} 和 {{ nameOf(b) }} 有 <span class="num">{{ friends.length }}</span> 位共同好友
      </h2>
      <h2 v-else class="cf__title cf__title--quiet">共同好友</h2>
      <LatencyPill v-if="result" :ms="result.graph.meta.query_time_ms" />
      <span v-if="loading" class="busy"><span class="spin" aria-hidden="true" />正在查找</span>
    </header>

    <div ref="stage" class="cf__stage" :class="{ 'is-stale': loading && result }">
      <svg v-if="lines.length" class="cf__lines" :width="box.w" :height="box.h" aria-hidden="true">
        <g v-for="l in lines" :key="l.id" :class="{ 'is-hot': hot === l.id }">
          <path :d="l.a" />
          <path :d="l.b" />
        </g>
      </svg>

      <div class="side side--a">
        <template v-if="a">
          <span ref="aEl" class="side__avatar"><PersonAvatar :name="nameOf(a)" :dept="a.department" :size="84" :anomaly="isFlag(a)" /></span>
          <p class="side__name">{{ nameOf(a) }}</p>
          <p class="side__dept"><span class="dot" :style="{ background: deptColorVar(a.department) }" />{{ a.department }}</p>
          <p class="side__id num">{{ a.id }}</p>
        </template>
        <template v-else>
          <span ref="aEl" class="side__ghost" />
          <p class="side__dept">先选第一个人</p>
        </template>
      </div>

      <div class="mid">
        <div v-if="loading && !result" class="sk" aria-hidden="true">
          <span v-for="i in 6" :key="i" class="sk-chip" />
        </div>
        <EmptyState
          v-else-if="!a || !b"
          title="选好两个人，看看他们共同认识谁"
          text="在上方分别选择 A 和 B，然后点“查找共同好友”。"
        />
        <EmptyState
          v-else-if="!result"
          title="点“查找共同好友”开始查询"
          :text="`将在 ${nameOf(a)} 和 ${nameOf(b)} 的好友里找交集。`"
        />
        <EmptyState v-else-if="!friends.length" title="他们没有共同好友" text="两个人的好友圈没有交集，但可能隔着几个人连在一起。">
          <UiButton variant="secondary" @click="emit('path')"><Route :size="16" :stroke-width="1.8" />看看他们之间的最短路径</UiButton>
        </EmptyState>
        <ul v-else class="chips">
          <li v-for="(p, idx) in friends" :key="p.id" class="chips__item" :style="{ '--ci': idx }">
            <button
              :ref="setChip"
              type="button"
              class="chip"
              :data-id="p.id"
              :title="`看 ${p.nickname || p.id} 的社交圈`"
              @mouseenter="hot = p.id"
              @mouseleave="hot = null"
              @focus="hot = p.id"
              @blur="hot = null"
              @click="emit('open', p.id)"
            >
              <PersonAvatar :name="p.nickname || p.id" :dept="p.department" :size="28" :anomaly="flaggedIds.has(p.id)" />
              <span class="chip__name">{{ p.nickname || p.id }}</span>
              <span class="chip__dept"><span class="dot dot--sm" :style="{ background: deptColorVar(p.department) }" />{{ p.department }}</span>
            </button>
          </li>
        </ul>
      </div>

      <div class="side side--b">
        <template v-if="b">
          <span ref="bEl" class="side__avatar"><PersonAvatar :name="nameOf(b)" :dept="b.department" :size="84" :anomaly="isFlag(b)" /></span>
          <p class="side__name">{{ nameOf(b) }}</p>
          <p class="side__dept"><span class="dot" :style="{ background: deptColorVar(b.department) }" />{{ b.department }}</p>
          <p class="side__id num">{{ b.id }}</p>
        </template>
        <template v-else>
          <span ref="bEl" class="side__ghost" />
          <p class="side__dept">再选第二个人</p>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cf {
  padding: 28px 32px 36px;
}
.cf__head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 16px;
}
.cf__title {
  font-size: var(--fs-h2);
  font-weight: 700;
  line-height: 1.2;
}
.cf__title--quiet {
  color: var(--text-2);
  font-weight: 600;
  font-size: var(--fs-h3);
}
.busy {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--text-2);
}
.spin {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 2px solid currentColor;
  border-right-color: transparent;
  animation: cf-spin 0.7s linear infinite;
}
@keyframes cf-spin {
  to {
    transform: rotate(360deg);
  }
}

.cf__stage {
  position: relative;
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr) 180px;
  align-items: center;
  gap: 24px;
  min-height: 380px;
  margin-top: 28px;
  transition: opacity var(--dur-2) var(--ease);
}
.cf__stage.is-stale {
  opacity: 0.55;
}
.cf__lines {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: visible;
}
.cf__lines path {
  fill: none;
  stroke: var(--graph-link-strong);
  stroke-width: 1.2;
  opacity: 0.6;
  transition: opacity var(--dur-1) var(--ease), stroke var(--dur-1) var(--ease);
}
.cf__lines g.is-hot path {
  stroke: var(--accent);
  stroke-width: 2;
  opacity: 1;
  stroke-dasharray: 6 4;
  animation: cf-flow 0.8s linear infinite;
}
@keyframes cf-flow {
  to {
    stroke-dashoffset: -20;
  }
}

.side {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 2px;
}
.side__avatar {
  display: inline-flex;
  border-radius: 50%;
  margin-bottom: 12px;
}
.side__ghost {
  width: 84px;
  height: 84px;
  border-radius: 50%;
  border: 1.5px dashed var(--hairline-strong);
  margin-bottom: 12px;
}
.side__name {
  font-size: 19px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.side__dept {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-small);
  color: var(--text-2);
}
.side__id {
  font-size: 13px;
  color: var(--text-3);
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.dot--sm {
  width: 6px;
  height: 6px;
}

.mid {
  position: relative;
  z-index: 1;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.chips__item {
  animation: cf-chip-in 420ms var(--ease) both;
  animation-delay: calc(min(var(--ci, 0), 14) * 32ms);
}
@keyframes cf-chip-in {
  from {
    opacity: 0;
    transform: translateY(8px) scale(0.96);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  height: 44px;
  padding: 0 16px 0 8px;
  border-radius: var(--r-pill);
  border: 1px solid var(--hairline-strong);
  background: var(--bg-raised-2);
  color: var(--text);
  font-size: var(--fs-small);
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease),
    box-shadow var(--dur-1) var(--ease);
}
.chip:hover {
  background: var(--bg-raised);
  border-color: var(--accent);
  transform: translateY(-2px);
  box-shadow: var(--shadow-tile);
}
.chip:active {
  transform: scale(0.97);
}
.chip__name {
  font-weight: 600;
}
.chip__dept {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  color: var(--text-2);
}

.sk {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
}
.sk-chip {
  width: 150px;
  height: 44px;
  border-radius: var(--r-pill);
  background: var(--bg-active);
  animation: cf-pulse 1.4s var(--ease) infinite alternate;
}
@keyframes cf-pulse {
  from {
    opacity: 0.45;
  }
  to {
    opacity: 1;
  }
}

@media (max-width: 860px) {
  .cf__stage {
    grid-template-columns: 1fr 1fr;
  }
  .mid {
    grid-column: 1 / -1;
    grid-row: 2;
  }
  .cf__lines {
    display: none;
  }
}
</style>
