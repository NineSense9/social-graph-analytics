<script setup lang="ts">
/**
 * Hero Constellation Canvas (HiDPI 2D Canvas):
 * - Arranges the real campus social network into 6 airy, faceted geodesic constellations
 *   on the right ~64% of the viewport — never colliding with the lower-left headline at any screen width.
 * - Normal users form a 3-tier crystal lattice per department (central hub + inner ring + outer polyhedral ring)
 *   with colored intra-cluster triangulation links and delicate cross-department gossamer bridges.
 * - Anomaly accounts scatter organically in the interstitial voids between communities (never clumped into one center blob).
 * - Light mode paints tactile 3D matte-glass spheres with specular highlights and soft colored drop shadows;
 *   Dark mode paints luminous nocturnal spheres over soft radial nebula clouds with drifting light particles.
 */
import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { GraphEdge, GraphNode } from '@/types/api'
import { ANOMALY_TYPES, deptSlot, useThemeColors, withAlpha, type AnomalyTypeKey } from '@/utils/palette'
import { prefersReducedMotion } from './useInView'

const props = defineProps<{
  nodes: GraphNode[]
  edges: GraphEdge[]
}>()

const emit = defineEmits<{ ready: [] }>()

interface RenderNode {
  id: string
  g: GraphNode
  dept: string
  anomaly: boolean
  r: number
  // Target resting coordinates (screen px)
  tx: number
  ty: number
  // Current animated coordinates (screen px)
  x: number
  y: number
  phaseX: number
  phaseY: number
  amp: number
}

interface RenderLink {
  a: RenderNode
  b: RenderNode
  kind: 'intra' | 'cross' | 'anomaly'
  dept: string
  hasParticle: boolean
  particleOffset: number
  particleSpeed: number
}

interface ClusterInfo {
  dept: string
  cx: number
  cy: number
  radius: number
  count: number
}

const router = useRouter()
const colors = useThemeColors()

const host = ref<HTMLDivElement | null>(null)
const canvasEl = ref<HTMLCanvasElement | null>(null)
const tip = ref<HTMLDivElement | null>(null)
const hovered = shallowRef<RenderNode | null>(null)
const tipInfo = ref({ name: '', sub: '', degree: 0, anomalyLabel: '' })

let renderNodes: RenderNode[] = []
let renderLinks: RenderLink[] = []
let clusters: ClusterInfo[] = []
let neighborMap = new Map<string, Set<string>>()
let stageCenter = { x: 0, y: 0 }
let width = 0
let height = 0
let dpr = 1
let rafId = 0
let introStart = 0
let isVisible = true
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

/** Parse #rrggbb or rgb(...) into [r, g, b]. */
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

/**
 * Build crystalline multi-cluster coordinates + curated geometric & real links
 * scaled cleanly to the current viewport (never overlapping the left hero copy).
 */
function buildScene() {
  if (!width || !height || !props.nodes.length) {
    renderNodes = []
    renderLinks = []
    clusters = []
    return
  }

  const narrow = width < 880
  // Reserve left column for headline copy on desktop/ultrawide screens
  const leftReserve = narrow ? 24 : Math.min(Math.max(450, width * 0.35), Math.max(520, width * 0.37))
  const rightMargin = narrow ? 24 : Math.max(56, width * 0.045)
  const topReserve = 86
  const bottomReserve = narrow ? 290 : 54

  const stageW = Math.max(320, width - leftReserve - rightMargin)
  const stageH = Math.max(300, height - topReserve - bottomReserve)
  const cx = leftReserve + stageW * 0.5
  const cy = topReserve + stageH * 0.5
  stageCenter = { x: cx, y: cy }

  // Group normal nodes by department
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

  // Determine cluster radius and outer ring ellipse radii so all 6 clusters fill the right stage gracefully
  const minDim = Math.min(stageW, stageH)
  const clusterR = Math.max(46, Math.min(108, minDim * 0.165))
  const rx = Math.max(clusterR * 1.45, Math.min(stageW * 0.5 - clusterR - 86, stageW * 0.35))
  const ry = Math.max(clusterR * 1.35, Math.min(stageH * 0.5 - clusterR - 40, stageH * 0.35))

  // Build lookup of real undirected adjacency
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

  // Start angle offset so 6 clusters sit symmetrically (top-left, top, top-right, bottom-right, bottom, bottom-left)
  const baseAngle = -Math.PI / 2 - (kDepts > 1 ? Math.PI / kDepts : 0) * 0.65

  deptNames.forEach((dept, dIdx) => {
    const angle = kDepts === 1 ? 0 : baseAngle + (dIdx / kDepts) * Math.PI * 2
    const dcx = kDepts === 1 ? cx : cx + Math.cos(angle) * rx
    const dcy = kDepts === 1 ? cy : cy + Math.sin(angle) * ry

    const members = [...(deptBuckets.get(dept) ?? [])].sort(
      (a, b) => (b.degree || 0) - (a.degree || 0) || a.id.localeCompare(b.id),
    )
    // Select top 22 representative students per cluster for crystal-clear geodesic spacing
    const picked = members.slice(0, 22)
    nextClusters.push({
      dept,
      cx: dcx,
      cy: dcy,
      radius: clusterR,
      count: members.length,
    })

    const innerCount = Math.min(7, Math.max(0, picked.length - 1))
    const outerCount = Math.max(0, picked.length - 1 - innerCount)
    const rotOffset = hash01(dept, 11) * Math.PI * 2

    picked.forEach((g, idx) => {
      let tx = dcx
      let ty = dcy
      let r = 6.5

      if (idx === 0) {
        // Central hub sphere
        r = Math.min(16, Math.max(12.5, clusterR * 0.165))
        tx = dcx + (hash01(g.id, 1) - 0.5) * 4
        ty = dcy + (hash01(g.id, 2) - 0.5) * 4
      } else if (idx <= innerCount) {
        // Inner ring
        const i = idx - 1
        const a = rotOffset + (i / innerCount) * Math.PI * 2 + (hash01(g.id, 3) - 0.5) * 0.22
        const dist = clusterR * (0.43 + (hash01(g.id, 4) - 0.5) * 0.08)
        tx = dcx + Math.cos(a) * dist
        ty = dcy + Math.sin(a) * dist
        r = Math.min(10.5, Math.max(7.2, clusterR * 0.096 + hash01(g.id, 5) * 1.8))
      } else {
        // Outer polyhedral ring (staggered half-step from inner ring)
        const i = idx - 1 - innerCount
        const a =
          rotOffset +
          Math.PI / Math.max(4, innerCount) +
          (i / Math.max(1, outerCount)) * Math.PI * 2 +
          (hash01(g.id, 6) - 0.5) * 0.18
        const dist = clusterR * (0.86 + (hash01(g.id, 7) - 0.5) * 0.16)
        tx = dcx + Math.cos(a) * dist
        ty = dcy + Math.sin(a) * dist
        r = Math.min(8.2, Math.max(5.2, clusterR * 0.068 + hash01(g.id, 8) * 2.0))
      }

      const rn: RenderNode = {
        id: g.id,
        g,
        dept,
        anomaly: false,
        r,
        tx,
        ty,
        x: cx + (tx - cx) * 0.08,
        y: cy + (ty - cy) * 0.08,
        phaseX: hash01(g.id, 21) * Math.PI * 2,
        phaseY: hash01(g.id, 22) * Math.PI * 2,
        amp: 1.4 + hash01(g.id, 23) * 1.6,
      }
      nextNodes.push(rn)
      nodeById.set(rn.id, rn)
    })
  })

  // Place anomaly nodes organically in interstitial gaps (inner voids + outer gaps between clusters)
  // NEVER clumped into a single center meatball!
  const placedAnomalies: Array<{ x: number; y: number }> = []
  anomalyList.forEach((g, idx) => {
    const isOuterGap = idx % 3 === 2
    let bestX = cx
    let bestY = cy
    const golden = 2.399963229728653

    for (let attempt = 0; attempt < 24; attempt++) {
      let candX: number
      let candY: number
      if (isOuterGap && kDepts > 1) {
        // Sit in the gap between two adjacent outer clusters
        const slot = (idx + attempt) % kDepts
        const gapAngle =
          baseAngle + ((slot + 0.5) / kDepts) * Math.PI * 2 + (hash01(g.id, 30 + attempt) - 0.5) * 0.24
        const scale = 0.84 + hash01(g.id, 40 + attempt) * 0.3
        candX = cx + Math.cos(gapAngle) * rx * scale
        candY = cy + Math.sin(gapAngle) * ry * scale
      } else {
        // Sit in the broad inner interstitial space between clusters (ring 0.20..0.64 of ellipse)
        const theta = idx * golden + attempt * 0.71 + hash01(g.id, 50) * 0.5
        const radial = 0.18 + ((idx * 0.37 + attempt * 0.19 + hash01(g.id, 60)) % 1) * 0.46
        candX = cx + Math.cos(theta) * rx * radial
        candY = cy + Math.sin(theta) * ry * radial
      }

      // Keep clear of cluster cores and already-placed anomaly spheres
      const clearOfClusters = nextClusters.every(
        (c) => Math.hypot(candX - c.cx, candY - c.cy) > c.radius * 0.92,
      )
      const clearOfPeers = placedAnomalies.every((p) => Math.hypot(candX - p.x, candY - p.y) > 28)
      bestX = candX
      bestY = candY
      if (clearOfClusters && clearOfPeers) break
    }

    placedAnomalies.push({ x: bestX, y: bestY })
    const r = Math.min(8.6, Math.max(5.6, 5.8 + hash01(g.id, 70) * 2.6))
    const rn: RenderNode = {
      id: g.id,
      g,
      dept: g.department || '异常账号',
      anomaly: true,
      r,
      tx: bestX,
      ty: bestY,
      x: cx + (bestX - cx) * 0.1,
      y: cy + (bestY - cy) * 0.1,
      phaseX: hash01(g.id, 81) * Math.PI * 2,
      phaseY: hash01(g.id, 82) * Math.PI * 2,
      amp: 2.0 + hash01(g.id, 83) * 1.6,
    }
    nextNodes.push(rn)
    nodeById.set(rn.id, rn)
  })

  // Build crisp links:
  // 1) Intra-cluster faceted crystal mesh (real edges + nearest-neighbor geometric triangulation so every cluster looks like a faceted jewel)
  const linkKeySet = new Set<string>()
  const nextLinks: RenderLink[] = []
  const visAdj = new Map<string, Set<string>>()

  function addLink(a: RenderNode, b: RenderNode, kind: 'intra' | 'cross' | 'anomaly', dept: string) {
    if (a.id === b.id) return
    const key = a.id < b.id ? `${a.id}|${b.id}` : `${b.id}|${a.id}`
    if (linkKeySet.has(key)) return
    linkKeySet.add(key)
    const idx = nextLinks.length
    const hasParticle =
      (kind === 'cross' && idx % 2 === 0) ||
      (kind === 'intra' && idx % 14 === 0) ||
      (kind === 'anomaly' && idx % 5 === 0)
    nextLinks.push({
      a,
      b,
      kind,
      dept,
      hasParticle,
      particleOffset: hash01(key, 91),
      particleSpeed: 0.00014 + hash01(key, 92) * 0.00014,
    })
    if (!visAdj.has(a.id)) visAdj.set(a.id, new Set())
    if (!visAdj.has(b.id)) visAdj.set(b.id, new Set())
    visAdj.get(a.id)!.add(b.id)
    visAdj.get(b.id)!.add(a.id)
  }

  for (const d of deptNames) {
    const group = nextNodes.filter((n) => !n.anomaly && n.dept === d)
    if (group.length < 2) continue
    const hub = group[0]
    // Connect each node to its 3 closest geometric peers in the same cluster (preferring real edges first)
    for (const u of group) {
      const peers = group
        .filter((v) => v.id !== u.id)
        .map((v) => {
          const dist = Math.hypot(u.tx - v.tx, u.ty - v.ty)
          const isReal = realAdj.get(u.id)?.has(v.id) ? 0.68 : 1.0
          return { v, score: dist * isReal }
        })
        .sort((x, y) => x.score - y.score)

      const k = u === hub ? Math.min(7, peers.length) : Math.min(3, peers.length)
      for (let i = 0; i < k; i++) {
        addLink(u, peers[i].v, 'intra', d)
      }
    }
  }

  // 2) Curated cross-department gossamer bridges (~40 real cross-cluster edges, avoiding visual clutter)
  const crossCandidates: Array<{ a: RenderNode; b: RenderNode; dist: number }> = []
  for (const e of props.edges) {
    const a = nodeById.get(e.source)
    const b = nodeById.get(e.target)
    if (!a || !b || a.anomaly || b.anomaly || a.dept === b.dept) continue
    crossCandidates.push({ a, b, dist: Math.hypot(a.tx - b.tx, a.ty - b.ty) })
  }
  crossCandidates.sort((x, y) => hash01(x.a.id + x.b.id, 5) - hash01(y.a.id + y.b.id, 5))
  for (const c of crossCandidates.slice(0, 42)) {
    addLink(c.a, c.b, 'cross', c.a.dept)
  }

  // 3) Subtle anomaly infiltration threads (at most 2–3 real target links per anomaly node — NO gray highway brooms!)
  for (const an of nextNodes.filter((n) => n.anomaly)) {
    const realTargets = [...(realAdj.get(an.id) ?? [])]
      .map((tid) => nodeById.get(tid))
      .filter((t): t is RenderNode => Boolean(t && !t.anomaly))
      .sort((a, b) => Math.hypot(an.tx - a.tx, an.ty - a.ty) - Math.hypot(an.tx - b.tx, an.ty - b.ty))

    const targets =
      realTargets.length > 0
        ? realTargets.slice(0, 3)
        : nextNodes
            .filter((n) => !n.anomaly)
            .sort((a, b) => Math.hypot(an.tx - a.tx, an.ty - a.ty) - Math.hypot(an.tx - b.tx, an.ty - b.ty))
            .slice(0, 2)

    for (const t of targets) {
      addLink(an, t, 'anomaly', t.dept)
    }
  }

  renderNodes = nextNodes
  renderLinks = nextLinks
  clusters = nextClusters
  neighborMap = visAdj
  introStart = performance.now()
}

function drawFrame(now: number) {
  const canvas = canvasEl.value
  if (!canvas || !width || !height) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const reduced = prefersReducedMotion()
  const introT = reduced ? 1 : easeOutCubic((now - introStart) / 1250)
  const c = colors.value
  const dark = c.glow
  const hov = hovered.value
  const hovNeighbors = hov ? neighborMap.get(hov.id) : null

  // Update animated node positions
  for (const n of renderNodes) {
    const driftX = reduced ? 0 : Math.sin(now * 0.00085 + n.phaseX) * n.amp * introT
    const driftY = reduced ? 0 : Math.cos(now * 0.00072 + n.phaseY) * n.amp * introT
    n.x = stageCenter.x + (n.tx - stageCenter.x) * introT + driftX
    n.y = stageCenter.y + (n.ty - stageCenter.y) * introT + driftY
  }

  ctx.save()
  ctx.scale(dpr, dpr)
  ctx.clearRect(0, 0, width, height)

  // 1. Atmospheric cluster aura (subtle pastel aura in Light mode, rich nebula glow in Dark mode)
  for (const cl of clusters) {
    const col = c.dept(cl.dept)
    const auraR = cl.radius * (dark ? 1.75 : 1.45)
    const gx = stageCenter.x + (cl.cx - stageCenter.x) * introT
    const gy = stageCenter.y + (cl.cy - stageCenter.y) * introT
    const grad = ctx.createRadialGradient(gx, gy, 0, gx, gy, auraR)
    const baseAlpha = hov && hov.dept !== cl.dept ? (dark ? 0.06 : 0.03) : dark ? 0.2 : 0.09
    grad.addColorStop(0, withAlpha(col, baseAlpha))
    grad.addColorStop(0.55, withAlpha(col, baseAlpha * 0.35))
    grad.addColorStop(1, withAlpha(col, 0))
    ctx.fillStyle = grad
    ctx.beginPath()
    ctx.arc(gx, gy, auraR, 0, Math.PI * 2)
    ctx.fill()
  }

  // 2. Links (colored geodesic mesh inside clusters + delicate cross-cluster threads)
  ctx.lineCap = 'round'
  for (const l of renderLinks) {
    const touchesHov = Boolean(hov && (l.a.id === hov.id || l.b.id === hov.id))
    let stroke: string
    let lw = 1

    if (hov) {
      if (touchesHov) {
        const baseCol = l.kind === 'anomaly' ? c.danger : c.dept(l.dept)
        stroke = withAlpha(baseCol, dark ? 0.85 : 0.72)
        lw = 1.65
      } else {
        stroke = withAlpha(c.text, dark ? 0.025 : 0.03)
        lw = 0.65
      }
    } else if (l.kind === 'intra') {
      stroke = withAlpha(c.dept(l.dept), dark ? 0.34 : 0.32)
      lw = 1.05
    } else if (l.kind === 'anomaly') {
      stroke = withAlpha(c.danger, dark ? 0.16 : 0.14)
      lw = 0.8
    } else {
      stroke = dark ? 'rgba(203, 213, 225, 0.11)' : 'rgba(100, 116, 139, 0.14)'
      lw = 0.8
    }

    ctx.strokeStyle = stroke
    ctx.lineWidth = lw
    ctx.beginPath()
    if (l.kind === 'intra') {
      ctx.moveTo(l.a.x, l.a.y)
      ctx.lineTo(l.b.x, l.b.y)
    } else {
      // Gentle arc curve on cross-community & anomaly threads so lines never bundle into rigid bars
      const mx = (l.a.x + l.b.x) * 0.5
      const my = (l.a.y + l.b.y) * 0.5
      const dx = l.b.x - l.a.x
      const dy = l.b.y - l.a.y
      const bend = (hash01(l.a.id + l.b.id, 99) - 0.5) * 0.16
      ctx.moveTo(l.a.x, l.a.y)
      ctx.quadraticCurveTo(mx - dy * bend, my + dx * bend, l.b.x, l.b.y)
    }
    ctx.stroke()

    // Subtle drifting light particle
    if (!reduced && l.hasParticle && introT > 0.65 && (!hov || touchesHov)) {
      const t = (now * l.particleSpeed + l.particleOffset) % 1
      const px = l.a.x + (l.b.x - l.a.x) * t
      const py = l.a.y + (l.b.y - l.a.y) * t
      const pCol = l.kind === 'anomaly' ? c.danger : c.dept(l.dept)
      ctx.fillStyle = dark ? mixRgb(pCol, [255, 255, 255], 0.55) : withAlpha(pCol, 0.75)
      ctx.beginPath()
      ctx.arc(px, py, dark ? 1.8 : 1.6, 0, Math.PI * 2)
      ctx.fill()
    }
  }

  // 3. Sculpted 3D Spheres (normal community spheres first, red anomaly spheres on top)
  const ordered = [...renderNodes].sort((a, b) => Number(a.anomaly) - Number(b.anomaly) || a.r - b.r)
  for (const n of ordered) {
    const isHov = hov?.id === n.id
    const isNeighbor = Boolean(hov && hovNeighbors?.has(n.id))
    const dimmed = Boolean(hov && !isHov && !isNeighbor)
    const baseCol = n.anomaly ? c.danger : c.dept(n.dept)
    const r = n.r * (0.4 + 0.6 * introT) * (isHov ? 1.22 : 1)

    ctx.save()
    ctx.globalAlpha = dimmed ? 0.16 : 1

    if (dark) {
      // Soft outer glow halo
      const haloR = r * (n.anomaly ? 2.15 : 1.75)
      const halo = ctx.createRadialGradient(n.x, n.y, r * 0.4, n.x, n.y, haloR)
      halo.addColorStop(0, withAlpha(baseCol, n.anomaly ? 0.36 : 0.24))
      halo.addColorStop(1, withAlpha(baseCol, 0))
      ctx.fillStyle = halo
      ctx.beginPath()
      ctx.arc(n.x, n.y, haloR, 0, Math.PI * 2)
      ctx.fill()

      // Luminous 3D core
      const sphere = ctx.createRadialGradient(
        n.x - r * 0.32,
        n.y - r * 0.32,
        r * 0.08,
        n.x,
        n.y,
        r,
      )
      sphere.addColorStop(0, mixRgb(baseCol, [255, 255, 255], 0.52))
      sphere.addColorStop(0.55, baseCol)
      sphere.addColorStop(1, mixRgb(baseCol, [0, 0, 0], 0.22))
      ctx.fillStyle = sphere
      ctx.beginPath()
      ctx.arc(n.x, n.y, r, 0, Math.PI * 2)
      ctx.fill()
    } else {
      // Tactile 3D matte-glass bead with colored ambient drop shadow (matches light_hero comp)
      if (!dimmed) {
        ctx.shadowColor = withAlpha(baseCol, 0.32)
        ctx.shadowBlur = r * 1.25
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
      sphere.addColorStop(0, mixRgb(baseCol, [255, 255, 255], 0.6))
      sphere.addColorStop(0.52, baseCol)
      sphere.addColorStop(1, mixRgb(baseCol, [15, 23, 42], 0.18))
      ctx.fillStyle = sphere
      ctx.beginPath()
      ctx.arc(n.x, n.y, r, 0, Math.PI * 2)
      ctx.fill()
      ctx.shadowBlur = 0
      ctx.shadowOffsetY = 0
    }

    if (isHov) {
      ctx.beginPath()
      ctx.arc(n.x, n.y, r + 4, 0, Math.PI * 2)
      ctx.lineWidth = 1.8
      ctx.strokeStyle = c.text
      ctx.stroke()
    }
    ctx.restore()
  }

  // 4. Crisp Department Labels anchored outside each constellation
  ctx.save()
  ctx.font = `600 15px ${c.font}`
  ctx.textBaseline = 'middle'
  for (const cl of clusters) {
    const gx = stageCenter.x + (cl.cx - stageCenter.x) * introT
    const gy = stageCenter.y + (cl.cy - stageCenter.y) * introT
    let dx = cl.cx - stageCenter.x
    let dy = cl.cy - stageCenter.y
    const len = Math.hypot(dx, dy) || 1
    dx /= len
    dy /= len

    const offset = cl.radius + 24
    const lx = gx + dx * offset
    let ly = gy + dy * offset
    const col = c.dept(cl.dept)
    const dotR = 3.8
    const gap = 8
    const textW = ctx.measureText(cl.dept).width

    ctx.globalAlpha = (hov && hov.dept !== cl.dept ? 0.38 : 0.94) * introT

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
      ly += dy > 0 ? 8 : -8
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
  }
  ctx.restore()
  ctx.restore()

  // Keep hover tooltip anchored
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
      aria-label="校园社交网络全图：六个院系星座与游离异常账号"
      @pointermove="onPointerMove"
      @pointerleave="onPointerLeave"
      @click="onClick"
    />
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
  z-index: 5;
}
.tip__top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.tip__name {
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
}
.tip__badge {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--danger-soft);
  color: var(--danger);
}
.tip__meta {
  font-size: 13px;
  color: var(--text-2);
}
</style>
