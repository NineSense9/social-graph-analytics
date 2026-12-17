<script setup lang="ts">
/**
 * Department chord diagram (upgraded):
 * - Defaults to a clean department-only view so real cross-community ties shine
 *   with two-color linearGradient silk ribbons instead of being buried under anomaly mass-edges.
 * - Offers a one-click toggle to overlay anomaly infiltration (540 cross-dept edges, 32.6x normal).
 * - Hovering an arc, ribbon, or Top-5 pair row spotlights the exact matching silk threads + live readout.
 */
import { computed, ref, watch } from 'vue'
import { chord, ribbon, type Chord, type ChordGroup, type ChordSubgroup } from 'd3-chord'
import { arc } from 'd3-shape'
import { descending } from 'd3-array'
import { Sparkles } from 'lucide-vue-next'
import Segmented from '@/components/ui/Segmented.vue'
import type { GraphEdge, GraphNode } from '@/types/api'
import { deptColorVar, deptSlot } from '@/utils/palette'

const props = defineProps<{
  nodes: GraphNode[]
  edges: GraphEdge[]
}>()

const ANOMALY = '异常账号'
const R_IN = 178
const R_OUT = 194

type ChordMode = 'clean' | 'anomaly'
const mode = ref<ChordMode>('clean')
const modeOptions: Array<{ label: string; value: ChordMode }> = [
  { label: '纯净院系往来', value: 'clean' },
  { label: '叠加异常渗透', value: 'anomaly' },
]

const hoverGroup = ref<number | null>(null)
const hoverPair = ref<[number, number] | null>(null)

const hasAnomalyData = computed(() => props.nodes.some((n) => n.is_anomaly === 1))
watch(hasAnomalyData, (has) => {
  if (!has) mode.value = 'clean'
})

const model = computed(() => {
  const deptSet = new Set<string>()
  props.nodes.forEach((n) => {
    if (n.is_anomaly !== 1) deptSet.add(n.department || '未分组')
  })
  const depts = [...deptSet].sort((a, b) => deptSlot(a) - deptSlot(b) || a.localeCompare(b, 'zh'))
  const hasAnomaly = hasAnomalyData.value
  const includeAnomaly = hasAnomaly && mode.value === 'anomaly'
  const groups = includeAnomaly ? [...depts, ANOMALY] : depts

  const allGroups = hasAnomaly ? [...depts, ANOMALY] : depts
  const allIndex = new Map(allGroups.map((g, i) => [g, i]))
  const allGroupOf = new Map<string, number>()
  props.nodes.forEach((n) => {
    const g = n.is_anomaly === 1 ? ANOMALY : n.department || '未分组'
    const i = allIndex.get(g)
    if (i != null) allGroupOf.set(n.id, i)
  })

  const fullK = allGroups.length
  const fullMatrix = Array.from({ length: fullK }, () => new Array<number>(fullK).fill(0))
  let totalEdges = 0
  let cleanCrossTotal = 0
  let allCrossTotal = 0

  for (const e of props.edges) {
    const a = allGroupOf.get(e.source)
    const b = allGroupOf.get(e.target)
    if (a == null || b == null) continue
    totalEdges++
    if (a === b) continue
    fullMatrix[a][b] += 1
    fullMatrix[b][a] += 1
    allCrossTotal++
    if (allGroups[a] !== ANOMALY && allGroups[b] !== ANOMALY) {
      cleanCrossTotal++
    }
  }

  const k = groups.length
  const matrix = Array.from({ length: k }, (_, i) =>
    Array.from({ length: k }, (_, j) => fullMatrix[i][j]),
  )

  const layout = chord()
    .padAngle(includeAnomaly ? 0.05 : 0.07)
    .sortSubgroups(descending)
  const chords = k > 1 && matrix.some((row) => row.some((v) => v > 0)) ? layout(matrix) : null

  // Ranked cross-department pairs among real departments
  const pairs: Array<{ a: string; b: string; count: number; ia: number; ib: number }> = []
  for (let i = 0; i < depts.length; i++) {
    for (let j = i + 1; j < depts.length; j++) {
      if (fullMatrix[i][j] > 0) {
        pairs.push({ a: depts[i], b: depts[j], count: fullMatrix[i][j], ia: i, ib: j })
      }
    }
  }
  pairs.sort((x, y) => y.count - x.count)
  const maxPair = pairs[0]?.count || 1

  // Anomaly penetration summary
  let anomalyCross = 0
  let anomalyCount = 0
  let normalCross = 0
  const normalCount = props.nodes.filter((n) => n.is_anomaly !== 1).length
  if (hasAnomaly) {
    const ai = allIndex.get(ANOMALY)!
    anomalyCross = fullMatrix[ai].reduce((s, v) => s + v, 0)
    anomalyCount = props.nodes.filter((n) => n.is_anomaly === 1).length
  }
  for (let i = 0; i < depts.length; i++) {
    for (let j = i + 1; j < depts.length; j++) normalCross += fullMatrix[i][j] * 2
  }
  const normalPer = normalCount ? normalCross / normalCount : 0
  const anomalyPer = anomalyCount ? anomalyCross / anomalyCount : 0
  const ratio = normalPer > 0 ? anomalyPer / normalPer : 0

  return {
    depts,
    groups,
    matrix,
    chords,
    pairs: pairs.slice(0, 5),
    maxPair,
    cleanCrossTotal,
    allCrossTotal,
    totalEdges,
    hasAnomaly,
    includeAnomaly,
    anomalyCross,
    anomalyCount,
    normalPer,
    anomalyPer,
    ratio,
  }
})

const arcGen = arc<ChordGroup>().innerRadius(R_IN).outerRadius(R_OUT).cornerRadius(5)
const ribbonGen = ribbon<Chord, ChordSubgroup>().radius(R_IN - 8).padAngle(0.012)

function groupColor(i: number): string {
  const g = model.value.groups[i]
  return g === ANOMALY ? 'var(--danger)' : deptColorVar(g)
}

const arcs = computed(() => {
  const c = model.value.chords
  if (!c) return []
  return c.groups.map((g) => {
    const mid = (g.startAngle + g.endAngle) / 2
    const lr = R_OUT + 22
    const x = Math.sin(mid) * lr
    const y = -Math.cos(mid) * lr
    const name = model.value.groups[g.index]
    const anchor = Math.abs(Math.sin(mid)) < 0.2 ? 'middle' : mid < Math.PI ? 'start' : 'end'
    const dy = Math.cos(mid) > 0.88 ? -6 : Math.cos(mid) < -0.88 ? 14 : 5
    const totalOut = model.value.matrix[g.index].reduce((s, v) => s + v, 0)
    return {
      index: g.index,
      d: arcGen(g) ?? '',
      color: groupColor(g.index),
      name,
      totalOut,
      x,
      y: y + dy,
      anchor,
    }
  })
})

const ribbons = computed(() => {
  const c = model.value.chords
  if (!c) return []
  return [...c].map((ch) => {
    const s = ch.source.index
    const t = ch.target.index
    const sMid = (ch.source.startAngle + ch.source.endAngle) / 2
    const tMid = (ch.target.startAngle + ch.target.endAngle) / 2
    const x1 = Math.sin(sMid) * (R_IN - 8)
    const y1 = -Math.cos(sMid) * (R_IN - 8)
    const x2 = Math.sin(tMid) * (R_IN - 8)
    const y2 = -Math.cos(tMid) * (R_IN - 8)
    const anomaly = model.value.groups[s] === ANOMALY || model.value.groups[t] === ANOMALY
    const key = `${mode.value}-${s}-${t}`
    return {
      key,
      gradId: `chord-grad-${key}`,
      s,
      t,
      x1,
      y1,
      x2,
      y2,
      sColor: groupColor(s),
      tColor: groupColor(t),
      anomaly,
      d: (ribbonGen(ch) as unknown as string) ?? '',
      value: model.value.matrix[s][t],
      label: `${model.value.groups[s]} ↔ ${model.value.groups[t]}：${model.value.matrix[s][t]} 段关注`,
    }
  })
})

function ribbonState(r: { s: number; t: number; anomaly: boolean }) {
  if (hoverPair.value) {
    const [a, b] = hoverPair.value
    const match = (r.s === a && r.t === b) || (r.s === b && r.t === a)
    return match ? 'is-on' : 'is-off'
  }
  if (hoverGroup.value != null) {
    return r.s === hoverGroup.value || r.t === hoverGroup.value ? 'is-on' : 'is-off'
  }
  return r.anomaly ? 'is-anom-idle' : ''
}

function isArcDim(idx: number) {
  if (hoverPair.value) {
    return idx !== hoverPair.value[0] && idx !== hoverPair.value[1]
  }
  if (hoverGroup.value != null) {
    return idx !== hoverGroup.value
  }
  return false
}

const activeReadout = computed(() => {
  const m = model.value
  if (hoverPair.value) {
    const [a, b] = hoverPair.value
    const count = m.matrix[a]?.[b] ?? 0
    return {
      title: `${m.groups[a]} ↔ ${m.groups[b]}`,
      value: `${count} 段跨院关注`,
      danger: m.groups[a] === ANOMALY || m.groups[b] === ANOMALY,
    }
  }
  if (hoverGroup.value != null) {
    const idx = hoverGroup.value
    const gName = m.groups[idx]
    const total = m.matrix[idx]?.reduce((s, v) => s + v, 0) ?? 0
    return {
      title: gName,
      value: `跨社群连接 ${total} 段`,
      danger: gName === ANOMALY,
    }
  }
  if (m.includeAnomaly) {
    return {
      title: '含异常跨院渗透全景',
      value: `共 ${m.allCrossTotal} 段跨组连接 · 异常占 ${m.allCrossTotal ? Math.round((m.anomalyCross / m.allCrossTotal) * 100) : 0}%`,
      danger: true,
    }
  }
  return {
    title: '纯净院系跨圈脉络',
    value: `共 ${m.cleanCrossTotal} 段正常跨院关注 · 悬停弧段或丝带查看明细`,
    danger: false,
  }
})

function clearHover() {
  hoverGroup.value = null
  hoverPair.value = null
}

function toggleOverlay() {
  clearHover()
  mode.value = mode.value === 'clean' ? 'anomaly' : 'clean'
}
</script>

<template>
  <div class="chord-wrap">
    <div class="chord tile">
      <div class="chord__bar">
        <span class="chord__readout" :class="{ 'is-danger': activeReadout.danger }">
          <strong class="chord__readout-title">{{ activeReadout.title }}</strong>
          <span class="chord__readout-val num">{{ activeReadout.value }}</span>
        </span>
        <Segmented v-if="model.hasAnomaly" v-model="mode" :options="modeOptions" size="sm" />
      </div>

      <svg
        v-if="model.chords"
        viewBox="-320 -238 640 476"
        class="chord__svg"
        role="img"
        aria-label="院系之间的关注关系弦图"
        @mouseleave="clearHover"
      >
        <defs>
          <linearGradient
            v-for="r in ribbons"
            :id="r.gradId"
            :key="r.gradId"
            gradientUnits="userSpaceOnUse"
            :x1="r.x1"
            :y1="r.y1"
            :x2="r.x2"
            :y2="r.y2"
          >
            <stop offset="0%" :style="{ stopColor: r.sColor }" />
            <stop offset="100%" :style="{ stopColor: r.tColor }" />
          </linearGradient>
        </defs>

        <!-- Subtle optical guide ring inside arcs -->
        <circle class="chord__guide" cx="0" cy="0" :r="R_IN - 8" />

        <g class="chord__ribbons">
          <path
            v-for="r in ribbons"
            :key="r.key"
            :d="r.d"
            class="ribbon"
            :class="ribbonState(r)"
            :style="{ fill: `url(#${r.gradId})` }"
            @mouseenter="hoverPair = [r.s, r.t]"
            @mouseleave="hoverPair = null"
          >
            <title>{{ r.label }}</title>
          </path>
        </g>

        <g
          v-for="a in arcs"
          :key="`${mode}-${a.index}`"
          class="chord__group"
          :class="{ 'is-dim': isArcDim(a.index) }"
          tabindex="0"
          @mouseenter="hoverPair = null; hoverGroup = a.index"
          @focus="hoverPair = null; hoverGroup = a.index"
          @blur="clearHover"
        >
          <path :d="a.d" :style="{ fill: a.color }" class="arc" />
          <text
            :x="a.x"
            :y="a.y"
            :text-anchor="a.anchor"
            class="arc__label"
            :class="{ 'arc__label--danger': a.name === '异常账号' }"
          >
            {{ a.name }}
          </text>
        </g>
      </svg>
      <p v-else class="chord__empty muted">当前数据集暂无跨院系关注关系。</p>
    </div>

    <div class="pairs">
      <h3 class="pairs__title">正常院系往来 Top 5</h3>
      <ol class="pairs__list">
        <li
          v-for="(p, i) in model.pairs"
          :key="p.a + p.b"
          class="pair"
          :class="{
            'is-hot':
              (hoverPair && ((hoverPair[0] === p.ia && hoverPair[1] === p.ib) || (hoverPair[0] === p.ib && hoverPair[1] === p.ia))) ||
              hoverGroup === p.ia ||
              hoverGroup === p.ib,
          }"
          @mouseenter="hoverGroup = null; hoverPair = [p.ia, p.ib]"
          @mouseleave="clearHover"
        >
          <div class="pair__top">
            <span class="pair__rank num">0{{ i + 1 }}</span>
            <span class="pair__names">
              <span class="pair__dot" :style="{ background: deptColorVar(p.a) }" />{{ p.a }}
              <span class="pair__and">↔</span>
              <span class="pair__dot" :style="{ background: deptColorVar(p.b) }" />{{ p.b }}
            </span>
            <span class="pair__count num">{{ p.count }}</span>
          </div>
          <div class="pair__meter" aria-hidden="true">
            <span
              class="pair__meter-fill"
              :style="{
                width: `${Math.round((p.count / model.maxPair) * 100)}%`,
                background: `linear-gradient(90deg, ${deptColorVar(p.a)}, ${deptColorVar(p.b)})`,
              }"
            />
          </div>
        </li>
      </ol>
      <p v-if="!model.pairs.length" class="muted">还没有跨院系的关注关系。</p>

      <div v-if="model.hasAnomaly && model.anomalyCount > 0" class="anom-callout tile">
        <div class="anom-callout__head">
          <span class="anom-callout__badge">
            <Sparkles :size="13" :stroke-width="2.1" />
            异常跨院渗透对比
          </span>
          <button type="button" class="anom-callout__btn" @click="toggleOverlay">
            {{ mode === 'anomaly' ? '返回纯净院系' : '在弦图中叠加查看' }}
          </button>
        </div>
        <p class="anom-callout__body num">
          <strong>{{ model.anomalyCount }}</strong> 个异常账号向各院系伸出了
          <strong>{{ model.anomalyCross }}</strong> 段跨院关系，平均每个
          <strong>{{ model.anomalyPer.toFixed(1) }}</strong> 段<template v-if="model.ratio >= 1.5">，是普通同学的
          <strong class="is-danger">{{ model.ratio.toFixed(1) }} 倍</strong></template>。
        </p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chord-wrap {
  display: grid;
  grid-template-columns: minmax(0, 7.2fr) minmax(0, 4.8fr);
  gap: var(--s-6);
  align-items: center;
}
.chord {
  padding: 18px 22px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.chord__bar {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--hairline);
}
.chord__readout {
  display: inline-flex;
  align-items: baseline;
  gap: 10px;
  min-width: 0;
}
.chord__readout-title {
  font-size: 14.5px;
  font-weight: 600;
  color: var(--text);
}
.chord__readout.is-danger .chord__readout-title {
  color: var(--danger);
}
.chord__readout-val {
  font-size: 13px;
  color: var(--text-2);
}

.chord__svg {
  width: 100%;
  height: clamp(320px, 47vh, 450px);
  margin-top: 6px;
  overflow: visible;
}
.chord__guide {
  fill: none;
  stroke: var(--hairline);
  stroke-width: 1;
  stroke-dasharray: 2 6;
}
.ribbon {
  fill-opacity: 0.44;
  stroke: transparent;
  stroke-width: 0;
  cursor: pointer;
  transition:
    fill-opacity var(--dur-2) var(--ease),
    stroke-opacity var(--dur-2) var(--ease),
    filter var(--dur-2) var(--ease);
}
:root[data-theme='light'] .ribbon:not(.is-on):not(.is-off) {
  fill-opacity: 0.36;
}
.ribbon.is-anom-idle {
  fill-opacity: 0.24;
}
:root[data-theme='light'] .ribbon.is-anom-idle:not(.is-on):not(.is-off) {
  fill-opacity: 0.24;
}
.ribbon.is-on,
:root[data-theme='light'] .ribbon.is-on {
  fill-opacity: 0.92;
  stroke: var(--text);
  stroke-opacity: 0.16;
  stroke-width: 1px;
  filter: saturate(1.18);
}
.ribbon.is-off,
:root[data-theme='light'] .ribbon.is-off {
  fill-opacity: 0.045;
  stroke-opacity: 0;
}
.chord__group {
  cursor: pointer;
  outline: none;
  transition: opacity var(--dur-2) var(--ease);
}
.chord__group.is-dim {
  opacity: 0.3;
}
.arc {
  transition: filter var(--dur-2) var(--ease);
}
.chord__group:hover .arc {
  filter: brightness(1.16);
}
.arc__label {
  font-size: 13.5px;
  font-weight: 600;
  fill: var(--text);
}
.arc__label--danger {
  fill: var(--danger);
}
.chord__empty {
  padding: var(--s-8) 0;
}

.pairs__title {
  font-size: 19px;
  font-weight: 650;
  letter-spacing: -0.015em;
}
.pairs__list {
  list-style: none;
  margin: 14px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.pair {
  padding: 10px 12px;
  margin: 0 -12px;
  border-radius: 14px;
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
.pair__top {
  display: grid;
  grid-template-columns: 28px 1fr auto;
  align-items: center;
  gap: 8px;
}
.pair__rank {
  color: var(--text-3);
  font-size: 13px;
  font-weight: 600;
}
.pair__names {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  font-size: 15px;
  font-weight: 500;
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
  margin: 0 5px;
  font-size: 13px;
}
.pair__count {
  font-weight: 700;
  font-size: 17px;
}
.pair__meter {
  margin-top: 7px;
  margin-left: 36px;
  height: 3.5px;
  border-radius: var(--r-pill);
  background: var(--bg-active);
  overflow: hidden;
}
.pair__meter-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  opacity: 0.85;
  transition: width 600ms var(--ease);
}

.anom-callout {
  margin-top: 16px;
  padding: 15px 18px;
  border-radius: 18px;
  background-image:
    radial-gradient(ellipse 85% 90% at 0% 0%, var(--danger-soft), transparent 72%),
    var(--tile-sheen);
  border-color: color-mix(in srgb, var(--danger) 24%, var(--hairline));
}
.anom-callout__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.anom-callout__badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--danger);
}
.anom-callout__btn {
  border: 1px solid var(--hairline-strong);
  background: var(--bg-raised-2);
  color: var(--text);
  border-radius: var(--r-pill);
  height: 28px;
  padding: 0 12px;
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease);
}
.anom-callout__btn:hover {
  background: var(--bg-active);
  border-color: var(--danger);
}
.anom-callout__body {
  margin-top: 8px;
  font-size: 14px;
  line-height: 1.65;
  color: var(--text-2);
}
.anom-callout__body strong {
  color: var(--text);
  font-weight: 600;
}
.anom-callout__body strong.is-danger {
  color: var(--danger);
}

@media (max-width: 960px) {
  .chord-wrap {
    grid-template-columns: 1fr;
  }
}
</style>
