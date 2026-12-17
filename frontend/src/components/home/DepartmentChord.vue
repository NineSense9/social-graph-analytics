<script setup lang="ts">
/**
 * Department chord diagram: arcs = departments (+ the anomaly accounts as one red arc),
 * ribbons = cross-department follow relations in either direction.
 */
import { computed, ref } from 'vue'
import { chord, ribbon, type Chord, type ChordGroup, type ChordSubgroup } from 'd3-chord'
import { arc } from 'd3-shape'
import { descending } from 'd3-array'
import type { GraphEdge, GraphNode } from '@/types/api'
import { deptColorVar, deptSlot } from '@/utils/palette'

const props = defineProps<{
  nodes: GraphNode[]
  edges: GraphEdge[]
}>()

const ANOMALY = '异常账号'
const R_IN = 196
const R_OUT = 212

const hover = ref<number | null>(null)

const model = computed(() => {
  const deptSet = new Set<string>()
  props.nodes.forEach((n) => {
    if (n.is_anomaly !== 1) deptSet.add(n.department || '未分组')
  })
  const depts = [...deptSet].sort((a, b) => deptSlot(a) - deptSlot(b) || a.localeCompare(b, 'zh'))
  const hasAnomaly = props.nodes.some((n) => n.is_anomaly === 1)
  const groups = hasAnomaly ? [...depts, ANOMALY] : depts
  const index = new Map(groups.map((g, i) => [g, i]))
  const groupOf = new Map<string, number>()
  props.nodes.forEach((n) => {
    const g = n.is_anomaly === 1 ? ANOMALY : n.department || '未分组'
    const i = index.get(g)
    if (i != null) groupOf.set(n.id, i)
  })

  const k = groups.length
  const matrix = Array.from({ length: k }, () => new Array<number>(k).fill(0))
  let crossTotal = 0
  let total = 0
  for (const e of props.edges) {
    const a = groupOf.get(e.source)
    const b = groupOf.get(e.target)
    if (a == null || b == null) continue
    total++
    if (a === b) continue
    matrix[a][b] += 1
    matrix[b][a] += 1
    crossTotal++
  }

  const layout = chord().padAngle(0.04).sortSubgroups(descending)
  const chords = k > 1 ? layout(matrix) : null

  // Ranked cross-department pairs among real departments
  const pairs: Array<{ a: string; b: string; count: number }> = []
  for (let i = 0; i < depts.length; i++)
    for (let j = i + 1; j < depts.length; j++) {
      if (matrix[i][j] > 0) pairs.push({ a: depts[i], b: depts[j], count: matrix[i][j] })
    }
  pairs.sort((x, y) => y.count - x.count)

  // Anomaly reach vs. ordinary students
  let anomalyCross = 0
  let anomalyCount = 0
  let normalCross = 0
  let normalCount = 0
  if (hasAnomaly) {
    const ai = index.get(ANOMALY)!
    anomalyCross = matrix[ai].reduce((s, v) => s + v, 0)
    anomalyCount = props.nodes.filter((n) => n.is_anomaly === 1).length
  }
  normalCount = props.nodes.filter((n) => n.is_anomaly !== 1).length
  for (let i = 0; i < depts.length; i++)
    for (let j = i + 1; j < depts.length; j++) normalCross += matrix[i][j] * 2

  return {
    depts,
    groups,
    matrix,
    chords,
    pairs: pairs.slice(0, 5),
    crossTotal,
    total,
    hasAnomaly,
    anomalyCross,
    anomalyCount,
    normalPer: normalCount ? normalCross / normalCount : 0,
    anomalyPer: anomalyCount ? anomalyCross / anomalyCount : 0,
  }
})

const arcGen = arc<ChordGroup>().innerRadius(R_IN).outerRadius(R_OUT).cornerRadius(2)
const ribbonGen = ribbon<Chord, ChordSubgroup>().radius(R_IN - 2).padAngle(0.004)

function groupColor(i: number): string {
  const g = model.value.groups[i]
  return g === ANOMALY ? 'var(--danger)' : deptColorVar(g)
}

const arcs = computed(() => {
  const c = model.value.chords
  if (!c) return []
  return c.groups.map((g) => {
    const mid = (g.startAngle + g.endAngle) / 2
    const lr = R_OUT + 18
    const x = Math.sin(mid) * lr
    const y = -Math.cos(mid) * lr
    const name = model.value.groups[g.index]
    const anchor = Math.abs(Math.sin(mid)) < 0.18 ? 'middle' : mid < Math.PI ? 'start' : 'end'
    const dy = Math.cos(mid) > 0.9 ? -4 : Math.cos(mid) < -0.9 ? 14 : 5
    return {
      index: g.index,
      d: arcGen(g) ?? '',
      color: groupColor(g.index),
      name,
      x,
      y: y + dy,
      anchor,
      wide: g.endAngle - g.startAngle > 0.12,
    }
  })
})

const ribbons = computed(() => {
  const c = model.value.chords
  if (!c) return []
  return [...c].map((ch) => {
    const s = ch.source.index
    const t = ch.target.index
    const anomaly = model.value.groups[s] === ANOMALY || model.value.groups[t] === ANOMALY
    const colorIdx = anomaly ? model.value.groups.indexOf(ANOMALY) : s
    return {
      key: `${s}-${t}`,
      s,
      t,
      d: (ribbonGen(ch) as unknown as string) ?? '',
      color: groupColor(colorIdx),
      value: model.value.matrix[s][t],
      label: `${model.value.groups[s]} 和 ${model.value.groups[t]}：${model.value.matrix[s][t]} 段关注`,
    }
  })
})

function ribbonState(r: { s: number; t: number }) {
  if (hover.value == null) return ''
  return r.s === hover.value || r.t === hover.value ? 'is-on' : 'is-off'
}

const takeaway = computed(() => {
  const m = model.value
  const top = m.pairs[0]
  const parts: string[] = []
  if (top) parts.push(`走得最近的是${top.a}和${top.b}，彼此之间有 ${top.count} 段关注。`)
  if (m.total) parts.push(`跨院关系占全部关系的 ${Math.round((m.crossTotal / m.total) * 100)}%。`)
  if (m.hasAnomaly && m.anomalyCount && m.normalPer > 0) {
    const ratio = m.anomalyPer / m.normalPer
    parts.push(
      `${m.anomalyCount} 个异常账号向各院系伸出了 ${m.anomalyCross} 段关系，平均每个 ${m.anomalyPer.toFixed(1)} 段${
        ratio >= 1.5 ? `，是普通同学的 ${ratio.toFixed(1)} 倍` : ''
      }。`,
    )
  }
  return parts.join('')
})
</script>

<template>
  <div class="chord-wrap">
    <div class="chord tile">
      <svg
        v-if="model.chords"
        viewBox="-360 -262 720 524"
        class="chord__svg"
        role="img"
        aria-label="院系之间的关注关系弦图"
        @mouseleave="hover = null"
      >
        <g class="chord__ribbons">
          <path
            v-for="r in ribbons"
            :key="r.key"
            :d="r.d"
            class="ribbon"
            :class="ribbonState(r)"
            :style="{ fill: r.color }"
          >
            <title>{{ r.label }}</title>
          </path>
        </g>
        <g
          v-for="a in arcs"
          :key="a.index"
          class="chord__group"
          :class="{ 'is-dim': hover != null && hover !== a.index }"
          @mouseenter="hover = a.index"
          @focus="hover = a.index"
          @blur="hover = null"
          tabindex="0"
        >
          <path :d="a.d" :style="{ fill: a.color }" class="arc" />
          <text :x="a.x" :y="a.y" :text-anchor="a.anchor" class="arc__label" :class="{ 'arc__label--danger': a.name === '异常账号' }">
            {{ a.name }}
          </text>
        </g>
      </svg>
      <p v-else class="chord__empty muted">只有一个院系，没有跨院关系可画。</p>
    </div>

    <div class="pairs">
      <h3 class="pairs__title">关注往来最多的五对院系</h3>
      <ol class="pairs__list">
        <li
          v-for="(p, i) in model.pairs"
          :key="p.a + p.b"
          class="pair"
          :class="{ 'is-hot': hover === model.groups.indexOf(p.a) || hover === model.groups.indexOf(p.b) }"
          @mouseenter="hover = model.groups.indexOf(p.a)"
          @mouseleave="hover = null"
        >
          <span class="pair__rank num">{{ i + 1 }}</span>
          <span class="pair__names">
            <span class="pair__dot" :style="{ background: deptColorVar(p.a) }" />{{ p.a }}
            <span class="pair__and">和</span>
            <span class="pair__dot" :style="{ background: deptColorVar(p.b) }" />{{ p.b }}
          </span>
          <span class="pair__count num">{{ p.count }}</span>
        </li>
      </ol>
      <p v-if="!model.pairs.length" class="muted">还没有跨院系的关注关系。</p>
      <p class="pairs__takeaway">{{ takeaway }}</p>
    </div>
  </div>
</template>

<style scoped>
.chord-wrap {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
  gap: var(--s-6);
  align-items: center;
}
.chord {
  padding: var(--s-5);
  display: grid;
  place-items: center;
  min-height: 420px;
}
.chord__svg {
  width: 100%;
  height: auto;
  max-height: 600px;
  overflow: visible;
}
.ribbon {
  fill-opacity: 0.42;
  transition: fill-opacity var(--dur-2) var(--ease);
}
:root[data-theme='light'] .ribbon {
  fill-opacity: 0.32;
}
.ribbon.is-on {
  fill-opacity: 0.82;
}
.ribbon.is-off {
  fill-opacity: 0.05;
}
.chord__group {
  cursor: default;
  outline: none;
  transition: opacity var(--dur-2) var(--ease);
}
.chord__group.is-dim {
  opacity: 0.4;
}
.arc__label {
  font-size: 15px;
  font-weight: 500;
  fill: var(--text);
}
.arc__label--danger {
  fill: var(--danger);
}
.chord__empty {
  padding: var(--s-8) 0;
}
.pairs__title {
  font-size: var(--fs-h3);
  font-weight: 600;
  letter-spacing: -0.01em;
}
.pairs__list {
  list-style: none;
  margin: var(--s-4) 0 0;
  padding: 0;
}
.pair {
  display: grid;
  grid-template-columns: 28px 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 14px 10px;
  margin: 0 -10px;
  border-radius: 12px;
  border-bottom: 1px solid var(--hairline);
  font-size: var(--fs-body);
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.pair:hover,
.pair.is-hot {
  background: var(--bg-hover);
  transform: translateX(4px);
}
.pair:last-child {
  border-bottom: 0;
}
.pair__rank {
  color: var(--text-3);
  font-size: var(--fs-small);
}
.pair__names {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}
.pair__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-right: 4px;
  display: inline-block;
}
.pair__and {
  color: var(--text-3);
  margin: 0 6px;
}
.pair__count {
  font-weight: 600;
  font-size: 19px;
}
.pairs__takeaway {
  margin-top: var(--s-5);
  font-size: var(--fs-small);
  line-height: 1.7;
  color: var(--text-2);
}
@media (max-width: 960px) {
  .chord-wrap {
    grid-template-columns: 1fr;
  }
}
</style>
