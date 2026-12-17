<script setup lang="ts">
/**
 * “六度分隔” visual: one row per hop. Each row's bar starts where the previous
 * hop's reach ended (waterfall), is split by department, and the right column
 * shows cumulative reach — so the eye reads the reach growing hop by hop.
 */
import { computed } from 'vue'
import { deptColorVar } from '@/utils/palette'
import type { GraphNode } from '@/types/api'

const props = defineProps<{
  distribution: Record<string, number>
  nodes: GraphNode[]
  /** Everyone else in the network (node_count − 1). */
  population: number
  hops: number
}>()

interface Seg {
  dept: string
  count: number
  share: number // of this hop
}
interface Row {
  hop: number
  count: number
  start: number // % of population before this hop
  width: number // % of population this hop adds
  cumPct: number
  segs: Seg[]
}

const rows = computed<Row[]>(() => {
  const pop = Math.max(1, props.population)
  let cum = 0
  const out: Row[] = []
  for (let h = 1; h <= props.hops; h++) {
    const count = Number(props.distribution[String(h)] ?? 0)
    const byDept = new Map<string, number>()
    for (const n of props.nodes) {
      if (n.hop_distance === h) {
        const k = n.department || '未分组'
        byDept.set(k, (byDept.get(k) ?? 0) + 1)
      }
    }
    const sampled = [...byDept.values()].reduce((s, v) => s + v, 0)
    const segs = [...byDept.entries()]
      .sort((x, y) => y[1] - x[1])
      .map(([dept, c]) => ({
        dept,
        // scale if the backend truncated the node list
        count: sampled ? Math.round((c / sampled) * count) : 0,
        share: sampled ? c / sampled : 0,
      }))
    const start = (cum / pop) * 100
    cum += count
    out.push({ hop: h, count, start, width: (count / pop) * 100, cumPct: (cum / pop) * 100, segs })
  }
  return out
})

const legend = computed(() => {
  const totals = new Map<string, number>()
  rows.value.forEach((r) => r.segs.forEach((s) => totals.set(s.dept, (totals.get(s.dept) ?? 0) + s.count)))
  return [...totals.entries()].sort((x, y) => y[1] - x[1]).map(([dept, count]) => ({ dept, count }))
})

const TICKS = [
  { at: 0, label: '0' },
  { at: 25, label: '25%' },
  { at: 50, label: '50%' },
  { at: 75, label: '75%' },
  { at: 100, label: '全网' },
]

function pct(v: number): string {
  if (v > 0 && v < 1) return '<1%'
  return `${Math.round(v)}%`
}
</script>

<template>
  <div class="wf">
    <div class="wf__scale" aria-hidden="true">
      <span />
      <div class="wf__ticks">
        <span v-for="t in TICKS" :key="t.at" :style="{ left: `${t.at}%` }">{{ t.label }}</span>
      </div>
      <span />
    </div>

    <div v-for="(r, idx) in rows" :key="r.hop" class="wf__row" :style="{ '--ri': idx }">
      <div class="wf__label">
        <span class="wf__hop">第 {{ r.hop }} 步</span>
        <span class="wf__count num">{{ r.count }}<small> 人</small></span>
      </div>

      <div class="wf__track">
        <span class="wf__grid" style="left: 25%" />
        <span class="wf__grid" style="left: 50%" />
        <span class="wf__grid" style="left: 75%" />
        <span v-if="r.start > 0" class="wf__before" :style="{ width: `${r.start}%` }" />
        <div class="wf__bar" :class="{ 'wf__bar--first': r.start === 0 }" :style="{ left: `${r.start}%`, width: `${Math.max(r.width, r.count ? 0.6 : 0)}%` }">
          <span
            v-for="s in r.segs"
            :key="s.dept"
            class="wf__seg"
            :style="{ flexGrow: s.share, background: deptColorVar(s.dept) }"
            :title="`第 ${r.hop} 步 · ${s.dept} · ${s.count} 人`"
          >
            <span v-if="r.width * s.share >= 3.2" class="wf__seg-n num">{{ s.count }}</span>
          </span>
        </div>
      </div>

      <div class="wf__cum">
        <span class="wf__cum-n num">{{ pct(r.cumPct) }}</span>
        <span class="wf__cum-l">累计触达</span>
      </div>
    </div>

    <div class="wf__legend">
      <span v-for="l in legend" :key="l.dept" class="wf__legend-item">
        <span class="wf__dot" :style="{ background: deptColorVar(l.dept) }" />
        {{ l.dept }} <span class="num dim">{{ l.count }}</span>
      </span>
    </div>
  </div>
</template>

<style scoped>
.wf {
  --label-w: 132px;
  --cum-w: 104px;
  display: flex;
  flex-direction: column;
  gap: var(--s-4);
}
.wf__scale,
.wf__row {
  display: grid;
  grid-template-columns: var(--label-w) minmax(0, 1fr) var(--cum-w);
  gap: var(--s-5);
  align-items: center;
}
.wf__ticks {
  position: relative;
  height: 18px;
  font-size: 13px;
  line-height: 18px;
  color: var(--text-3);
}
.wf__ticks span {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  white-space: nowrap;
}
.wf__ticks span:first-child {
  transform: none;
}
.wf__ticks span:last-child {
  transform: translateX(-100%);
}
.wf__label {
  display: flex;
  flex-direction: column;
  line-height: 1.15;
}
.wf__hop {
  font-size: var(--fs-small);
  color: var(--text-2);
  font-weight: 500;
}
.wf__count {
  font-size: 30px;
  font-weight: 650;
  letter-spacing: var(--track-tight);
}
.wf__count small {
  font-size: 15px;
  font-weight: 500;
  color: var(--text-2);
}
.wf__track {
  position: relative;
  height: 48px;
  border-radius: 12px;
  background: var(--bg-inset);
  overflow: hidden;
}
:root[data-theme='light'] .wf__track {
  background: var(--bg-raised-2);
}
.wf__grid {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 1px;
  background: var(--hairline);
}
.wf__before {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  background: var(--bg-active);
  transition: width var(--dur-3) var(--ease);
}
.wf__bar {
  position: absolute;
  top: 0;
  bottom: 0;
  display: flex;
  gap: 2px;
  border-radius: 0 12px 12px 0;
  overflow: hidden;
  transform-origin: left center;
  animation: wf-grow 580ms var(--ease) both;
  animation-delay: calc(var(--ri, 0) * 85ms);
  transition:
    left var(--dur-3) var(--ease),
    width var(--dur-3) var(--ease);
}
@keyframes wf-grow {
  from {
    opacity: 0;
    transform: scaleX(0.15);
  }
  to {
    opacity: 1;
    transform: scaleX(1);
  }
}
.wf__bar--first {
  border-radius: 12px;
}
.wf__seg {
  flex-basis: 0;
  min-width: 2px;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.16) 0%, rgba(255, 255, 255, 0) 55%);
  transition: filter var(--dur-1) var(--ease);
}
.wf__seg:hover {
  filter: brightness(1.1);
}
.wf__seg-n {
  font-size: 14px;
  font-weight: 650;
  color: var(--on-accent);
  white-space: nowrap;
}
.wf__cum {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  line-height: 1.15;
}
.wf__cum-n {
  font-size: 30px;
  font-weight: 650;
  letter-spacing: var(--track-tight);
}
.wf__cum-l {
  font-size: 13px;
  color: var(--text-2);
}
.wf__legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s-2) var(--s-5);
  padding-left: calc(var(--label-w) + var(--s-5));
  font-size: var(--fs-small);
  color: var(--text-2);
}
.wf__legend-item {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.wf__dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
}
@media (max-width: 900px) {
  .wf {
    --label-w: 96px;
    --cum-w: 80px;
  }
  .wf__legend {
    padding-left: 0;
  }
}
</style>
