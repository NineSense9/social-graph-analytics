<script setup lang="ts">
/**
 * Hero constellation: the real network drawn with force-graph (2D canvas),
 * clustered by department around an ellipse on the right of the viewport.
 * Anomaly accounts get no department pull, so they drift between clusters.
 * The settle-in from the centre is the page's single authored moment.
 */
import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import ForceGraph from 'force-graph'
import { forceCollide, forceX, forceY } from 'd3-force'
import type { GraphEdge, GraphNode } from '@/types/api'
import { deptSlot, useThemeColors, withAlpha } from '@/utils/palette'
import { prefersReducedMotion } from './useInView'

const props = defineProps<{
  nodes: GraphNode[]
  edges: GraphEdge[]
}>()

const emit = defineEmits<{ ready: [] }>()

interface SimNode {
  id: string
  g: GraphNode
  dept: string
  anomaly: boolean
  r: number
  ax: number
  ay: number
  x?: number
  y?: number
  vx?: number
  vy?: number
  index?: number
}
interface SimLink {
  source: string | SimNode
  target: string | SimNode
  cross: boolean
  anomaly: boolean
  particle: boolean
}

const router = useRouter()
const colors = useThemeColors()

const host = ref<HTMLDivElement | null>(null)
const tip = ref<HTMLDivElement | null>(null)
const hovered = shallowRef<SimNode | null>(null)
const tipText = ref({ name: '', dept: '', degree: 0, anomaly: false })

let fg: ForceGraph<SimNode, SimLink> | null = null
let simNodes: SimNode[] = []
let depts: string[] = []
let adjacency = new Map<string, Set<string>>()
let center = { x: 0, y: 0 }
let fxForce: ReturnType<typeof forceX<SimNode>> | null = null
let fyForce: ReturnType<typeof forceY<SimNode>> | null = null
let io: IntersectionObserver | null = null
let resizeTimer: ReturnType<typeof setTimeout> | null = null

// Per-frame cluster geometry (centroid + radius), computed in the pre-render hook.
const clusterGeo = new Map<string, { x: number; y: number; r: number; n: number }>()

function nodeId(end: string | SimNode): string {
  return typeof end === 'object' ? end.id : end
}

function nodeColor(n: SimNode): string {
  return n.anomaly ? colors.value.danger : colors.value.dept(n.dept)
}

/** Department anchors on an ellipse in the right ~65% of the hero (graph coords: 0,0 = canvas centre). */
function computeAnchors(width: number, height: number) {
  const nav = 56
  const narrow = width < 820
  const regionLeft = narrow ? 0 : Math.min(width * 0.46, 540)
  const regionW = width - regionLeft
  const cxScreen = regionLeft + regionW / 2
  const top = nav + 28
  const bottom = height - 84
  const cyScreen = (top + bottom) / 2
  const rx = Math.max(120, regionW / 2 - (narrow ? 80 : 120))
  const ry = Math.max(120, (bottom - top) / 2 - 78)
  center = { x: cxScreen - width / 2, y: cyScreen - height / 2 }

  const n = depts.length
  const anchors = new Map<string, { x: number; y: number }>()
  const start = -Math.PI / 2 - (n > 1 ? (Math.PI * 2) / n : 0)
  depts.forEach((d, i) => {
    if (n === 1) {
      anchors.set(d, { ...center })
      return
    }
    const a = start + (i / n) * Math.PI * 2
    anchors.set(d, { x: center.x + Math.cos(a) * rx, y: center.y + Math.sin(a) * ry })
  })
  for (const sn of simNodes) {
    const a = anchors.get(sn.dept)
    if (sn.anomaly || !a) {
      sn.ax = center.x
      sn.ay = center.y
    } else {
      sn.ax = a.x
      sn.ay = a.y
    }
  }
}

function buildData() {
  const maxDeg = Math.max(1, ...props.nodes.map((n) => n.degree || 0))
  const deptSet = new Set<string>()
  props.nodes.forEach((n) => {
    if (n.is_anomaly !== 1) deptSet.add(n.department || '未分组')
  })
  depts = [...deptSet].sort((a, b) => deptSlot(a) - deptSlot(b) || a.localeCompare(b, 'zh'))

  simNodes = props.nodes.map((g) => {
    const anomaly = g.is_anomaly === 1
    const base = 1.8 + Math.sqrt(Math.max(0, g.degree || 0)) * 0.78
    const r = Math.min(anomaly ? 9.5 : 8.5, base * (maxDeg > 120 ? 0.8 : 1)) + (anomaly ? 0.9 : 0)
    return { id: g.id, g, dept: g.department || '未分组', anomaly, r, ax: 0, ay: 0 }
  })
  const byId = new Map(simNodes.map((n) => [n.id, n]))

  adjacency = new Map()
  const links: SimLink[] = []
  props.edges.forEach((e, i) => {
    const s = byId.get(e.source)
    const t = byId.get(e.target)
    if (!s || !t || s === t) return
    if (!adjacency.has(s.id)) adjacency.set(s.id, new Set())
    if (!adjacency.has(t.id)) adjacency.set(t.id, new Set())
    adjacency.get(s.id)!.add(t.id)
    adjacency.get(t.id)!.add(s.id)
    links.push({
      source: s.id,
      target: t.id,
      cross: s.dept !== t.dept,
      anomaly: s.anomaly || t.anomaly,
      particle: false,
    })
    void i
  })
  // A handful of links carry a slow particle — enough for life, not a light show.
  const step = Math.max(1, Math.floor(links.length / 34))
  links.forEach((l, i) => {
    if (i % step === Math.floor(step / 2)) l.particle = true
  })
  return { nodes: simNodes, links }
}

function isDimmed(n: SimNode): boolean {
  const h = hovered.value
  if (!h) return false
  return n !== h && !adjacency.get(h.id)?.has(n.id)
}

function linkTouchesHover(l: SimLink): boolean {
  const h = hovered.value
  return Boolean(h && (nodeId(l.source) === h.id || nodeId(l.target) === h.id))
}

function drawNode(n: SimNode, ctx: CanvasRenderingContext2D) {
  if (n.x == null || n.y == null) return
  const c = colors.value
  const color = nodeColor(n)
  const dim = isDimmed(n)
  ctx.save()
  ctx.globalAlpha = dim ? 0.12 : 1
  if (c.glow && !dim) {
    ctx.shadowColor = color
    ctx.shadowBlur = n.anomaly ? 16 : 9
  }
  ctx.beginPath()
  ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2)
  ctx.fillStyle = color
  ctx.fill()
  ctx.shadowBlur = 0
  if (!c.glow) {
    ctx.lineWidth = 1
    ctx.strokeStyle = withAlpha(c.bg, 0.9)
    ctx.stroke()
  }
  if (hovered.value === n) {
    ctx.beginPath()
    ctx.arc(n.x, n.y, n.r + 3.5, 0, Math.PI * 2)
    ctx.lineWidth = 1.5
    ctx.strokeStyle = c.text
    ctx.stroke()
  }
  ctx.restore()
}

function paintPointer(n: SimNode, paint: string, ctx: CanvasRenderingContext2D) {
  if (n.x == null || n.y == null) return
  ctx.fillStyle = paint
  ctx.beginPath()
  ctx.arc(n.x, n.y, n.r + 3, 0, Math.PI * 2)
  ctx.fill()
}

function computeClusters() {
  clusterGeo.clear()
  const acc = new Map<string, { x: number; y: number; n: number }>()
  for (const n of simNodes) {
    if (n.anomaly || n.x == null || n.y == null) continue
    const a = acc.get(n.dept) ?? { x: 0, y: 0, n: 0 }
    a.x += n.x
    a.y += n.y
    a.n++
    acc.set(n.dept, a)
  }
  acc.forEach((a, d) => clusterGeo.set(d, { x: a.x / a.n, y: a.y / a.n, r: 0, n: a.n }))
  // Mean distance first, then the farthest member that is not a straggler (≤ 2× mean).
  const mean = new Map<string, number>()
  for (const n of simNodes) {
    if (n.anomaly || n.x == null || n.y == null) continue
    const g = clusterGeo.get(n.dept)
    if (!g) continue
    mean.set(n.dept, (mean.get(n.dept) ?? 0) + Math.hypot(n.x - g.x, n.y - g.y) / g.n)
  }
  for (const n of simNodes) {
    if (n.anomaly || n.x == null || n.y == null) continue
    const g = clusterGeo.get(n.dept)
    if (!g) continue
    const dist = Math.hypot(n.x - g.x, n.y - g.y)
    if (dist > (mean.get(n.dept) ?? 0) * 2 + 4) continue
    if (dist + n.r > g.r) g.r = dist + n.r
  }
}

function preFrame(ctx: CanvasRenderingContext2D) {
  computeClusters()
  const c = colors.value
  if (!c.glow) return
  // Soft haze under each department cluster (dark theme only).
  clusterGeo.forEach((g, d) => {
    const rad = Math.max(40, g.r * 1.9)
    const grad = ctx.createRadialGradient(g.x, g.y, 0, g.x, g.y, rad)
    const col = c.dept(d)
    grad.addColorStop(0, withAlpha(col, hovered.value ? 0.05 : 0.13))
    grad.addColorStop(1, withAlpha(col, 0))
    ctx.fillStyle = grad
    ctx.beginPath()
    ctx.arc(g.x, g.y, rad, 0, Math.PI * 2)
    ctx.fill()
  })
}

function postFrame(ctx: CanvasRenderingContext2D) {
  const c = colors.value
  ctx.save()
  ctx.font = `500 14px ${c.font}`
  ctx.textBaseline = 'middle'
  clusterGeo.forEach((g, d) => {
    let dx = g.x - center.x
    let dy = g.y - center.y
    const len = Math.hypot(dx, dy) || 1
    dx /= len
    dy /= len
    const off = g.r + 14
    let x = g.x + dx * off
    let y = g.y + dy * off
    let align: CanvasTextAlign = 'left'
    if (dx > 0.35) align = 'left'
    else if (dx < -0.35) align = 'right'
    else {
      align = 'center'
      y += dy > 0 ? 6 : -6
    }
    const w = ctx.measureText(d).width
    const dotR = 3.2
    const gap = 8
    ctx.globalAlpha = hovered.value && hovered.value.dept !== d ? 0.35 : 1
    // dot + label
    let dotX: number
    let textX: number
    if (align === 'left') {
      dotX = x + dotR
      textX = x + dotR * 2 + gap
      ctx.textAlign = 'left'
    } else if (align === 'right') {
      dotX = x - dotR
      textX = x - dotR * 2 - gap
      ctx.textAlign = 'right'
    } else {
      const total = dotR * 2 + gap + w
      dotX = x - total / 2 + dotR
      textX = dotX + dotR + gap
      ctx.textAlign = 'left'
    }
    ctx.fillStyle = c.dept(d)
    ctx.beginPath()
    ctx.arc(dotX, y, dotR, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = c.label
    ctx.fillText(d, textX, y)
    void x
  })
  ctx.restore()

  // Keep the tooltip glued to the hovered node while it moves.
  const h = hovered.value
  if (h && fg && tip.value && h.x != null && h.y != null) {
    const p = fg.graph2ScreenCoords(h.x, h.y)
    tip.value.style.transform = `translate(${Math.round(p.x)}px, ${Math.round(p.y - h.r - 12)}px) translate(-50%, -100%)`
  }
}

function setup() {
  teardown()
  const el = host.value
  if (!el || !props.nodes.length) return
  const reduced = prefersReducedMotion()
  const data = buildData()
  const width = el.clientWidth
  const height = el.clientHeight
  computeAnchors(width, height)

  // Intro: everyone starts packed near the centre of the ellipse, then settles into clusters.
  for (const n of simNodes) {
    const a = Math.random() * Math.PI * 2
    const rr = Math.random() * 36
    n.x = center.x + Math.cos(a) * rr
    n.y = center.y + Math.sin(a) * rr
  }

  const graph = new ForceGraph<SimNode, SimLink>(el)
  fg = graph
  graph
    .width(width)
    .height(height)
    .backgroundColor('rgba(0,0,0,0)')
    .autoPauseRedraw(false)
    .enableZoomInteraction(false)
    .enablePanInteraction(false)
    .enableNodeDrag(false)
    .nodeId('id')
    .nodeLabel(() => '')
    .nodeCanvasObjectMode(() => 'replace')
    .nodeCanvasObject((n, ctx) => drawNode(n, ctx))
    .nodePointerAreaPaint((n, paint, ctx) => paintPointer(n, paint, ctx))
    .linkColor((l) => (linkTouchesHover(l) ? colors.value.linkStrong : hovered.value ? withAlpha(colors.value.text, 0.02) : colors.value.link))
    .linkWidth((l) => (linkTouchesHover(l) ? 1 : 0.5))
    .linkDirectionalParticles((l) => (!reduced && l.particle ? 1 : 0))
    .linkDirectionalParticleSpeed(0.0032)
    .linkDirectionalParticleWidth(1.8)
    .linkDirectionalParticleColor((l) => {
      const s = typeof l.source === 'object' ? l.source : null
      return s ? withAlpha(nodeColor(s), 0.85) : colors.value.linkStrong
    })
    .onRenderFramePre((ctx) => preFrame(ctx))
    .onRenderFramePost((ctx) => postFrame(ctx))
    .onNodeHover((n) => {
      hovered.value = n ?? null
      if (n) {
        tipText.value = {
          name: n.g.nickname || n.g.username || n.id,
          dept: n.g.department || '未分组',
          degree: n.g.degree || 0,
          anomaly: n.anomaly,
        }
      }
      el.style.cursor = n ? 'pointer' : ''
    })
    .onNodeClick((n) => {
      router.push('/circle?user=' + encodeURIComponent(n.id))
    })
    .d3AlphaDecay(0.028)
    .d3VelocityDecay(0.34)
    .cooldownTime(6000)

  const link = graph.d3Force('link')
  link?.distance?.((l: SimLink) => (l.cross ? 60 : 26))
  link?.strength?.((l: SimLink) => (l.anomaly ? 0.012 : l.cross ? 0.003 : 0.045))
  const charge = graph.d3Force('charge')
  charge?.strength?.(-9)
  charge?.distanceMax?.(90)
  graph.d3Force('center', null)

  fxForce = forceX<SimNode>((d) => d.ax).strength((d) => (d.anomaly ? 0.018 : 0.17))
  fyForce = forceY<SimNode>((d) => d.ay).strength((d) => (d.anomaly ? 0.018 : 0.17))
  graph.d3Force('x', fxForce as never)
  graph.d3Force('y', fyForce as never)
  graph.d3Force('collide', forceCollide<SimNode>((d) => d.r + 1.6).iterations(2) as never)

  if (reduced) graph.warmupTicks(260).cooldownTicks(0)

  graph.graphData(data)
  graph.zoom(1, 0)
  graph.centerAt(0, 0, 0)

  io = new IntersectionObserver((entries) => {
    const visible = entries.some((e) => e.isIntersecting)
    if (!fg) return
    if (visible) fg.resumeAnimation()
    else fg.pauseAnimation()
  })
  io.observe(el)
  emit('ready')
}

function teardown() {
  io?.disconnect()
  io = null
  hovered.value = null
  if (fg) {
    fg.pauseAnimation()
    fg._destructor()
    fg = null
  }
  if (host.value) host.value.innerHTML = ''
  fxForce = null
  fyForce = null
}

function onResize() {
  if (resizeTimer) clearTimeout(resizeTimer)
  resizeTimer = setTimeout(() => {
    const el = host.value
    if (!fg || !el) return
    const w = el.clientWidth
    const h = el.clientHeight
    fg.width(w).height(h)
    computeAnchors(w, h)
    fxForce?.x((d) => d.ax)
    fyForce?.y((d) => d.ay)
    fg.zoom(1, 0)
    fg.centerAt(0, 0, 0)
    fg.d3ReheatSimulation()
  }, 160)
}

onMounted(() => {
  setup()
  window.addEventListener('resize', onResize)
})

watch(
  () => [props.nodes, props.edges],
  () => setup(),
)

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  if (resizeTimer) clearTimeout(resizeTimer)
  teardown()
})
</script>

<template>
  <div class="constellation">
    <div ref="host" class="constellation__canvas" aria-label="校园社交网络全图：按院系聚类，红色为异常账号" role="img" />
    <div v-show="hovered" ref="tip" class="constellation__tip" role="tooltip">
      <span class="tip__name">{{ tipText.name }}</span>
      <span class="tip__meta">
        {{ tipText.dept }} · <span class="num">{{ tipText.degree }}</span> 段关系
        <template v-if="tipText.anomaly"> · <span class="tip__flag">异常账号</span></template>
      </span>
    </div>
  </div>
</template>

<style scoped>
.constellation {
  position: absolute;
  inset: 0;
  overflow: hidden;
}
.constellation__canvas {
  position: absolute;
  inset: 0;
}
.constellation__canvas :deep(canvas) {
  display: block;
}
.constellation__tip {
  position: absolute;
  left: 0;
  top: 0;
  pointer-events: none;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 12px;
  border-radius: 12px;
  background: var(--bg-raised);
  border: 1px solid var(--hairline-strong);
  box-shadow: var(--shadow-pop);
  white-space: nowrap;
  z-index: 3;
}
.tip__name {
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
}
.tip__meta {
  font-size: 13px;
  color: var(--text-2);
}
.tip__flag {
  color: var(--danger);
  font-weight: 500;
}
</style>
