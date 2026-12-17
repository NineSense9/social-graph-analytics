<script setup lang="ts">
/**
 * Precision Orbital Social Radar (upgraded EgoRings):
 * - 3D glass-orb shading on every node + luminous center medallion with breathing sonar waves
 * - Interactive department sector arcs (hover to preview, click to lock department filter)
 * - Floating relation filter capsule (全部关系 · 仅互关 · 关联异常)
 * - Animated energy-flow highlight paths on hover/filter + smooth ~520ms recenter transition
 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { X } from 'lucide-vue-next'
import type { NHopQueryResponse } from '@/types/api'
import { ANOMALY_TYPES, deptColorVar, type AnomalyTypeKey } from '@/utils/palette'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import LatencyPill from '@/components/ui/LatencyPill.vue'
import { computeEgoLayout, type EgoTarget } from './egoLayout'

const props = defineProps<{
  data: NHopQueryResponse | null
  loading: boolean
}>()
const emit = defineEmits<{ recenter: [id: string] }>()

type FilterMode = 'all' | 'mutual' | 'anomaly'
const filterMode = ref<FilterMode>('all')
const lockedDept = ref<string | null>(null)
const hoveredDept = ref<string | null>(null)

const wrap = ref<HTMLDivElement | null>(null)
const size = ref({ w: 0, h: 0 })
let ro: ResizeObserver | null = null

onMounted(() => {
  if (!wrap.value) return
  const measure = () => {
    if (!wrap.value) return
    const r = wrap.value.getBoundingClientRect()
    if (Math.abs(r.width - size.value.w) > 0.5 || Math.abs(r.height - size.value.h) > 0.5) {
      size.value = { w: r.width, h: r.height }
    }
  }
  measure()
  ro = new ResizeObserver(measure)
  ro.observe(wrap.value)
})

const layout = computed(() => computeEgoLayout(props.data?.graph ?? null, size.value.w, size.value.h))

// ---------------------------------------------------------------- animation
interface Shown extends EgoTarget {
  o: number
  exiting?: boolean
}
const shown = shallowRef<Shown[]>([])
let raf = 0
let lastGraph: unknown = null

const reduceMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

const easeOut = (t: number) => (t >= 1 ? 1 : 1 - Math.pow(2, -10 * t))
const lerp = (a: number, b: number, t: number) => a + (b - a) * t

function animateTo(targets: EgoTarget[], duration: number) {
  cancelAnimationFrame(raf)
  if (duration <= 0 || reduceMotion()) {
    shown.value = targets.map((t) => ({ ...t, o: 1 }))
    return
  }
  const prev = new Map(shown.value.filter((s) => !s.exiting).map((s) => [s.id, s]))
  const nextIds = new Set(targets.map((t) => t.id))
  const exiting = shown.value.filter((s) => !s.exiting && !nextIds.has(s.id))
  const { cx, cy } = layout.value
  const start = performance.now()
  const step = (now: number) => {
    const t = Math.min(1, (now - start) / duration)
    const e = easeOut(t)
    const list: Shown[] = exiting.map((x) => ({ ...x, o: 1 - e, exiting: true }))
    for (const tg of targets) {
      const p = prev.get(tg.id)
      if (p) {
        list.push({ ...tg, x: lerp(p.x, tg.x, e), y: lerp(p.y, tg.y, e), r: lerp(p.r, tg.r, e), o: lerp(p.o, 1, e) })
      } else {
        const sx = cx + (tg.x - cx) * 0.86
        const sy = cy + (tg.y - cy) * 0.86
        list.push({ ...tg, x: lerp(sx, tg.x, e), y: lerp(sy, tg.y, e), o: e })
      }
    }
    shown.value = list
    if (t < 1) raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}

watch(layout, (l) => {
  const g = props.data?.graph ?? null
  if (g !== lastGraph) {
    const first = lastGraph === null || shown.value.length === 0
    lastGraph = g
    lockedDept.value = null
    hoveredDept.value = null
    filterMode.value = 'all'
    animateTo(l.targets, first ? 240 : 520)
  } else {
    animateTo(l.targets, 0)
  }
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  ro?.disconnect()
})

// ---------------------------------------------------------------- drawing
const pos = computed(() => {
  const m = new Map<string, Shown>()
  for (const s of shown.value) if (!s.exiting) m.set(s.id, s)
  return m
})
const centerShown = computed(() => shown.value.find((s) => s.hop === 0 && !s.exiting) ?? null)
const ring1Shown = computed(() => shown.value.filter((s) => s.hop === 1 && !s.exiting))
const ring2Shown = computed(() => shown.value.filter((s) => s.hop === 2 && !s.exiting))
const exitingShown = computed(() => shown.value.filter((s) => s.exiting))

const anomalyInCircle = computed(() => shown.value.filter((s) => !s.exiting && s.hop > 0 && s.anomaly).length)
const mutualInCircle = computed(() => ring1Shown.value.filter((s) => s.rel === 'mutual').length)

const f = (n: number) => n.toFixed(1)
function curve(ax: number, ay: number, bx: number, by: number): string {
  const { cx, cy } = layout.value
  const mx = (ax + bx) / 2
  const my = (ay + by) / 2
  const qx = cx + (mx - cx) * 0.8
  const qy = cy + (my - cy) * 0.8
  return `M${f(ax)},${f(ay)}Q${f(qx)},${f(qy)} ${f(bx)},${f(by)}`
}

const basePaths = computed(() => {
  const c = centerShown.value
  let mutual = ''
  let oneway = ''
  let outer = ''
  if (c) {
    for (const n of ring1Shown.value) {
      const seg = `M${f(c.x)},${f(c.y)}L${f(n.x)},${f(n.y)}`
      if (n.rel === 'mutual') mutual += seg
      else oneway += seg
    }
  }
  const p = pos.value
  for (const [a, b] of layout.value.outerLinks) {
    const na = p.get(a)
    const nb = p.get(b)
    if (na && nb) outer += curve(na.x, na.y, nb.x, nb.y)
  }
  return { mutual, oneway, outer }
})

// ---------------------------------------------------------------- hover & interactive filters
const hovered = ref<string | null>(null)
watch(
  () => props.data,
  () => {
    hovered.value = null
  },
)

const activeDept = computed(() => hoveredDept.value || lockedDept.value)

const highlight = computed(() => {
  const c = centerShown.value
  if (!c) return null
  const p = pos.value
  const L = layout.value

  // Priority 1: Node hover
  const id = hovered.value
  if (id) {
    const n = p.get(id)
    if (!n || n.hop === 0) return null
    const nodes = new Set<string>([id, c.id])
    let solid = ''
    let dashed = ''
    let soft = ''
    const spoke = (m: Shown) => {
      const seg = `M${f(c.x)},${f(c.y)}L${f(m.x)},${f(m.y)}`
      if (m.rel === 'mutual') solid += seg
      else dashed += seg
    }
    if (n.hop === 1) {
      spoke(n)
      for (const b of L.r1to2.get(id) ?? []) {
        const nb = p.get(b)
        if (!nb) continue
        nodes.add(b)
        soft += curve(n.x, n.y, nb.x, nb.y)
      }
    } else {
      for (const a of L.r2to1.get(id) ?? []) {
        const na = p.get(a)
        if (!na) continue
        nodes.add(a)
        solid += curve(na.x, na.y, n.x, n.y)
        spoke(na)
      }
    }
    return { nodes, solid, dashed, soft, color: n.anomaly ? 'var(--danger)' : deptColorVar(n.node.department) }
  }

  // Priority 2: Department sector hover or lock
  if (activeDept.value) {
    const dept = activeDept.value
    const nodes = new Set<string>([c.id])
    let solid = ''
    let dashed = ''
    let soft = ''
    for (const n of ring1Shown.value) {
      if ((n.node.department || '未分组') === dept) {
        nodes.add(n.id)
        const seg = `M${f(c.x)},${f(c.y)}L${f(n.x)},${f(n.y)}`
        if (n.rel === 'mutual') solid += seg
        else dashed += seg
      }
    }
    for (const n of ring2Shown.value) {
      if ((n.node.department || '未分组') === dept) {
        nodes.add(n.id)
        for (const a of L.r2to1.get(n.id) ?? []) {
          const na = p.get(a)
          if (!na) continue
          nodes.add(a)
          soft += curve(na.x, na.y, n.x, n.y)
        }
      }
    }
    return { nodes, solid, dashed, soft, color: deptColorVar(dept) }
  }

  // Priority 3: Filter mode ('mutual' | 'anomaly')
  if (filterMode.value === 'mutual') {
    const nodes = new Set<string>([c.id])
    let solid = ''
    for (const n of ring1Shown.value) {
      if (n.rel === 'mutual') {
        nodes.add(n.id)
        solid += `M${f(c.x)},${f(c.y)}L${f(n.x)},${f(n.y)}`
      }
    }
    return { nodes, solid, dashed: '', soft: '', color: 'var(--accent)' }
  }

  if (filterMode.value === 'anomaly') {
    const nodes = new Set<string>([c.id])
    let solid = ''
    let dashed = ''
    let soft = ''
    for (const n of ring1Shown.value) {
      if (n.anomaly) {
        nodes.add(n.id)
        const seg = `M${f(c.x)},${f(c.y)}L${f(n.x)},${f(n.y)}`
        if (n.rel === 'mutual') solid += seg
        else dashed += seg
      }
    }
    for (const n of ring2Shown.value) {
      if (n.anomaly) {
        nodes.add(n.id)
        for (const a of L.r2to1.get(n.id) ?? []) {
          const na = p.get(a)
          if (!na) continue
          nodes.add(a)
          soft += curve(na.x, na.y, n.x, n.y)
          const seg = `M${f(c.x)},${f(c.y)}L${f(na.x)},${f(na.y)}`
          if (na.rel === 'mutual') solid += seg
          else dashed += seg
        }
      }
    }
    return { nodes, solid, dashed, soft, color: 'var(--danger)' }
  }

  return null
})

const tip = computed(() => {
  const id = hovered.value
  if (!id) return null
  const n = pos.value.get(id)
  const c = centerShown.value
  if (!n || !c || n.hop === 0) return null
  const cname = c.node.nickname || c.id
  let relation = ''
  if (n.hop === 1) {
    relation =
      n.rel === 'mutual' ? '互相关注' : n.rel === 'out' ? `${cname} 单向关注了 TA` : `TA 单向关注了 ${cname}`
  } else {
    const via = (layout.value.r2to1.get(id) ?? []).length
    relation = `通过 ${via} 位共同认识的好友连到 ${cname}`
  }
  const t = n.node.anomaly_type as AnomalyTypeKey
  const anomalyLabel = n.anomaly ? (ANOMALY_TYPES[t]?.label ?? '检测判定为异常') : ''
  const w = size.value.w
  const cardW = 260
  const left = n.x + 16 + cardW > w ? n.x - 16 - cardW : n.x + 16
  const top = Math.max(8, Math.min(size.value.h - 190, n.y - 40))
  return { n, relation, anomalyLabel, left, top }
})

function onEnter(id: string) {
  hovered.value = id
}
function onLeave(id: string) {
  if (hovered.value === id) hovered.value = null
}
function pick(s: Shown) {
  if (s.hop === 0 || s.exiting) return
  hovered.value = null
  emit('recenter', s.id)
}
function toggleDept(dept: string) {
  lockedDept.value = lockedDept.value === dept ? null : dept
}

const nameLabel = (s: Shown) => s.node.nickname || s.id
const centerLabelOpacity = (s: Shown) => Math.max(0, Math.min(1, (s.r - 12) / 18)) * s.o
const dotFill = (s: EgoTarget) => (s.anomaly ? 'var(--danger)' : deptColorVar(s.node.department))
const isDim = (id: string) => Boolean(highlight.value && !highlight.value.nodes.has(id))

const counts = computed(() => {
  const d = props.data?.hop_distribution ?? {}
  const n1 = Number(d['1'] ?? ring1Shown.value.length)
  const n2 = Number(d['2'] ?? ring2Shown.value.length)
  return { n1, n2 }
})
const meta = computed(() => props.data?.graph.meta ?? null)
const ready = computed(() => Boolean(props.data) && size.value.w > 0)
</script>

<template>
  <div class="ego">
    <div ref="wrap" class="ego__stage" :class="{ 'is-hovering': !!highlight }">
      <!-- Floating Top-Left Interactive Filter Bar -->
      <div v-if="ready && layout.center" class="ego__toolbar">
        <div class="ego__pills" role="toolbar" aria-label="社交圈筛选">
          <button
            type="button"
            class="ego-pill"
            :class="{ 'is-active': filterMode === 'all' && !lockedDept }"
            @click="filterMode = 'all'; lockedDept = null"
          >
            全部关系
          </button>
          <button
            type="button"
            class="ego-pill"
            :class="{ 'is-active': filterMode === 'mutual' }"
            @click="lockedDept = null; filterMode = filterMode === 'mutual' ? 'all' : 'mutual'"
          >
            仅互关 <span class="num ego-pill__n">{{ mutualInCircle }}</span>
          </button>
          <button
            v-if="anomalyInCircle > 0"
            type="button"
            class="ego-pill ego-pill--danger"
            :class="{ 'is-active': filterMode === 'anomaly' }"
            @click="lockedDept = null; filterMode = filterMode === 'anomaly' ? 'all' : 'anomaly'"
          >
            <span class="ego-pill__dot" aria-hidden="true" />
            关联异常 <span class="num ego-pill__n">{{ anomalyInCircle }}</span>
          </button>
        </div>

        <button
          v-if="lockedDept"
          type="button"
          class="ego-dept-chip"
          @click="lockedDept = null"
        >
          <span class="dot" :style="{ background: deptColorVar(lockedDept) }" />
          <span>{{ lockedDept }}</span>
          <X :size="13" :stroke-width="2.2" />
        </button>
      </div>

      <span v-if="ready && layout.center && !loading" class="ego__ring-note" aria-hidden="true">
        内圈 1 跳好友 · 外圈 2 跳扩展
      </span>

      <!-- Skeleton while the first result loads -->
      <div v-if="!ready && loading" class="ego__skeleton" aria-hidden="true">
        <span class="sk-ring sk-ring--2" />
        <span class="sk-ring sk-ring--1" />
        <span class="sk-core" />
      </div>

      <svg
        v-if="ready && layout.center"
        class="ego__svg"
        :width="size.w"
        :height="size.h"
        :viewBox="`0 0 ${size.w} ${size.h}`"
        role="img"
        :aria-label="`${layout.center.nickname} 的两层社交圈`"
      >
        <defs>
          <radialGradient id="ego-halo">
            <stop offset="0%" class="halo-stop" :style="{ stopColor: dotFill(layout.targets[0]) }" stop-opacity="0.32" />
            <stop offset="55%" class="halo-stop" :style="{ stopColor: dotFill(layout.targets[0]) }" stop-opacity="0.08" />
            <stop offset="100%" class="halo-stop" :style="{ stopColor: dotFill(layout.targets[0]) }" stop-opacity="0" />
          </radialGradient>

          <!-- 3D Glass Sphere specular sheen overlaid onto every colored node -->
          <radialGradient id="ego-orb-sheen" cx="32%" cy="28%" r="72%">
            <stop offset="0%" stop-color="#ffffff" stop-opacity="0.68" />
            <stop offset="38%" stop-color="#ffffff" stop-opacity="0.12" />
            <stop offset="72%" stop-color="#000000" stop-opacity="0" />
            <stop offset="100%" stop-color="#000000" stop-opacity="0.34" />
          </radialGradient>

          <filter id="ego-soft-glow" x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="2.6" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        <!-- Ambient breathing center aura + precision guides -->
        <circle class="halo" :cx="layout.cx" :cy="layout.cy" :r="layout.r1 * 1.16" fill="url(#ego-halo)" />
        <circle class="guide" :cx="layout.cx" :cy="layout.cy" :r="layout.r1" />
        <circle class="guide" :cx="layout.cx" :cy="layout.cy" :r="layout.r2" />
        <circle
          class="guide-orbit"
          :cx="layout.cx"
          :cy="layout.cy"
          :r="layout.r2 + 12"
          :style="{ transformOrigin: `${layout.cx}px ${layout.cy}px` }"
        />

        <!-- Interactive Department sectors on the outer edge -->
        <g class="sectors">
          <g
            v-for="s in layout.sectors"
            :key="s.dept"
            class="sector"
            :class="{
              'is-active': activeDept === s.dept,
              'is-dim': activeDept != null && activeDept !== s.dept,
            }"
            tabindex="0"
            role="button"
            :aria-label="`筛选 ${s.dept}（${s.count} 人）`"
            @mouseenter="hoveredDept = s.dept"
            @mouseleave="hoveredDept = null"
            @click="toggleDept(s.dept)"
            @keydown.enter.prevent="toggleDept(s.dept)"
          >
            <path class="sector-hit" :d="s.arc" />
            <path class="sector-arc" :d="s.arc" :style="{ stroke: deptColorVar(s.dept) }" />
            <text
              v-if="s.label.show"
              class="sector-label"
              :x="s.label.x"
              :y="s.label.y"
              :text-anchor="s.label.anchor"
              :style="{ fill: deptColorVar(s.dept) }"
            >
              {{ s.dept }}<tspan class="sector-count num" dx="6">{{ s.count }}</tspan>
            </text>
          </g>
        </g>

        <!-- Links -->
        <path class="link-outer" :d="basePaths.outer" />
        <path class="link-spoke" :d="basePaths.mutual" />
        <path class="link-spoke link-spoke--oneway" :d="basePaths.oneway" />

        <!-- Illuminated active relation energy flow -->
        <g v-if="highlight" class="hl" :style="{ stroke: highlight.color }" filter="url(#ego-soft-glow)">
          <path class="hl-soft" :d="highlight.soft" />
          <path class="hl-solid" :d="highlight.solid" />
          <path class="hl-solid hl-flow" :d="highlight.solid" />
          <path class="hl-solid hl-dashed" :d="highlight.dashed" />
        </g>

        <!-- Nodes leaving the picture -->
        <g class="exiting" aria-hidden="true">
          <circle
            v-for="s in exitingShown"
            :key="`x-${s.id}`"
            :cx="s.x"
            :cy="s.y"
            :r="s.hop === 0 ? 7 : s.r"
            :opacity="s.o * 0.8"
            :style="{ fill: dotFill(s) }"
          />
        </g>

        <!-- Ring 2 -->
        <g
          v-for="s in ring2Shown"
          :key="s.id"
          class="node node--r2"
          :transform="`translate(${f(s.x)},${f(s.y)})`"
          :opacity="s.o"
          @mouseenter="onEnter(s.id)"
          @mouseleave="onLeave(s.id)"
          @click="pick(s)"
        >
          <g class="node__body" :class="{ 'is-dim': isDim(s.id) }">
            <circle v-if="s.anomaly" class="node__sonar" :r="s.r + 3.5" />
            <circle v-if="s.anomaly" class="node__ring" :r="s.r + 3" />
            <circle class="node__dot" :r="s.r" :style="{ fill: dotFill(s) }" />
            <circle class="node__sheen" :r="s.r" fill="url(#ego-orb-sheen)" />
            <circle class="node__hit" :r="s.r + 5" />
          </g>
        </g>

        <!-- Ring 1 -->
        <g
          v-for="s in ring1Shown"
          :key="s.id"
          class="node node--r1"
          :transform="`translate(${f(s.x)},${f(s.y)})`"
          :opacity="s.o"
          tabindex="0"
          role="button"
          :aria-label="`${nameLabel(s)}，${s.node.department}，点击以 TA 为中心`"
          @mouseenter="onEnter(s.id)"
          @mouseleave="onLeave(s.id)"
          @focus="onEnter(s.id)"
          @blur="onLeave(s.id)"
          @click="pick(s)"
          @keydown.enter.prevent="pick(s)"
        >
          <g class="node__body" :class="{ 'is-dim': isDim(s.id), 'is-hot': hovered === s.id }">
            <circle v-if="s.anomaly" class="node__sonar" :r="s.r + 4.5" />
            <circle v-if="s.anomaly" class="node__ring" :r="s.r + 3.5" />
            <circle class="node__dot" :r="s.r" :style="{ fill: dotFill(s) }" />
            <circle class="node__sheen" :r="s.r" fill="url(#ego-orb-sheen)" />
            <circle class="node__hit" :r="s.r + 6" />
          </g>
        </g>

        <!-- Center sculpted medallion -->
        <g
          v-if="centerShown"
          class="center"
          :transform="`translate(${f(centerShown.x)},${f(centerShown.y)})`"
          :opacity="centerShown.o"
        >
          <circle
            class="center__pulse"
            :r="centerShown.r + 9"
            :style="{ stroke: dotFill(centerShown) }"
          />
          <circle v-if="centerShown.anomaly" class="node__ring" :r="centerShown.r + 5" />
          <circle
            class="center__disc"
            :r="centerShown.r"
            :style="{ fill: dotFill(centerShown) }"
            filter="url(#ego-soft-glow)"
          />
          <circle class="node__sheen" :r="centerShown.r" fill="url(#ego-orb-sheen)" />
          <text class="center__initial" dy="0.36em" :opacity="centerLabelOpacity(centerShown)">
            {{ nameLabel(centerShown).slice(0, 1).toUpperCase() }}
          </text>
          <text class="center__name" :y="centerShown.r + 22" :opacity="centerLabelOpacity(centerShown)">
            {{ nameLabel(centerShown) }}
          </text>
        </g>
      </svg>

      <p v-if="ready && layout.center && layout.targets.length === 1" class="ego__lonely">
        TA 还没有任何关注关系
      </p>

      <!-- Hover card -->
      <Transition name="tip">
        <div v-if="tip" class="tip" :style="{ left: `${tip.left}px`, top: `${tip.top}px` }" role="tooltip">
          <div class="tip__head">
            <PersonAvatar :name="nameLabel(tip.n)" :dept="tip.n.node.department" :size="36" :anomaly="tip.n.anomaly" />
            <div class="tip__who">
              <p class="tip__name">{{ nameLabel(tip.n) }}</p>
              <p class="tip__id num">{{ tip.n.id }}</p>
            </div>
          </div>
          <p class="tip__line">
            <span class="dot" :style="{ background: deptColorVar(tip.n.node.department) }" />
            {{ tip.n.node.department || '未分组' }}
          </p>
          <p class="tip__line">
            {{ tip.n.hop === 1 ? '第 1 圈 · 直接好友' : '第 2 圈 · 好友的好友' }}
            <span class="dim">·</span>
            <span class="num">连接数 {{ tip.n.node.degree }}</span>
          </p>
          <p class="tip__line tip__rel">{{ tip.relation }}</p>
          <p v-if="tip.anomalyLabel" class="tip__line tip__danger">{{ tip.anomalyLabel }}</p>
          <p class="tip__hint">点击，以 TA 为中心重排圆环</p>
        </div>
      </Transition>

      <span v-if="loading && ready" class="ego__busy" aria-live="polite">
        <span class="spin" aria-hidden="true" />正在载入
      </span>
    </div>

    <footer class="ego__foot">
      <div class="ego__counts">
        <template v-if="data">
          <span class="num">{{ counts.n1 }}</span> 位好友
          <span class="dim">·</span>
          <span class="num">{{ counts.n2 }}</span> 位好友的好友
          <LatencyPill :ms="meta?.query_time_ms" />
          <span v-if="meta?.truncated" class="dim trunc">仅显示前 {{ meta.returned_nodes }} 人</span>
        </template>
        <span v-else class="sk-line" aria-hidden="true" />
      </div>
      <ul class="legend">
        <li><svg width="24" height="8" aria-hidden="true"><line x1="1" y1="4" x2="23" y2="4" class="lg-solid" /></svg>互相关注</li>
        <li><svg width="24" height="8" aria-hidden="true"><line x1="1" y1="4" x2="23" y2="4" class="lg-dashed" /></svg>单向关注</li>
        <li>
          <svg width="16" height="16" aria-hidden="true">
            <circle cx="8" cy="8" r="6.5" class="lg-ring" /><circle cx="8" cy="8" r="3.6" class="lg-dot" />
          </svg>
          异常账号
        </li>
      </ul>
    </footer>
  </div>
</template>

<style scoped>
.ego {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.ego__stage {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}
.ego__svg {
  position: absolute;
  inset: 0;
  display: block;
  font-family: var(--font);
}

/* Floating top-left filter capsule */
.ego__toolbar {
  position: absolute;
  top: 14px;
  left: 16px;
  z-index: 3;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.ego__pills {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border-radius: var(--r-pill);
  background: var(--nav-bg);
  backdrop-filter: saturate(180%) blur(16px);
  -webkit-backdrop-filter: saturate(180%) blur(16px);
  border: 1px solid var(--hairline);
}
.ego-pill {
  height: 28px;
  padding: 0 11px;
  border: 0;
  border-radius: var(--r-pill);
  background: transparent;
  color: var(--text-2);
  font-size: 12.5px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease);
}
.ego-pill:hover {
  color: var(--text);
  background: var(--bg-hover);
}
.ego-pill.is-active {
  background: var(--bg-active);
  color: var(--text);
  font-weight: 600;
}
.ego-pill--danger.is-active {
  background: var(--danger-soft);
  color: var(--danger);
}
.ego-pill__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--danger);
}
.ego-pill__n {
  opacity: 0.72;
  font-size: 11.5px;
}

.ego-dept-chip {
  height: 30px;
  padding: 0 10px 0 11px;
  border-radius: var(--r-pill);
  border: 1px solid var(--hairline-strong);
  background: var(--nav-bg);
  backdrop-filter: blur(14px);
  color: var(--text);
  font-size: 12.5px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.ego-dept-chip:hover {
  background: var(--bg-active);
}

.halo {
  pointer-events: none;
  transform-box: fill-box;
  transform-origin: center;
  animation: ego-halo-breathe 4.4s ease-in-out infinite;
}
@keyframes ego-halo-breathe {
  0%,
  100% {
    transform: scale(0.95);
    opacity: 0.84;
  }
  50% {
    transform: scale(1.06);
    opacity: 1;
  }
}
:root[data-theme='light'] .halo {
  opacity: 0.48;
}
.guide {
  fill: none;
  stroke: var(--hairline-strong);
  stroke-width: 1;
  stroke-opacity: 0.75;
}
.guide-orbit {
  fill: none;
  stroke: var(--hairline);
  stroke-width: 1;
  stroke-dasharray: 2 10;
  pointer-events: none;
  animation: ego-orbit-spin 88s linear infinite;
}
@keyframes ego-orbit-spin {
  to {
    transform: rotate(360deg);
  }
}
.ego__ring-note {
  position: absolute;
  top: 18px;
  right: 18px;
  z-index: 2;
  font-size: 12px;
  color: var(--text-3);
  pointer-events: none;
}

/* Interactive department sectors */
.sector {
  cursor: pointer;
  outline: none;
  transition: opacity var(--dur-2) var(--ease);
}
.sector.is-dim {
  opacity: 0.25;
}
.sector-hit {
  fill: none;
  stroke: transparent;
  stroke-width: 18;
}
.sector-arc {
  fill: none;
  stroke-width: 3.5;
  stroke-linecap: round;
  opacity: 0.85;
  transition:
    stroke-width var(--dur-1) var(--ease),
    opacity var(--dur-1) var(--ease);
}
.sector:hover .sector-arc,
.sector.is-active .sector-arc {
  stroke-width: 5.5;
  opacity: 1;
}
.sector-label {
  font-size: 13.5px;
  font-weight: 600;
}
.sector-count {
  fill: var(--text-3);
  font-weight: 500;
  font-size: 12.5px;
}

.link-outer {
  fill: none;
  stroke: var(--graph-link);
  stroke-width: 1;
  transition: opacity var(--dur-2) var(--ease);
}
.link-spoke {
  fill: none;
  stroke: var(--graph-link-strong);
  stroke-width: 1.25;
  opacity: 0.65;
  transition: opacity var(--dur-2) var(--ease);
}
.link-spoke--oneway {
  stroke-dasharray: 3 4;
}
.is-hovering .link-outer {
  opacity: 0.22;
}
.is-hovering .link-spoke {
  opacity: 0.16;
}
.hl path {
  fill: none;
  stroke-linecap: round;
  pointer-events: none;
}
.hl-solid {
  stroke-width: 2;
  stroke-opacity: 0.68;
}
.hl-flow {
  stroke-width: 2.2;
  stroke-opacity: 1;
  stroke-dasharray: 10 26;
  animation: ego-energy-flow 1.2s linear infinite;
}
.hl-dashed {
  stroke-width: 1.9;
  stroke-dasharray: 5 5;
  animation: ego-dash-flow 0.9s linear infinite;
}
@keyframes ego-energy-flow {
  to {
    stroke-dashoffset: -72;
  }
}
@keyframes ego-dash-flow {
  to {
    stroke-dashoffset: -20;
  }
}
.hl-soft {
  stroke-width: 1.15;
  opacity: 0.6;
}

.node {
  cursor: pointer;
  outline: none;
}
.node__body {
  transition: opacity var(--dur-2) var(--ease), transform var(--dur-1) var(--ease);
}
.node__body.is-dim {
  opacity: 0.18;
}
.node__body.is-hot {
  transform: scale(1.38);
}
.node--r2:hover .node__body {
  transform: scale(1.6);
}
.node:focus-visible .node__dot {
  stroke: var(--accent);
  stroke-width: 2.5;
}
.node__dot {
  stroke: var(--bg-raised);
  stroke-width: 1;
}
.node__sheen {
  pointer-events: none;
}
.node__ring {
  fill: none;
  stroke: var(--danger);
  stroke-width: 1.4;
}
.node__sonar {
  fill: none;
  stroke: var(--danger);
  stroke-width: 1.1;
  transform-box: fill-box;
  transform-origin: center;
  animation: ego-sonar-ring 2.6s ease-out infinite;
}
@keyframes ego-sonar-ring {
  0% {
    transform: scale(0.92);
    stroke-opacity: 0.72;
  }
  100% {
    transform: scale(1.95);
    stroke-opacity: 0;
  }
}
.node__hit {
  fill: transparent;
}
.exiting circle {
  pointer-events: none;
}

.center {
  pointer-events: none;
}
.center__pulse {
  fill: none;
  stroke-width: 1.4;
  transform-box: fill-box;
  transform-origin: center;
  animation: ego-center-sonar 3.2s ease-out infinite;
}
@keyframes ego-center-sonar {
  0% {
    transform: scale(0.88);
    stroke-opacity: 0.55;
  }
  100% {
    transform: scale(1.38);
    stroke-opacity: 0;
  }
}
.center__disc {
  stroke: var(--bg-raised);
  stroke-width: 2.5;
}
.center__initial {
  fill: var(--on-accent);
  font-size: 25px;
  font-weight: 700;
  text-anchor: middle;
}
.center__name {
  fill: var(--text);
  font-size: 16px;
  font-weight: 650;
  text-anchor: middle;
  paint-order: stroke;
  stroke: var(--bg-raised);
  stroke-width: 5px;
  stroke-linejoin: round;
}

.ego__lonely {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 18%;
  text-align: center;
  color: var(--text-2);
  font-size: var(--fs-small);
}

/* Hover card */
.tip {
  position: absolute;
  z-index: 4;
  width: 260px;
  padding: 14px 16px;
  border-radius: var(--r-card);
  background: var(--nav-bg);
  backdrop-filter: saturate(180%) blur(18px);
  -webkit-backdrop-filter: saturate(180%) blur(18px);
  border: 1px solid var(--hairline-strong);
  box-shadow: var(--shadow-pop);
  pointer-events: none;
}
.tip__head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.tip__name {
  font-weight: 600;
  font-size: 16.5px;
  line-height: 1.25;
}
.tip__id {
  font-size: 12.5px;
  color: var(--text-3);
}
.tip__line {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: var(--text-2);
  line-height: 1.55;
}
.tip__rel {
  color: var(--text);
}
.tip__danger {
  color: var(--danger);
  font-weight: 600;
}
.tip__hint {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--hairline);
  font-size: 12.5px;
  color: var(--text-3);
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.tip-enter-active,
.tip-leave-active {
  transition: opacity var(--dur-1) var(--ease), transform var(--dur-1) var(--ease);
}
.tip-enter-from,
.tip-leave-to {
  opacity: 0;
  transform: translateY(4px);
}

.ego__busy {
  position: absolute;
  top: 14px;
  right: 16px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 30px;
  padding: 0 12px;
  border-radius: var(--r-pill);
  background: var(--bg-raised-2);
  border: 1px solid var(--hairline);
  font-size: 13px;
  color: var(--text-2);
}
.spin {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 2px solid currentColor;
  border-right-color: transparent;
  animation: ego-spin 0.7s linear infinite;
}
@keyframes ego-spin {
  to {
    transform: rotate(360deg);
  }
}

/* Skeleton */
.ego__skeleton {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
}
.sk-ring,
.sk-core {
  grid-area: 1 / 1;
  border-radius: 50%;
  animation: sk-pulse 1.4s var(--ease) infinite alternate;
}
.sk-ring {
  border: 1px dashed var(--hairline-strong);
}
.sk-ring--2 {
  width: min(74%, 440px);
  aspect-ratio: 1;
}
.sk-ring--1 {
  width: min(40%, 240px);
  aspect-ratio: 1;
  animation-delay: 0.2s;
}
.sk-core {
  width: 60px;
  height: 60px;
  background: var(--bg-active);
}
@keyframes sk-pulse {
  from {
    opacity: 0.45;
  }
  to {
    opacity: 1;
  }
}

/* Footer */
.ego__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 20px;
  padding: 12px 24px 14px;
  border-top: 1px solid var(--hairline);
}
.ego__counts {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 15px;
  color: var(--text-2);
}
.ego__counts .num {
  color: var(--text);
  font-weight: 600;
}
.ego__counts :deep(.latency) {
  margin-left: 6px;
}
.trunc {
  font-size: 12.5px;
}
.sk-line {
  display: block;
  width: 200px;
  height: 14px;
  border-radius: 7px;
  background: var(--bg-active);
}
.legend {
  display: flex;
  gap: 16px;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 12.5px;
  color: var(--text-2);
}
.legend li {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.lg-solid,
.lg-dashed {
  stroke: var(--text-2);
  stroke-width: 1.5;
}
.lg-dashed {
  stroke-dasharray: 3 4;
}
.lg-ring {
  fill: none;
  stroke: var(--danger);
  stroke-width: 1.5;
}
.lg-dot {
  fill: var(--danger);
}
</style>
