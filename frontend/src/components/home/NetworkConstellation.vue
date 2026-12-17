<script setup lang="ts">
/**
 * Hero 3D Geodesic Constellation Canvas (HiDPI 2D Canvas, 60fps):
 * - Projects each department community as a rotating 3D faceted geodesic star-cluster
 *   (Fibonacci polyhedral shell + inner core + rich 3D chordal mesh) with true depth sorting.
 * - Responds to pointer movement with silky damped 3D parallax tilt.
 * - Renders curved Bezier cross-community bridges with tapered glowing comet trails,
 *   periodic crimson radar shockwaves on anomaly nodes, and an interactive Spotlight Radar capsule.
 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { GraphEdge, GraphNode } from '@/types/api'
import { ANOMALY_TYPES, deptSlot, useThemeColors, withAlpha, type AnomalyTypeKey } from '@/utils/palette'
import { prefersReducedMotion } from './useInView'

const props = defineProps<{
  nodes: GraphNode[]
  edges: GraphEdge[]
}>()

const emit = defineEmits<{ ready: [] }>()

type SpotlightMode = 'all' | AnomalyTypeKey

interface RenderNode {
  id: string
  g: GraphNode
  dept: string
  anomaly: boolean
  aType: AnomalyTypeKey | null
  baseR: number
  r: number
  clusterIdx: number
  // Local 3D coordinates inside cluster [-1..1] (for normal nodes)
  lx: number
  ly: number
  lz: number
  // Resting 2D world position + depth (for anomaly nodes)
  wx: number
  wy: number
  wz: number
  // Current projected screen position & normalized depth [-1..1]
  x: number
  y: number
  depth: number
  phaseX: number
  phaseY: number
  amp: number
}

interface RenderLink {
  a: RenderNode
  b: RenderNode
  kind: 'intra' | 'cross' | 'anomaly' | 'clique'
  dept: string
  aType: AnomalyTypeKey | null
  bend: number
  hasComet: boolean
  cometOffset: number
  cometSpeed: number
}

interface ClusterInfo {
  dept: string
  cx: number
  cy: number
  radius: number
  count: number
  rotY0: number
  rotX0: number
  spinSpeed: number
  sx: number
  sy: number
  sz: number
}

const router = useRouter()
const colors = useThemeColors()

const host = ref<HTMLDivElement | null>(null)
const canvasEl = ref<HTMLCanvasElement | null>(null)
const tip = ref<HTMLDivElement | null>(null)
const hovered = shallowRef<RenderNode | null>(null)
const tipInfo = ref({ name: '', sub: '', degree: 0, anomalyLabel: '' })

const spotlight = ref<SpotlightMode>('all')

const anomalyCounts = computed(() => {
  const counts: Record<AnomalyTypeKey, number> = { spammer: 0, clique: 0, random_bot: 0 }
  for (const n of props.nodes) {
    if (n.is_anomaly === 1 && n.anomaly_type in counts) {
      counts[n.anomaly_type as AnomalyTypeKey]++
    }
  }
  return counts
})

const totalAnomalies = computed(
  () => anomalyCounts.value.spammer + anomalyCounts.value.clique + anomalyCounts.value.random_bot,
)

const radarOptions = computed(() => {
  const opts: Array<{ id: SpotlightMode; label: string; count?: number }> = [{ id: 'all', label: '全网星图' }]
  const order: Array<{ key: AnomalyTypeKey; label: string }> = [
    { key: 'spammer', label: '刷粉营销' },
    { key: 'clique', label: '抱团水军' },
    { key: 'random_bot', label: '跨圈机器' },
  ]
  for (const item of order) {
    const c = anomalyCounts.value[item.key]
    if (c > 0) opts.push({ id: item.key, label: item.label, count: c })
  }
  return opts
})

watch(totalAnomalies, (tot) => {
  if (tot === 0) spotlight.value = 'all'
})

let renderNodes: RenderNode[] = []
let renderLinks: RenderLink[] = []
let clusters: ClusterInfo[] = []
let neighborMap = new Map<string, Set<string>>()
let anomalyTargetMap = new Map<AnomalyTypeKey, Set<string>>()
let stageCenter = { x: 0, y: 0 }
let ambientStars: Array<{ x: number; y: number; r: number; phase: number; depth: number }> = []
let width = 0
let height = 0
let dpr = 1
let rafId = 0
let introStart = 0
let isVisible = true
let targetPX = 0
let targetPY = 0
let curPX = 0
let curPY = 0
let io: IntersectionObserver | null = null
let resizeObserver: ResizeObserver | null = null

/** Deterministic pseudo-random in [0, 1) from a string id. */
function hash01(seedStr: string, salt = 0): number {
  let h = (2166136261 ^ salt) >>> 0
  for (let i = 0; i < seedStr.length; i++) {
    h ^= seedStr.charCodeAt(i)
    h = Math.imul(h, 16777619) >>> 0
  }
  return (h % 100000) / 100000
}

function parseRgb(col: string): [number, number, number] {
  const hex = col.trim().replace('#', '')
  if (/^[0-9a-fA-F]{6}$/.test(hex)) {
    const n = parseInt(hex, 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
  }
  if (/^[0-9a-fA-F]{3}$/.test(hex)) {
    return [
      parseInt(hex[0] + hex[0], 16),
      parseInt(hex[1] + hex[1], 16),
      parseInt(hex[2] + hex[2], 16),
    ]
  }
  const m = col.match(/(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/)
  if (m) return [Number(m[1]), Number(m[2]), Number(m[3])]
  return [59, 130, 246]
}

function mixRgb(col: string, target: [number, number, number], ratio: number): string {
  const [r, g, b] = parseRgb(col)
  const nr = Math.round(r + (target[0] - r) * ratio)
  const ng = Math.round(g + (target[1] - g) * ratio)
  const nb = Math.round(b + (target[2] - b) * ratio)
  return `rgb(${nr}, ${ng}, ${nb})`
}

function easeOutCubic(t: number): number {
  const p = Math.min(1, Math.max(0, t))
  return 1 - Math.pow(1 - p, 3)
}

function quadPoint(ax: number, ay: number, cx: number, cy: number, bx: number, by: number, t: number) {
  const mt = 1 - t
  return {
    x: mt * mt * ax + 2 * mt * t * cx + t * t * bx,
    y: mt * mt * ay + 2 * mt * t * cy + t * t * by,
  }
}

/** Fibonacci sphere point on unit sphere for k points. */
function fibSphere(i: number, n: number): [number, number, number] {
  if (n <= 1) return [0, 0, 0]
  const goldenAngle = Math.PI * (3 - Math.sqrt(5))
  const y = 1 - ((i + 0.5) / n) * 2
  const rad = Math.sqrt(Math.max(0, 1 - y * y))
  const theta = goldenAngle * i
  return [Math.cos(theta) * rad, y, Math.sin(theta) * rad]
}

function rotate3D(lx: number, ly: number, lz: number, rotY: number, rotX: number) {
  const cosY = Math.cos(rotY)
  const sinY = Math.sin(rotY)
  const x1 = lx * cosY + lz * sinY
  const z1 = -lx * sinY + lz * cosY

  const cosX = Math.cos(rotX)
  const sinX = Math.sin(rotX)
  const y2 = ly * cosX - z1 * sinX
  const z2 = ly * sinX + z1 * cosX
  return { x: x1, y: y2, z: z2 }
}

function buildScene() {
  if (!width || !height || !props.nodes.length) {
    renderNodes = []
    renderLinks = []
    clusters = []
    return
  }

  const narrow = width < 880
  const leftReserve = narrow ? 24 : Math.max(520, Math.min(width * 0.375, 648))
  const rightMargin = narrow ? 24 : Math.max(64, width * 0.048)
  const topReserve = 88
  const bottomReserve = narrow ? 300 : 78

  const stageW = Math.max(320, width - leftReserve - rightMargin)
  const stageH = Math.max(300, height - topReserve - bottomReserve)
  const cx = leftReserve + stageW * 0.5
  const cy = topReserve + stageH * 0.5
  stageCenter = { x: cx, y: cy }

  // Subtle ambient background starfield across the right galaxy stage
  ambientStars = Array.from({ length: 38 }, (_, i) => ({
    x: leftReserve * 0.72 + hash01(`star-${i}`, 1) * (width - leftReserve * 0.72 - 20),
    y: 72 + hash01(`star-${i}`, 2) * (height - 130),
    r: 0.8 + hash01(`star-${i}`, 3) * 1.35,
    phase: hash01(`star-${i}`, 4) * Math.PI * 2,
    depth: 0.3 + hash01(`star-${i}`, 5) * 0.9,
  }))

  const deptBuckets = new Map<string, GraphNode[]>()
  const anomalyList: GraphNode[] = []
  for (const n of props.nodes) {
    if (n.is_anomaly === 1) {
      anomalyList.push(n)
    } else {
      const d = n.department || '未分组'
      if (!deptBuckets.has(d)) deptBuckets.set(d, [])
      deptBuckets.get(d)!.push(n)
    }
  }

  const deptNames = [...deptBuckets.keys()].sort(
    (a, b) => deptSlot(a) - deptSlot(b) || a.localeCompare(b, 'zh'),
  )
  const kDepts = Math.max(1, deptNames.length)

  const minDim = Math.min(stageW, stageH)
  const clusterR = Math.max(48, Math.min(110, minDim * 0.17))
  const rx = Math.max(clusterR * 1.48, Math.min(stageW * 0.5 - clusterR - 90, stageW * 0.355))
  const ry = Math.max(clusterR * 1.36, Math.min(stageH * 0.5 - clusterR - 36, stageH * 0.355))

  const realAdj = new Map<string, Set<string>>()
  for (const e of props.edges) {
    if (e.source === e.target) continue
    if (!realAdj.has(e.source)) realAdj.set(e.source, new Set())
    if (!realAdj.has(e.target)) realAdj.set(e.target, new Set())
    realAdj.get(e.source)!.add(e.target)
    realAdj.get(e.target)!.add(e.source)
  }

  const nextNodes: RenderNode[] = []
  const nextClusters: ClusterInfo[] = []
  const nodeById = new Map<string, RenderNode>()

  const baseAngle = -Math.PI / 2 - (kDepts > 1 ? Math.PI / kDepts : 0) * 0.58

  deptNames.forEach((dept, dIdx) => {
    const angleJitter = (hash01(dept, 3) - 0.5) * 0.1
    const radialScale = 0.95 + hash01(dept, 4) * 0.1
    const angle = kDepts === 1 ? 0 : baseAngle + (dIdx / kDepts) * Math.PI * 2 + angleJitter
    const dcx = kDepts === 1 ? cx : cx + Math.cos(angle) * rx * radialScale
    const dcy = kDepts === 1 ? cy : cy + Math.sin(angle) * ry * radialScale

    const members = [...(deptBuckets.get(dept) ?? [])].sort(
      (a, b) => (b.degree || 0) - (a.degree || 0) || a.id.localeCompare(b.id),
    )
    const picked = members.slice(0, 24)
    const dir = dIdx % 2 === 0 ? 1 : -1

    nextClusters.push({
      dept,
      cx: dcx,
      cy: dcy,
      radius: clusterR * (0.94 + hash01(dept, 7) * 0.12),
      count: members.length,
      rotY0: hash01(dept, 11) * Math.PI * 2,
      rotX0: (hash01(dept, 12) - 0.5) * 0.65,
      spinSpeed: dir * (0.00017 + (dIdx % 3) * 0.000035),
      sx: 0.93 + hash01(dept, 13) * 0.15,
      sy: 0.93 + hash01(dept, 14) * 0.15,
      sz: 0.92 + hash01(dept, 15) * 0.14,
    })

    const innerCount = Math.min(6, Math.max(0, picked.length - 1))
    const outerCount = Math.max(0, picked.length - 1 - innerCount)

    picked.forEach((g, idx) => {
      let lx = 0
      let ly = 0
      let lz = 0
      let baseR = 6.4

      if (idx === 0) {
        baseR = Math.min(15.5, Math.max(12, clusterR * 0.15))
        lx = (hash01(g.id, 1) - 0.5) * 0.06
        ly = (hash01(g.id, 2) - 0.5) * 0.06
        lz = 0.05
      } else if (idx <= innerCount) {
        const [fx, fy, fz] = fibSphere(idx - 1, innerCount)
        const shell = 0.46 + (hash01(g.id, 4) - 0.5) * 0.1
        lx = fx * shell + (hash01(g.id, 5) - 0.5) * 0.07
        ly = fy * shell + (hash01(g.id, 6) - 0.5) * 0.07
        lz = fz * shell
        baseR = Math.min(9.8, Math.max(6.8, clusterR * 0.088 + hash01(g.id, 7) * 1.8))
      } else {
        const [fx, fy, fz] = fibSphere(idx - 1 - innerCount, outerCount)
        const shell = 0.88 + (hash01(g.id, 8) - 0.5) * 0.18
        lx = fx * shell + (hash01(g.id, 9) - 0.5) * 0.08
        ly = fy * shell + (hash01(g.id, 10) - 0.5) * 0.08
        lz = fz * shell
        baseR = Math.min(7.8, Math.max(4.8, clusterR * 0.062 + hash01(g.id, 11) * 1.9))
      }

      const cl = nextClusters[dIdx]
      lx *= cl.sx
      ly *= cl.sy
      lz *= cl.sz

      const rn: RenderNode = {
        id: g.id,
        g,
        dept,
        anomaly: false,
        aType: null,
        baseR,
        r: baseR,
        clusterIdx: dIdx,
        lx,
        ly,
        lz,
        wx: dcx,
        wy: dcy,
        wz: 0,
        x: cx,
        y: cy,
        depth: 0,
        phaseX: hash01(g.id, 21) * Math.PI * 2,
        phaseY: hash01(g.id, 22) * Math.PI * 2,
        amp: 0.9 + hash01(g.id, 23) * 1.1,
      }
      nextNodes.push(rn)
      nodeById.set(rn.id, rn)
    })
  })

  // Place anomaly nodes in organic interstitial pockets:
  // - clique members sit in a loose interstitial pocket together so their mutual red web is legible
  // - spammers & random_bots scatter across inner & outer interstitial voids
  const placedAnomalies: Array<{ x: number; y: number }> = []
  const cliqueAnchor = {
    x: cx - rx * 0.16,
    y: cy + ry * 0.14,
  }
  let cliqueIdx = 0

  anomalyList.forEach((g, idx) => {
    const rawType = g.anomaly_type
    const aType: AnomalyTypeKey | null =
      rawType === 'spammer' || rawType === 'clique' || rawType === 'random_bot' ? rawType : null

    let bestX = cx
    let bestY = cy
    const golden = 2.399963229728653

    if (aType === 'clique') {
      const cTotal = Math.max(3, anomalyList.filter((n) => n.anomaly_type === 'clique').length)
      const ca = (cliqueIdx / cTotal) * Math.PI * 2 + 0.35
      const cr = Math.min(48, Math.max(28, minDim * 0.068)) * (0.86 + hash01(g.id, 33) * 0.28)
      cliqueIdx++
      bestX = cliqueAnchor.x + Math.cos(ca) * cr
      bestY = cliqueAnchor.y + Math.sin(ca) * cr * 0.88
    } else {
      const isOuterGap = idx % 3 === 1
      for (let attempt = 0; attempt < 26; attempt++) {
        let candX: number
        let candY: number
        if (isOuterGap && kDepts > 1) {
          const slot = (idx + attempt) % kDepts
          const gapAngle =
            baseAngle + ((slot + 0.5) / kDepts) * Math.PI * 2 + (hash01(g.id, 30 + attempt) - 0.5) * 0.24
          const scale = 0.82 + hash01(g.id, 40 + attempt) * 0.28
          candX = cx + Math.cos(gapAngle) * rx * scale
          candY = cy + Math.sin(gapAngle) * ry * scale
        } else {
          const theta = idx * golden + attempt * 0.71 + hash01(g.id, 50) * 0.5
          const radial = 0.2 + ((idx * 0.39 + attempt * 0.19 + hash01(g.id, 60)) % 1) * 0.46
          candX = cx + Math.cos(theta) * rx * radial
          candY = cy + Math.sin(theta) * ry * radial
        }
        const clearOfClusters = nextClusters.every(
          (c) => Math.hypot(candX - c.cx, candY - c.cy) > c.radius * 0.96,
        )
        const clearOfClique = Math.hypot(candX - cliqueAnchor.x, candY - cliqueAnchor.y) > 64
        const clearOfPeers = placedAnomalies.every((p) => Math.hypot(candX - p.x, candY - p.y) > 28)
        bestX = candX
        bestY = candY
        if (clearOfClusters && clearOfClique && clearOfPeers) break
      }
    }

    placedAnomalies.push({ x: bestX, y: bestY })
    const baseR = Math.min(8.8, Math.max(5.8, 6.0 + hash01(g.id, 70) * 2.6))
    const rn: RenderNode = {
      id: g.id,
      g,
      dept: g.department || '异常账号',
      anomaly: true,
      aType,
      baseR,
      r: baseR,
      clusterIdx: -1,
      lx: 0,
      ly: 0,
      lz: 0,
      wx: bestX,
      wy: bestY,
      wz: 0.15 + hash01(g.id, 75) * 0.55,
      x: cx,
      y: cy,
      depth: 0.35,
      phaseX: hash01(g.id, 81) * Math.PI * 2,
      phaseY: hash01(g.id, 82) * Math.PI * 2,
      amp: 2.2 + hash01(g.id, 83) * 1.8,
    }
    nextNodes.push(rn)
    nodeById.set(rn.id, rn)
  })

  // Build links:
  // 1) Rich 3D geodesic crystal mesh per department cluster (k = 4 nearest 3D peers + hub spokes)
  const linkKeySet = new Set<string>()
  const nextLinks: RenderLink[] = []
  const visAdj = new Map<string, Set<string>>()
  const nextAnomalyTargets = new Map<AnomalyTypeKey, Set<string>>([
    ['spammer', new Set()],
    ['clique', new Set()],
    ['random_bot', new Set()],
  ])

  function addLink(
    a: RenderNode,
    b: RenderNode,
    kind: 'intra' | 'cross' | 'anomaly' | 'clique',
    dept: string,
    aType: AnomalyTypeKey | null = null,
  ) {
    if (a.id === b.id) return
    const key = a.id < b.id ? `${a.id}|${b.id}` : `${b.id}|${a.id}`
    if (linkKeySet.has(key)) return
    linkKeySet.add(key)
    const idx = nextLinks.length
    const hasComet =
      (kind === 'cross' && idx % 2 === 0) ||
      kind === 'anomaly' ||
      (kind === 'clique' && idx % 3 === 0) ||
      (kind === 'intra' && idx % 16 === 0)
    nextLinks.push({
      a,
      b,
      kind,
      dept,
      aType,
      bend: (hash01(key, 99) - 0.5) * (kind === 'intra' ? 0 : 0.18),
      hasComet,
      cometOffset: hash01(key, 91),
      cometSpeed:
        kind === 'anomaly'
          ? 0.00022 + hash01(key, 92) * 0.00014
          : 0.00013 + hash01(key, 92) * 0.00012,
    })
    if (!visAdj.has(a.id)) visAdj.set(a.id, new Set())
    if (!visAdj.has(b.id)) visAdj.set(b.id, new Set())
    visAdj.get(a.id)!.add(b.id)
    visAdj.get(b.id)!.add(a.id)
    if (aType) {
      nextAnomalyTargets.get(aType)?.add(a.id)
      nextAnomalyTargets.get(aType)?.add(b.id)
    }
  }

  for (let dIdx = 0; dIdx < deptNames.length; dIdx++) {
    const d = deptNames[dIdx]
    const group = nextNodes.filter((n) => !n.anomaly && n.clusterIdx === dIdx)
    if (group.length < 2) continue
    const hub = group[0]
    for (const u of group) {
      const peers = group
        .filter((v) => v.id !== u.id)
        .map((v) => {
          const dist3 = Math.hypot(u.lx - v.lx, u.ly - v.ly, u.lz - v.lz)
          const realBonus = realAdj.get(u.id)?.has(v.id) ? 0.64 : 1.0
          return { v, score: dist3 * realBonus }
        })
        .sort((x, y) => x.score - y.score)

      const k = u === hub ? Math.min(8, peers.length) : Math.min(4, peers.length)
      for (let i = 0; i < k; i++) {
        addLink(u, peers[i].v, 'intra', d)
      }
    }
  }

  // 2) Cross-department gossamer bridges (~44 curated real cross-community links)
  const crossCandidates: Array<{ a: RenderNode; b: RenderNode }> = []
  for (const e of props.edges) {
    const a = nodeById.get(e.source)
    const b = nodeById.get(e.target)
    if (!a || !b || a.anomaly || b.anomaly || a.dept === b.dept) continue
    crossCandidates.push({ a, b })
  }
  crossCandidates.sort((x, y) => hash01(x.a.id + x.b.id, 5) - hash01(y.a.id + y.b.id, 5))
  for (const c of crossCandidates.slice(0, 44)) {
    addLink(c.a, c.b, 'cross', c.a.dept)
  }

  // 3) Clique mutual web (crimson polyhedral mesh between clique anomalies)
  const cliqueNodes = nextNodes.filter((n) => n.anomaly && n.aType === 'clique')
  for (let i = 0; i < cliqueNodes.length; i++) {
    for (let j = i + 1; j < cliqueNodes.length; j++) {
      addLink(cliqueNodes[i], cliqueNodes[j], 'clique', '异常账号', 'clique')
    }
  }

  // 4) Anomaly infiltration threads into communities (tailored by anomaly type)
  for (const an of nextNodes.filter((n) => n.anomaly)) {
    const quota = an.aType === 'spammer' ? 4 : an.aType === 'random_bot' ? 4 : 2
    const realTargets = [...(realAdj.get(an.id) ?? [])]
      .map((tid) => nodeById.get(tid))
      .filter((t): t is RenderNode => Boolean(t && !t.anomaly))

    let targets: RenderNode[]
    if (an.aType === 'random_bot') {
      // Pick targets across distinct departments to show cross-community bot bridging
      const seenDepts = new Set<string>()
      const diverse: RenderNode[] = []
      const pool = realTargets.length >= 2 ? realTargets : nextNodes.filter((n) => !n.anomaly)
      for (const cand of pool) {
        if (!seenDepts.has(cand.dept)) {
          seenDepts.add(cand.dept)
          diverse.push(cand)
          if (diverse.length >= quota) break
        }
      }
      targets = diverse
    } else {
      const pool =
        realTargets.length > 0
          ? realTargets
          : nextNodes.filter((n) => !n.anomaly)
      targets = [...pool]
        .sort((a, b) => {
          const ca = nextClusters[a.clusterIdx]
          const cb = nextClusters[b.clusterIdx]
          return Math.hypot(an.wx - ca.cx, an.wy - ca.cy) - Math.hypot(an.wx - cb.cx, an.wy - cb.cy)
        })
        .slice(0, quota)
    }

    for (const t of targets) {
      addLink(an, t, 'anomaly', t.dept, an.aType)
    }
  }

  renderNodes = nextNodes
  renderLinks = nextLinks
  clusters = nextClusters
  neighborMap = visAdj
  anomalyTargetMap = nextAnomalyTargets
  introStart = performance.now()
}

function drawComet(
  ctx: CanvasRenderingContext2D,
  ax: number,
  ay: number,
  ctrlX: number,
  ctrlY: number,
  bx: number,
  by: number,
  tHead: number,
  col: string,
  dark: boolean,
  strong: boolean,
) {
  const steps = 6
  const tailLen = strong ? 0.14 : 0.095
  for (let s = steps; s >= 0; s--) {
    const frac = s / steps
    const t = tHead - frac * tailLen
    if (t < 0 || t > 1) continue
    const pt = quadPoint(ax, ay, ctrlX, ctrlY, bx, by, t)
    const alpha = (1 - frac) * (strong ? 0.92 : 0.68)
    const radius = (strong ? 2.4 : 1.75) * (1 - frac * 0.68)
    ctx.fillStyle =
      s === 0 && dark ? mixRgb(col, [255, 255, 255], 0.65) : withAlpha(col, alpha)
    ctx.beginPath()
    ctx.arc(pt.x, pt.y, radius, 0, Math.PI * 2)
    ctx.fill()
  }
}

function drawFrame(now: number) {
  const canvas = canvasEl.value
  if (!canvas || !width || !height) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const reduced = prefersReducedMotion()
  const introT = reduced ? 1 : easeOutCubic((now - introStart) / 1300)
  const c = colors.value
  const dark = c.glow
  const hov = hovered.value
  const hovNeighbors = hov ? neighborMap.get(hov.id) : null
  const spot = spotlight.value
  const spotSet = spot !== 'all' ? anomalyTargetMap.get(spot) : null

  // Smooth damped pointer parallax
  curPX += (targetPX - curPX) * 0.055
  curPY += (targetPY - curPY) * 0.055

  // 1. Update 3D rotated & projected coordinates for every node
  const clusterRot = clusters.map((cl, idx) => ({
    rotY: cl.rotY0 + (reduced ? 0 : now * cl.spinSpeed) + curPX * 0.36,
    rotX: cl.rotX0 + (reduced ? 0 : Math.sin(now * 0.00026 + idx * 1.1) * 0.11) - curPY * 0.28,
    cx: stageCenter.x + (cl.cx - stageCenter.x) * introT + curPX * 10,
    cy: stageCenter.y + (cl.cy - stageCenter.y) * introT + curPY * 8,
  }))

  for (const n of renderNodes) {
    if (!n.anomaly && n.clusterIdx >= 0) {
      const cl = clusters[n.clusterIdx]
      const cr = clusterRot[n.clusterIdx]
      const p3 = rotate3D(n.lx, n.ly, n.lz, cr.rotY, cr.rotX)
      const persp = 1 / (1 - p3.z * 0.21)
      const wobbleX = reduced ? 0 : Math.sin(now * 0.0008 + n.phaseX) * n.amp
      const wobbleY = reduced ? 0 : Math.cos(now * 0.0007 + n.phaseY) * n.amp
      n.x = cr.cx + p3.x * cl.radius * introT * persp + wobbleX
      n.y = cr.cy + p3.y * cl.radius * introT * persp + wobbleY
      n.depth = Math.max(-1, Math.min(1, p3.z))
      n.r = n.baseR * (1 + n.depth * 0.21)
    } else {
      const driftX = reduced ? 0 : Math.sin(now * 0.00095 + n.phaseX) * n.amp * introT
      const driftY = reduced ? 0 : Math.cos(now * 0.00082 + n.phaseY) * n.amp * introT
      const pShiftX = curPX * (15 + n.wz * 12)
      const pShiftY = curPY * (12 + n.wz * 10)
      n.x = stageCenter.x + (n.wx - stageCenter.x) * introT + driftX + pShiftX
      n.y = stageCenter.y + (n.wy - stageCenter.y) * introT + driftY + pShiftY
      n.depth = n.wz
      n.r = n.baseR
    }
  }

  ctx.save()
  ctx.scale(dpr, dpr)
  ctx.clearRect(0, 0, width, height)

  // 2. Ambient parallax star-dust particles
  for (const st of ambientStars) {
    const twinkle = reduced ? 0.55 : 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(now * 0.0012 + st.phase))
    const sx = st.x + curPX * st.depth * 18
    const sy = st.y + curPY * st.depth * 14
    ctx.fillStyle = dark
      ? `rgba(186, 210, 255, ${(0.22 * twinkle * introT).toFixed(3)})`
      : `rgba(100, 116, 139, ${(0.14 * twinkle * introT).toFixed(3)})`
    ctx.beginPath()
    ctx.arc(sx, sy, st.r, 0, Math.PI * 2)
    ctx.fill()
  }

  // 3. Atmospheric nebula aura behind each constellation
  clusters.forEach((cl, idx) => {
    const cr = clusterRot[idx]
    const col = c.dept(cl.dept)
    const breathe = reduced ? 1 : 1 + Math.sin(now * 0.0009 + idx * 0.9) * 0.05
    const auraR = cl.radius * (dark ? 1.85 : 1.5) * breathe
    const grad = ctx.createRadialGradient(cr.cx, cr.cy, 0, cr.cx, cr.cy, auraR)
    let baseAlpha = dark ? 0.22 : 0.095
    if (hov && hov.dept !== cl.dept) baseAlpha *= 0.3
    else if (spot !== 'all') baseAlpha *= 0.45
    grad.addColorStop(0, withAlpha(col, baseAlpha))
    grad.addColorStop(0.55, withAlpha(col, baseAlpha * 0.36))
    grad.addColorStop(1, withAlpha(col, 0))
    ctx.fillStyle = grad
    ctx.beginPath()
    ctx.arc(cr.cx, cr.cy, auraR, 0, Math.PI * 2)
    ctx.fill()
  })

  // 4. Geodesic Facet Mesh + Cross Bridges + Anomaly Threads + Comet Pulses
  ctx.lineCap = 'round'
  for (const l of renderLinks) {
    const touchesHov = Boolean(hov && (l.a.id === hov.id || l.b.id === hov.id))
    const inSpot = spot !== 'all' && l.aType === spot
    const depthAvg = (l.a.depth + l.b.depth) * 0.5
    const depthFade = l.kind === 'intra' ? 0.65 + 0.35 * ((depthAvg + 1) * 0.5) : 1

    let stroke: string
    let lw = 1

    if (hov) {
      if (touchesHov) {
        const baseCol = l.kind === 'anomaly' || l.kind === 'clique' ? c.danger : c.dept(l.dept)
        stroke = withAlpha(baseCol, dark ? 0.88 : 0.78)
        lw = 1.75
      } else {
        stroke = withAlpha(c.text, dark ? 0.025 : 0.03)
        lw = 0.65
      }
    } else if (spot !== 'all') {
      if (inSpot) {
        stroke = withAlpha(c.danger, dark ? 0.72 : 0.62)
        lw = l.kind === 'clique' ? 1.65 : 1.45
      } else if (l.kind === 'intra') {
        stroke = withAlpha(c.dept(l.dept), (dark ? 0.12 : 0.11) * depthFade)
        lw = 0.85
      } else {
        stroke = withAlpha(c.text, dark ? 0.02 : 0.025)
        lw = 0.6
      }
    } else if (l.kind === 'intra') {
      stroke = withAlpha(c.dept(l.dept), (dark ? 0.36 : 0.33) * depthFade)
      lw = 1.05
    } else if (l.kind === 'clique') {
      stroke = withAlpha(c.danger, dark ? 0.34 : 0.28)
      lw = 1.15
    } else if (l.kind === 'anomaly') {
      stroke = withAlpha(c.danger, dark ? 0.19 : 0.16)
      lw = 0.88
    } else {
      stroke = dark ? 'rgba(203, 213, 225, 0.12)' : 'rgba(100, 116, 139, 0.14)'
      lw = 0.82
    }

    const mx = (l.a.x + l.b.x) * 0.5
    const my = (l.a.y + l.b.y) * 0.5
    const dx = l.b.x - l.a.x
    const dy = l.b.y - l.a.y
    const ctrlX = mx - dy * l.bend
    const ctrlY = my + dx * l.bend

    ctx.strokeStyle = stroke
    ctx.lineWidth = lw
    ctx.beginPath()
    if (l.kind === 'intra') {
      ctx.moveTo(l.a.x, l.a.y)
      ctx.lineTo(l.b.x, l.b.y)
    } else {
      ctx.moveTo(l.a.x, l.a.y)
      ctx.quadraticCurveTo(ctrlX, ctrlY, l.b.x, l.b.y)
    }
    ctx.stroke()

    // Glowing tapered comet trail along active bridges & infiltration threads
    const showComet =
      !reduced &&
      introT > 0.6 &&
      (hov
        ? touchesHov
        : spot !== 'all'
          ? inSpot
          : l.hasComet)
    if (showComet) {
      const speedMult = inSpot || touchesHov ? 1.55 : 1
      const tHead = (now * l.cometSpeed * speedMult + l.cometOffset) % 1
      const pCol = l.kind === 'anomaly' || l.kind === 'clique' ? c.danger : c.dept(l.dept)
      drawComet(
        ctx,
        l.a.x,
        l.a.y,
        l.kind === 'intra' ? mx : ctrlX,
        l.kind === 'intra' ? my : ctrlY,
        l.b.x,
        l.b.y,
        tHead,
        pCol,
        dark,
        Boolean(inSpot || touchesHov),
      )
    }
  }

  // 5. Expanding Radar Shockwave Rings on Anomaly Nodes
  if (!reduced && introT > 0.75) {
    for (let i = 0; i < renderNodes.length; i++) {
      const n = renderNodes[i]
      if (!n.anomaly) continue
      const activeSpot = spot !== 'all' ? n.aType === spot : i % 3 === Math.floor(now / 2600) % 3
      if (!activeSpot && hov?.id !== n.id) continue
      const cycle = ((now * (spot !== 'all' ? 0.00075 : 0.00048) + n.phaseX) % 1 + 1) % 1
      const ringR = n.r * (1.2 + cycle * 3.1)
      const ringAlpha = (1 - cycle) * (spot !== 'all' ? 0.55 : 0.34)
      ctx.strokeStyle = withAlpha(c.danger, ringAlpha)
      ctx.lineWidth = spot !== 'all' ? 1.5 : 1.15
      ctx.beginPath()
      ctx.arc(n.x, n.y, ringR, 0, Math.PI * 2)
      ctx.stroke()
    }
  }

  // 6. True Depth-Sorted 3D Spheres (back-to-front within communities, spotlighted/anomalies crisp on top)
  const ordered = [...renderNodes].sort((a, b) => {
    const aPri = hov?.id === a.id ? 3 : spot !== 'all' && a.aType === spot ? 2 : a.anomaly ? 1 : 0
    const bPri = hov?.id === b.id ? 3 : spot !== 'all' && b.aType === spot ? 2 : b.anomaly ? 1 : 0
    return aPri - bPri || a.depth - b.depth || a.r - b.r
  })

  for (const n of ordered) {
    const isHov = hov?.id === n.id
    const isNeighbor = Boolean(hov && hovNeighbors?.has(n.id))
    const isSpotMatch =
      spot !== 'all' && (n.aType === spot || Boolean(spotSet?.has(n.id)))
    const dimmed = hov
      ? !isHov && !isNeighbor
      : spot !== 'all'
        ? !isSpotMatch
        : false

    const baseCol = n.anomaly ? c.danger : c.dept(n.dept)
    const r = n.r * (0.38 + 0.62 * introT) * (isHov ? 1.26 : spot !== 'all' && n.aType === spot ? 1.18 : 1)
    const depthAlpha = n.anomaly ? 1 : 0.72 + 0.28 * ((n.depth + 1) * 0.5)

    ctx.save()
    ctx.globalAlpha = dimmed ? 0.15 : depthAlpha

    if (dark) {
      const haloR = r * (n.anomaly ? 2.35 : 1.8)
      const halo = ctx.createRadialGradient(n.x, n.y, r * 0.35, n.x, n.y, haloR)
      halo.addColorStop(0, withAlpha(baseCol, n.anomaly ? 0.42 : 0.25))
      halo.addColorStop(1, withAlpha(baseCol, 0))
      ctx.fillStyle = halo
      ctx.beginPath()
      ctx.arc(n.x, n.y, haloR, 0, Math.PI * 2)
      ctx.fill()

      const sphere = ctx.createRadialGradient(
        n.x - r * 0.34,
        n.y - r * 0.34,
        r * 0.08,
        n.x,
        n.y,
        r,
      )
      sphere.addColorStop(0, mixRgb(baseCol, [255, 255, 255], 0.58))
      sphere.addColorStop(0.52, baseCol)
      sphere.addColorStop(1, mixRgb(baseCol, [0, 0, 0], 0.28))
      ctx.fillStyle = sphere
      ctx.beginPath()
      ctx.arc(n.x, n.y, r, 0, Math.PI * 2)
      ctx.fill()
    } else {
      if (!dimmed) {
        ctx.shadowColor = withAlpha(baseCol, 0.34)
        ctx.shadowBlur = r * 1.3
        ctx.shadowOffsetY = r * 0.28
      }
      const sphere = ctx.createRadialGradient(
        n.x - r * 0.35,
        n.y - r * 0.35,
        r * 0.08,
        n.x,
        n.y,
        r,
      )
      sphere.addColorStop(0, mixRgb(baseCol, [255, 255, 255], 0.64))
      sphere.addColorStop(0.5, baseCol)
      sphere.addColorStop(1, mixRgb(baseCol, [15, 23, 42], 0.2))
      ctx.fillStyle = sphere
      ctx.beginPath()
      ctx.arc(n.x, n.y, r, 0, Math.PI * 2)
      ctx.fill()
      ctx.shadowBlur = 0
      ctx.shadowOffsetY = 0
    }

    if (isHov) {
      ctx.beginPath()
      ctx.arc(n.x, n.y, r + 4.2, 0, Math.PI * 2)
      ctx.lineWidth = 1.8
      ctx.strokeStyle = c.text
      ctx.stroke()
    }
    ctx.restore()
  }

  // 7. Crisp Department Labels anchored outside each constellation
  ctx.save()
  ctx.font = `600 14.5px ${c.font}`
  ctx.textBaseline = 'middle'
  clusters.forEach((cl, idx) => {
    const cr = clusterRot[idx]
    let dx = cl.cx - stageCenter.x
    let dy = cl.cy - stageCenter.y
    const len = Math.hypot(dx, dy) || 1
    dx /= len
    dy /= len

    const offset = cl.radius + 26
    const lx = cr.cx + dx * offset
    let ly = cr.cy + dy * offset
    const col = c.dept(cl.dept)
    const dotR = 3.8
    const gap = 8
    const textW = ctx.measureText(cl.dept).width

    const labelDim =
      (hov && hov.dept !== cl.dept) || spot !== 'all' ? 0.36 : 0.94
    ctx.globalAlpha = labelDim * introT

    let dotX: number
    let textX: number
    if (dx > 0.32) {
      dotX = lx + dotR
      textX = dotX + dotR + gap
      ctx.textAlign = 'left'
    } else if (dx < -0.32) {
      dotX = lx - dotR
      textX = dotX - dotR - gap
      ctx.textAlign = 'right'
    } else {
      ly += dy > 0 ? 9 : -9
      const total = dotR * 2 + gap + textW
      dotX = lx - total * 0.5 + dotR
      textX = dotX + dotR + gap
      ctx.textAlign = 'left'
    }

    ctx.fillStyle = col
    ctx.beginPath()
    ctx.arc(dotX, ly, dotR, 0, Math.PI * 2)
    ctx.fill()

    ctx.fillStyle = c.label
    ctx.fillText(cl.dept, textX, ly)
  })
  ctx.restore()
  ctx.restore()

  if (hov && tip.value) {
    tip.value.style.transform = `translate(${Math.round(hov.x)}px, ${Math.round(hov.y - hov.r - 14)}px) translate(-50%, -100%)`
  }

  if (isVisible && (!reduced || introT < 1)) {
    rafId = requestAnimationFrame(drawFrame)
  } else {
    rafId = 0
  }
}

function requestLoop() {
  if (!rafId) rafId = requestAnimationFrame(drawFrame)
}

function measureAndSetup() {
  const el = host.value
  const canvas = canvasEl.value
  if (!el || !canvas) return
  width = el.clientWidth
  height = el.clientHeight
  dpr = Math.min(window.devicePixelRatio || 1, 2.5)
  canvas.width = Math.round(width * dpr)
  canvas.height = Math.round(height * dpr)
  canvas.style.width = `${width}px`
  canvas.style.height = `${height}px`
  buildScene()
  requestLoop()
  emit('ready')
}

function pickNodeAt(mx: number, my: number): RenderNode | null {
  let best: RenderNode | null = null
  let bestDist = Infinity
  for (const n of renderNodes) {
    const d = Math.hypot(mx - n.x, my - n.y)
    const hitR = Math.max(12, n.r + 5)
    if (d <= hitR && d < bestDist) {
      best = n
      bestDist = d
    }
  }
  return best
}

function onPointerMove(e: PointerEvent) {
  const canvas = canvasEl.value
  if (!canvas) return
  const rect = canvas.getBoundingClientRect()
  const mx = e.clientX - rect.left
  const my = e.clientY - rect.top
  if (width > 0 && height > 0) {
    targetPX = ((mx / width) - 0.58) * 2
    targetPY = ((my / height) - 0.5) * 2
  }
  const hit = pickNodeAt(mx, my)
  hovered.value = hit
  canvas.style.cursor = hit ? 'pointer' : ''
  if (hit) {
    const aType = hit.g.anomaly_type as AnomalyTypeKey
    tipInfo.value = {
      name: hit.g.nickname || hit.g.username || hit.id,
      sub: hit.anomaly ? '异常潜伏节点' : hit.dept,
      degree: hit.g.degree || 0,
      anomalyLabel: hit.anomaly ? ANOMALY_TYPES[aType]?.label || '异常账号' : '',
    }
  }
  requestLoop()
}

function onPointerLeave() {
  hovered.value = null
  targetPX = 0
  targetPY = 0
  if (canvasEl.value) canvasEl.value.style.cursor = ''
  requestLoop()
}

function onClick(e: MouseEvent) {
  const canvas = canvasEl.value
  if (!canvas) return
  const rect = canvas.getBoundingClientRect()
  const hit = pickNodeAt(e.clientX - rect.left, e.clientY - rect.top)
  if (hit) {
    router.push('/circle?user=' + encodeURIComponent(hit.id))
  }
}

function setSpotlight(id: SpotlightMode) {
  spotlight.value = spotlight.value === id && id !== 'all' ? 'all' : id
  requestLoop()
}

onMounted(() => {
  measureAndSetup()
  if (host.value) {
    resizeObserver = new ResizeObserver(() => measureAndSetup())
    resizeObserver.observe(host.value)
    io = new IntersectionObserver((entries) => {
      isVisible = entries.some((en) => en.isIntersecting)
      if (isVisible) requestLoop()
    })
    io.observe(host.value)
  }
})

watch(
  () => [props.nodes, props.edges],
  () => measureAndSetup(),
)

watch(colors, () => requestLoop())

onBeforeUnmount(() => {
  if (rafId) cancelAnimationFrame(rafId)
  rafId = 0
  io?.disconnect()
  resizeObserver?.disconnect()
})
</script>

<template>
  <div ref="host" class="constellation">
    <canvas
      ref="canvasEl"
      class="constellation__canvas"
      role="img"
      aria-label="校园社交网络三维星座全图：六个社群多面体与游离异常节点"
      @pointermove="onPointerMove"
      @pointerleave="onPointerLeave"
      @click="onClick"
    />

    <!-- Interactive Spotlight Radar Capsule (bottom-right of galaxy stage) -->
    <div v-if="radarOptions.length > 1" class="radar-bar" data-tour="home-radar" role="toolbar" aria-label="异常类型聚光雷达">
      <button
        v-for="opt in radarOptions"
        :key="opt.id"
        type="button"
        class="radar-pill"
        :class="{
          'is-active': spotlight === opt.id,
          'is-danger': opt.id !== 'all',
        }"
        @click="setSpotlight(opt.id)"
      >
        <span v-if="opt.id !== 'all'" class="radar-pill__dot" aria-hidden="true" />
        <span>{{ opt.label }}</span>
        <span v-if="opt.count != null" class="radar-pill__count num">{{ opt.count }}</span>
      </button>
    </div>

    <div v-show="hovered" ref="tip" class="constellation__tip" role="tooltip">
      <div class="tip__top">
        <span class="tip__name">{{ tipInfo.name }}</span>
        <span v-if="tipInfo.anomalyLabel" class="tip__badge">{{ tipInfo.anomalyLabel }}</span>
      </div>
      <span class="tip__meta">
        {{ tipInfo.sub }} · <span class="num">{{ tipInfo.degree }}</span> 段连接 · 点击查看社交圈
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
  display: block;
  width: 100%;
  height: 100%;
}

.radar-bar {
  position: absolute;
  right: clamp(28px, 4vw, 68px);
  bottom: 20px;
  z-index: 3;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  border-radius: var(--r-pill);
  background: var(--nav-bg);
  backdrop-filter: saturate(190%) blur(20px);
  -webkit-backdrop-filter: saturate(190%) blur(20px);
  border: 1px solid var(--nav-border);
  box-shadow: var(--nav-shadow);
}
.radar-pill {
  height: 32px;
  padding: 0 13px;
  border: 0;
  border-radius: var(--r-pill);
  background: transparent;
  color: var(--text-2);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.radar-pill:hover {
  color: var(--text);
  background: var(--bg-hover);
}
.radar-pill.is-active {
  background: var(--bg-active);
  color: var(--text);
  font-weight: 600;
}
.radar-pill.is-danger.is-active {
  background: var(--danger-soft);
  color: var(--danger);
}
.radar-pill__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--danger);
  flex-shrink: 0;
}
.radar-pill__count {
  font-size: 12px;
  opacity: 0.78;
}

.constellation__tip {
  position: absolute;
  left: 0;
  top: 0;
  pointer-events: none;
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 10px 14px;
  border-radius: 14px;
  background: var(--nav-bg);
  backdrop-filter: saturate(180%) blur(18px);
  -webkit-backdrop-filter: saturate(180%) blur(18px);
  border: 1px solid var(--hairline-strong);
  box-shadow: var(--shadow-pop);
  white-space: nowrap;
  z-index: 4;
}
.tip__top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.tip__name {
  font-size: 14.5px;
  font-weight: 600;
  color: var(--text);
}
.tip__badge {
  font-size: 11.5px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--danger-soft);
  color: var(--danger);
}
.tip__meta {
  font-size: 12.5px;
  color: var(--text-2);
}

@media (max-width: 880px) {
  .radar-bar {
    display: none;
  }
}
</style>
