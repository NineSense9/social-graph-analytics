<script setup lang="ts">
/**
 * Living HiDPI 2D Canvas 3D Specimen Renderer for the three anomaly topologies:
 *  - spammer    : Radial 3D starburst with outward photon comets + orbiting target beads
 *  - clique     : Rotating 3D tilted K6 crimson crystal lattice with reciprocating pulses
 *  - random_bot : Pulsing central bot beacon firing sequential curved comet arcs across 6 colored mini-clusters
 * Shares the exact luminous 3D glass-sphere aesthetic of NetworkConstellation in both Dark & Light themes.
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useThemeColors, withAlpha, type AnomalyTypeKey } from '@/utils/palette'
import { prefersReducedMotion } from './useInView'

const props = withDefaults(
  defineProps<{
    type: AnomalyTypeKey
    active?: boolean
    boosted?: boolean
  }>(),
  { active: true, boosted: false },
)

const colors = useThemeColors()
const host = ref<HTMLDivElement | null>(null)
const canvasEl = ref<HTMLCanvasElement | null>(null)

let width = 0
let height = 0
let dpr = 1
let rafId = 0
let isVisible = true
let io: IntersectionObserver | null = null
let ro: ResizeObserver | null = null

function parseRgb(col: string): [number, number, number] {
  const hex = col.trim().replace('#', '')
  if (/^[0-9a-fA-F]{6}$/.test(hex)) {
    const n = parseInt(hex, 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
  }
  const m = col.match(/(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/)
  if (m) return [Number(m[1]), Number(m[2]), Number(m[3])]
  return [255, 69, 58]
}

function mixRgb(col: string, target: [number, number, number], ratio: number): string {
  const [r, g, b] = parseRgb(col)
  return `rgb(${Math.round(r + (target[0] - r) * ratio)}, ${Math.round(g + (target[1] - g) * ratio)}, ${Math.round(b + (target[2] - b) * ratio)})`
}

function drawSphere(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  r: number,
  col: string,
  dark: boolean,
  glowScale = 0,
) {
  if (dark && glowScale > 0) {
    const hr = r * glowScale
    const halo = ctx.createRadialGradient(x, y, r * 0.3, x, y, hr)
    halo.addColorStop(0, withAlpha(col, 0.42))
    halo.addColorStop(0.55, withAlpha(col, 0.12))
    halo.addColorStop(1, withAlpha(col, 0))
    ctx.fillStyle = halo
    ctx.beginPath()
    ctx.arc(x, y, hr, 0, Math.PI * 2)
    ctx.fill()
  }

  ctx.save()
  if (!dark) {
    ctx.shadowColor = withAlpha(col, 0.32)
    ctx.shadowBlur = r * 1.25
    ctx.shadowOffsetY = r * 0.25
  }
  const grad = ctx.createRadialGradient(x - r * 0.34, y - r * 0.34, r * 0.08, x, y, r)
  grad.addColorStop(0, mixRgb(col, [255, 255, 255], dark ? 0.62 : 0.68))
  grad.addColorStop(0.5, col)
  grad.addColorStop(1, mixRgb(col, dark ? [0, 0, 0] : [15, 23, 42], dark ? 0.32 : 0.22))
  ctx.fillStyle = grad
  ctx.beginPath()
  ctx.arc(x, y, r, 0, Math.PI * 2)
  ctx.fill()
  ctx.restore()
}

function quadPt(ax: number, ay: number, cx: number, cy: number, bx: number, by: number, t: number) {
  const mt = 1 - t
  return {
    x: mt * mt * ax + 2 * mt * t * cx + t * t * bx,
    y: mt * mt * ay + 2 * mt * t * cy + t * t * by,
  }
}

function drawComet(
  ctx: CanvasRenderingContext2D,
  ax: number,
  ay: number,
  cx: number,
  cy: number,
  bx: number,
  by: number,
  tHead: number,
  col: string,
  dark: boolean,
  size = 2.1,
) {
  const steps = 6
  const tail = 0.16
  for (let s = steps; s >= 0; s--) {
    const f = s / steps
    const t = tHead - f * tail
    if (t < 0 || t > 1) continue
    const pt = quadPt(ax, ay, cx, cy, bx, by, t)
    const alpha = (1 - f) * 0.92
    const rad = size * (1 - f * 0.68)
    ctx.fillStyle = s === 0 && dark ? mixRgb(col, [255, 255, 255], 0.72) : withAlpha(col, alpha)
    ctx.beginPath()
    ctx.arc(pt.x, pt.y, rad, 0, Math.PI * 2)
    ctx.fill()
  }
}

function drawSpammer(ctx: CanvasRenderingContext2D, now: number, reduced: boolean) {
  const cx = width * 0.5
  const cy = height * 0.5
  const R = Math.min(width, height) * 0.42
  const c = colors.value
  const dark = c.glow
  const danger = c.danger
  const speed = props.boosted ? 1.55 : 1

  // Concentric precision radar guides
  ctx.save()
  ctx.strokeStyle = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.07)'
  ctx.lineWidth = 1
  for (const mult of [0.54, 0.92]) {
    ctx.beginPath()
    ctx.arc(cx, cy, R * mult, 0, Math.PI * 2)
    ctx.stroke()
  }
  ctx.restore()

  // Ambient center crimson nebula
  const neb = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.95)
  neb.addColorStop(0, withAlpha(danger, dark ? 0.24 : 0.12))
  neb.addColorStop(0.55, withAlpha(danger, dark ? 0.06 : 0.03))
  neb.addColorStop(1, withAlpha(danger, 0))
  ctx.fillStyle = neb
  ctx.beginPath()
  ctx.arc(cx, cy, R * 0.95, 0, Math.PI * 2)
  ctx.fill()

  const depts = ['计算机学院', '人工智能学院', '电子信息学院', '数学与统计学院', '经济管理学院', '数字媒体学院']
  const palette = depts.map((d) => c.dept(d))

  const count = 34
  const rotSlow = reduced ? 0 : now * 0.00012 * speed
  const targets: Array<{ x: number; y: number; r: number; col: string; idx: number }> = []

  for (let i = 0; i < count; i++) {
    const outer = i % 2 === 0
    const a = (i / count) * Math.PI * 2 + (outer ? rotSlow : -rotSlow * 0.7)
    const rad = R * (outer ? 0.88 + Math.sin(i * 2.1) * 0.08 : 0.56 + Math.cos(i * 1.7) * 0.07)
    const x = cx + Math.cos(a) * rad
    const y = cy + Math.sin(a) * rad * 0.92
    const col = palette[(i + Math.floor(i / 3)) % palette.length]
    targets.push({ x, y, r: outer ? 3.5 : 2.9, col, idx: i })
  }

  // Gradient laser rays from core to every target
  for (const t of targets) {
    const g = ctx.createLinearGradient(cx, cy, t.x, t.y)
    g.addColorStop(0, withAlpha(danger, dark ? 0.58 : 0.45))
    g.addColorStop(0.68, withAlpha(danger, dark ? 0.18 : 0.14))
    g.addColorStop(1, withAlpha(t.col, dark ? 0.25 : 0.2))
    ctx.strokeStyle = g
    ctx.lineWidth = t.idx % 2 === 0 ? 1.05 : 0.8
    ctx.beginPath()
    ctx.moveTo(cx, cy)
    ctx.lineTo(t.x, t.y)
    ctx.stroke()

    if (!reduced && t.idx % 3 === 0) {
      const phase = ((now * 0.00046 * speed + t.idx * 0.17) % 1 + 1) % 1
      drawComet(ctx, cx, cy, (cx + t.x) * 0.5, (cy + t.y) * 0.5, t.x, t.y, phase, danger, dark, 1.9)
    }
  }

  // Target beads
  for (const t of targets) {
    drawSphere(ctx, t.x, t.y, t.r, t.col, dark, 1.7)
  }

  // Expanding sonar ring from spammer core
  if (!reduced) {
    const pulse = (now * 0.00052 * speed) % 1
    ctx.strokeStyle = withAlpha(danger, (1 - pulse) * 0.52)
    ctx.lineWidth = 1.4
    ctx.beginPath()
    ctx.arc(cx, cy, 12 + pulse * R * 0.52, 0, Math.PI * 2)
    ctx.stroke()
  }

  // Central sculpted crimson spammer hub
  drawSphere(ctx, cx, cy, 11.5, danger, dark, 2.9)
}

function drawClique(ctx: CanvasRenderingContext2D, now: number, reduced: boolean) {
  const cx = width * 0.5
  const cy = height * 0.5
  const R = Math.min(width, height) * 0.36
  const c = colors.value
  const dark = c.glow
  const danger = c.danger
  const speed = props.boosted ? 1.65 : 1

  // Subtle ambient halo
  const neb = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 1.45)
  neb.addColorStop(0, withAlpha(danger, dark ? 0.26 : 0.13))
  neb.addColorStop(0.6, withAlpha(danger, dark ? 0.07 : 0.03))
  neb.addColorStop(1, withAlpha(danger, 0))
  ctx.fillStyle = neb
  ctx.beginPath()
  ctx.arc(cx, cy, R * 1.45, 0, Math.PI * 2)
  ctx.fill()

  // Outer decoy normal nodes (showing faint infiltration threads to real students)
  const depts = ['计算机学院', '人工智能学院', '电子信息学院', '经济管理学院']
  const rotZ = reduced ? -Math.PI / 6 : -Math.PI / 6 + now * 0.00018 * speed
  const rotY = reduced ? 0.28 : Math.sin(now * 0.00055 * speed) * 0.42
  const rotX = reduced ? 0.24 : 0.26 + Math.cos(now * 0.00048 * speed) * 0.18

  // 6 clique members positioned in a gently tilting 3D hexagon (always shows iconic K6 star face)
  const k = 6
  const verts = Array.from({ length: k }, (_, i) => {
    const a = rotZ + (i / k) * Math.PI * 2
    const lx = Math.cos(a)
    const ly = Math.sin(a)
    const lz = (i % 2 === 0 ? 1 : -1) * 0.22
    // Rotate 3D
    const cosY = Math.cos(rotY)
    const sinY = Math.sin(rotY)
    const x1 = lx * cosY + lz * sinY
    const z1 = -lx * sinY + lz * cosY
    const cosX = Math.cos(rotX)
    const sinX = Math.sin(rotX)
    const y2 = ly * cosX - z1 * sinX
    const z2 = ly * sinX + z1 * cosX
    const persp = 1 / (1 - z2 * 0.22)
    return {
      idx: i,
      x: cx + x1 * R * persp,
      y: cy + y2 * R * persp,
      z: z2,
      r: (7.8 + z2 * 2.2),
    }
  })

  // 4 peripheral decoy normal nodes
  const decoys = [0, 1, 2, 3].map((i) => {
    const a = -Math.PI / 4 + (i / 4) * Math.PI * 2 + (reduced ? 0 : Math.sin(now * 0.0006 + i) * 0.05)
    const dist = R * 1.38
    return {
      x: cx + Math.cos(a) * dist,
      y: cy + Math.sin(a) * dist * 0.84,
      col: c.dept(depts[i]),
      anchor: verts[(i * 2) % k],
    }
  })

  for (const d of decoys) {
    ctx.strokeStyle = withAlpha(danger, dark ? 0.18 : 0.16)
    ctx.lineWidth = 0.9
    ctx.setLineDash([3, 4])
    ctx.beginPath()
    ctx.moveTo(d.anchor.x, d.anchor.y)
    ctx.lineTo(d.x, d.y)
    ctx.stroke()
    ctx.setLineDash([])
    drawSphere(ctx, d.x, d.y, 3.6, d.col, dark, 1.8)
  }

  // All 15 K6 complete-graph chords with depth shading + reciprocating light pulses
  let edgeIdx = 0
  for (let i = 0; i < k; i++) {
    for (let j = i + 1; j < k; j++) {
      const u = verts[i]
      const v = verts[j]
      const zAvg = (u.z + v.z) * 0.5
      const alpha = (dark ? 0.42 : 0.34) + zAvg * 0.18
      ctx.strokeStyle = withAlpha(danger, Math.max(0.15, alpha))
      ctx.lineWidth = i + 1 === j || (i === 0 && j === k - 1) ? 1.55 : 1.05
      ctx.beginPath()
      ctx.moveTo(u.x, u.y)
      ctx.lineTo(v.x, v.y)
      ctx.stroke()

      if (!reduced && edgeIdx % 3 === 0) {
        const phase = ((now * 0.00055 * speed + edgeIdx * 0.21) % 1 + 1) % 1
        drawComet(ctx, u.x, u.y, (u.x + v.x) * 0.5, (u.y + v.y) * 0.5, v.x, v.y, phase, danger, dark, 2.0)
      }
      edgeIdx++
    }
  }

  // Depth-sorted crimson spheres
  const sorted = [...verts].sort((a, b) => a.z - b.z)
  for (const v of sorted) {
    drawSphere(ctx, v.x, v.y, v.r, danger, dark, 2.5)
  }
}

function drawRandomBot(ctx: CanvasRenderingContext2D, now: number, reduced: boolean) {
  const cx = width * 0.5
  const cy = height * 0.5
  const R = Math.min(width, height) * 0.36
  const c = colors.value
  const dark = c.glow
  const danger = c.danger
  const speed = props.boosted ? 1.6 : 1

  const depts = ['计算机学院', '人工智能学院', '电子信息学院', '数学与统计学院', '经济管理学院', '数字媒体学院']
  const orbitRot = reduced ? 0 : now * 0.00009 * speed

  // Subtle dashed outer ring connecting the 6 community orbits
  ctx.save()
  ctx.strokeStyle = dark ? 'rgba(255,255,255,0.055)' : 'rgba(15,23,42,0.065)'
  ctx.lineWidth = 1
  ctx.setLineDash([2, 6])
  ctx.beginPath()
  ctx.arc(cx, cy, R, 0, Math.PI * 2)
  ctx.stroke()
  ctx.setLineDash([])
  ctx.restore()

  // Ambient crimson center glow
  const neb = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.65)
  neb.addColorStop(0, withAlpha(danger, dark ? 0.28 : 0.13))
  neb.addColorStop(1, withAlpha(danger, 0))
  ctx.fillStyle = neb
  ctx.beginPath()
  ctx.arc(cx, cy, R * 0.65, 0, Math.PI * 2)
  ctx.fill()

  const miniR = Math.max(13, R * 0.22)

  depts.forEach((dept, ci) => {
    const col = c.dept(dept)
    const ca = (ci / depts.length) * Math.PI * 2 - Math.PI / 6 + orbitRot
    const ccx = cx + Math.cos(ca) * R
    const ccy = cy + Math.sin(ca) * R * 0.9

    // Mini aura behind community rosette
    const aura = ctx.createRadialGradient(ccx, ccy, 0, ccx, ccy, miniR * 1.9)
    aura.addColorStop(0, withAlpha(col, dark ? 0.24 : 0.11))
    aura.addColorStop(1, withAlpha(col, 0))
    ctx.fillStyle = aura
    ctx.beginPath()
    ctx.arc(ccx, ccy, miniR * 1.9, 0, Math.PI * 2)
    ctx.fill()

    // 5-node faceted mini-constellation rotating softly
    const m = 5
    const subRot = reduced ? ci : now * 0.00035 * (ci % 2 === 0 ? 1 : -1) * speed + ci
    const pts = Array.from({ length: m }, (_, j) => {
      const ba = subRot + (j / m) * Math.PI * 2
      return {
        x: ccx + Math.cos(ba) * miniR,
        y: ccy + Math.sin(ba) * miniR,
      }
    })
    // Closest point to center is the infiltrated victim
    let target = pts[0]
    let minD = Infinity
    for (const p of pts) {
      const d = Math.hypot(p.x - cx, p.y - cy)
      if (d < minD) {
        minD = d
        target = p
      }
    }

    // Curved crimson bridge beam from central bot into this isolated community
    const mx = (cx + target.x) * 0.5
    const my = (cy + target.y) * 0.5
    const dx = target.x - cx
    const dy = target.y - cy
    const bend = (ci % 2 === 0 ? 1 : -1) * 0.22
    const ctrlX = mx - dy * bend
    const ctrlY = my + dx * bend

    const beamGrad = ctx.createLinearGradient(cx, cy, target.x, target.y)
    beamGrad.addColorStop(0, withAlpha(danger, dark ? 0.72 : 0.62))
    beamGrad.addColorStop(1, withAlpha(col, dark ? 0.52 : 0.45))
    ctx.strokeStyle = beamGrad
    ctx.lineWidth = 1.35
    ctx.beginPath()
    ctx.moveTo(cx, cy)
    ctx.quadraticCurveTo(ctrlX, ctrlY, target.x, target.y)
    ctx.stroke()

    if (!reduced) {
      const phase = ((now * 0.00048 * speed + ci * 0.167) % 1 + 1) % 1
      drawComet(ctx, cx, cy, ctrlX, ctrlY, target.x, target.y, phase, danger, dark, 2.15)
    }

    // Mini cluster internal crystal edges
    ctx.strokeStyle = withAlpha(col, dark ? 0.55 : 0.48)
    ctx.lineWidth = 0.95
    for (let i = 0; i < m; i++) {
      const p = pts[i]
      const q = pts[(i + 1) % m]
      const r2 = pts[(i + 2) % m]
      ctx.beginPath()
      ctx.moveTo(p.x, p.y)
      ctx.lineTo(q.x, q.y)
      ctx.moveTo(p.x, p.y)
      ctx.lineTo(r2.x, r2.y)
      ctx.stroke()
    }
    for (const p of pts) {
      drawSphere(ctx, p.x, p.y, p === target ? 4.0 : 3.2, col, dark, 1.7)
    }
  })

  // Expanding sonar ring from central bot
  if (!reduced) {
    const pulse = (now * 0.0005 * speed) % 1
    ctx.strokeStyle = withAlpha(danger, (1 - pulse) * 0.55)
    ctx.lineWidth = 1.4
    ctx.beginPath()
    ctx.arc(cx, cy, 11 + pulse * R * 0.55, 0, Math.PI * 2)
    ctx.stroke()
  }

  drawSphere(ctx, cx, cy, 10.5, danger, dark, 2.9)
}

function drawFrame(now: number) {
  const canvas = canvasEl.value
  if (!canvas || !width || !height) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const reduced = prefersReducedMotion()
  ctx.save()
  ctx.scale(dpr, dpr)
  ctx.clearRect(0, 0, width, height)

  if (props.type === 'spammer') drawSpammer(ctx, now, reduced)
  else if (props.type === 'clique') drawClique(ctx, now, reduced)
  else drawRandomBot(ctx, now, reduced)

  ctx.restore()

  if (isVisible && props.active && !reduced) {
    rafId = requestAnimationFrame(drawFrame)
  } else {
    rafId = 0
  }
}

function startLoop() {
  if (!rafId) rafId = requestAnimationFrame(drawFrame)
}

function setup() {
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
  drawFrame(performance.now())
  startLoop()
}

onMounted(() => {
  setup()
  if (host.value) {
    ro = new ResizeObserver(() => setup())
    ro.observe(host.value)
    io = new IntersectionObserver((entries) => {
      isVisible = entries.some((e) => e.isIntersecting)
      if (isVisible) startLoop()
    })
    io.observe(host.value)
  }
})

watch(() => [props.active, props.boosted, colors.value], () => startLoop())

onBeforeUnmount(() => {
  if (rafId) cancelAnimationFrame(rafId)
  rafId = 0
  io?.disconnect()
  ro?.disconnect()
})
</script>

<template>
  <div ref="host" class="specimen">
    <canvas ref="canvasEl" class="specimen__canvas" role="img" :aria-label="`${type} 拓扑结构指纹`" />
  </div>
</template>

<style scoped>
.specimen {
  position: relative;
  width: 100%;
  height: 100%;
}
.specimen__canvas {
  display: block;
  width: 100%;
  height: 100%;
}
</style>
