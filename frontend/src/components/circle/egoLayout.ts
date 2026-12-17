/**
 * Pure layout for the ego view: center person, ring 1 (direct friends) and
 * ring 2 (friends of friends) on two concentric guides, with angular sectors
 * per department proportional to head-count across both rings.
 */
import type { GraphData, GraphNode } from '@/types/api'
import { deptSlot } from '@/utils/palette'

export type Relation = 'mutual' | 'out' | 'in'

export interface EgoTarget {
  id: string
  node: GraphNode
  hop: 0 | 1 | 2
  x: number
  y: number
  r: number
  anomaly: boolean
  rel?: Relation
}

export interface EgoSector {
  dept: string
  count: number
  a0: number
  a1: number
  arc: string
  label: { x: number; y: number; anchor: 'start' | 'middle' | 'end'; show: boolean }
}

export interface EgoLayout {
  cx: number
  cy: number
  r1: number
  r2: number
  rBand: number
  center: GraphNode | null
  targets: EgoTarget[]
  sectors: EgoSector[]
  /** ring-1 id → ring-2 ids it links to (either direction) */
  r1to2: Map<string, string[]>
  /** ring-2 id → ring-1 ids it links to */
  r2to1: Map<string, string[]>
  /** unique ring1–ring2 pairs [ring1, ring2] */
  outerLinks: Array<[string, string]>
}

const TAU = Math.PI * 2

export function isFlagged(n: GraphNode): boolean {
  return n.is_anomaly === 1 || n.predicted_anomaly === 1
}

function arcPath(cx: number, cy: number, r: number, a0: number, a1: number): string {
  const span = Math.min(a1 - a0, TAU - 0.0005)
  const x0 = cx + r * Math.cos(a0)
  const y0 = cy + r * Math.sin(a0)
  const x1 = cx + r * Math.cos(a0 + span)
  const y1 = cy + r * Math.sin(a0 + span)
  const large = span > Math.PI ? 1 : 0
  return `M${x0.toFixed(1)},${y0.toFixed(1)}A${r},${r} 0 ${large} 1 ${x1.toFixed(1)},${y1.toFixed(1)}`
}

function wrapAngle(a: number): number {
  let v = a
  while (v <= -Math.PI) v += TAU
  while (v > Math.PI) v -= TAU
  return v
}

export function computeEgoLayout(graph: GraphData | null, w: number, h: number): EgoLayout {
  const cx = w / 2
  const cy = h / 2 + 6
  const rBand = Math.max(114, Math.min(h / 2 - 44, w / 2 - 134))
  const r2 = rBand - 36
  const r1 = rBand * 0.48
  const empty: EgoLayout = {
    cx,
    cy,
    r1,
    r2,
    rBand,
    center: null,
    targets: [],
    sectors: [],
    r1to2: new Map(),
    r2to1: new Map(),
    outerLinks: [],
  }
  if (!graph || !graph.nodes.length || w < 50 || h < 50) return empty

  const center = graph.nodes.find((n) => n.hop_distance === 0) ?? graph.nodes[0]
  const ring1 = graph.nodes.filter((n) => n.hop_distance === 1 && n.id !== center.id)
  const ring2 = graph.nodes.filter((n) => n.hop_distance === 2 && n.id !== center.id)
  const hopOf = new Map<string, number>()
  hopOf.set(center.id, 0)
  ring1.forEach((n) => hopOf.set(n.id, 1))
  ring2.forEach((n) => hopOf.set(n.id, 2))

  const directed = new Set<string>()
  const r1to2 = new Map<string, Set<string>>()
  const r2to1 = new Map<string, Set<string>>()
  for (const e of graph.edges) {
    directed.add(`${e.source}>${e.target}`)
    const hs = hopOf.get(e.source)
    const ht = hopOf.get(e.target)
    let a: string | null = null
    let b: string | null = null
    if (hs === 1 && ht === 2) [a, b] = [e.source, e.target]
    else if (hs === 2 && ht === 1) [a, b] = [e.target, e.source]
    if (a && b) {
      if (!r1to2.has(a)) r1to2.set(a, new Set())
      if (!r2to1.has(b)) r2to1.set(b, new Set())
      r1to2.get(a)!.add(b)
      r2to1.get(b)!.add(a)
    }
  }

  // Department sectors, stable order (same color order every time).
  const counts = new Map<string, number>()
  for (const n of [...ring1, ...ring2]) {
    const d = n.department || '未分组'
    counts.set(d, (counts.get(d) ?? 0) + 1)
  }
  const depts = [...counts.keys()].sort((a, b) => deptSlot(a) - deptSlot(b) || a.localeCompare(b, 'zh'))
  const total = ring1.length + ring2.length
  const gap = depts.length > 1 ? 0.05 : 0
  const avail = TAU - gap * depts.length

  const sectorOf = new Map<string, { a0: number; a1: number }>()
  const sectors: EgoSector[] = []
  let cursor = -Math.PI / 2 + gap / 2
  for (const d of depts) {
    const span = total ? (avail * (counts.get(d) ?? 0)) / total : 0
    const a0 = cursor
    const a1 = cursor + span
    cursor = a1 + gap
    sectorOf.set(d, { a0, a1 })
    const mid = (a0 + a1) / 2
    const lr = rBand + 14
    const cos = Math.cos(mid)
    const sin = Math.sin(mid)
    const anchor: 'start' | 'middle' | 'end' = cos > 0.3 ? 'start' : cos < -0.3 ? 'end' : 'middle'
    const dy = anchor === 'middle' ? (sin < 0 ? -2 : 12) : 5
    sectors.push({
      dept: d,
      count: counts.get(d) ?? 0,
      a0,
      a1,
      arc: arcPath(cx, cy, rBand, a0, a1),
      label: { x: cx + lr * cos, y: cy + lr * sin + dy, anchor, show: false },
    })
  }

  // Greedy label collision avoidance: bigger sectors win.
  const boxes: Array<{ x0: number; x1: number; y0: number; y1: number }> = []
  for (const s of [...sectors].sort((a, b) => b.count - a.count)) {
    const wTxt = s.dept.length * 14 + 28
    const x0 = s.label.anchor === 'start' ? s.label.x : s.label.anchor === 'end' ? s.label.x - wTxt : s.label.x - wTxt / 2
    const box = { x0, x1: x0 + wTxt, y0: s.label.y - 14, y1: s.label.y + 4 }
    const hit = boxes.some((b) => !(box.x1 < b.x0 || box.x0 > b.x1 || box.y1 < b.y0 || box.y0 > b.y1))
    if (!hit) {
      boxes.push(box)
      s.label.show = true
    }
  }

  const targets: EgoTarget[] = []
  targets.push({
    id: center.id,
    node: center,
    hop: 0,
    x: cx,
    y: cy,
    r: 30,
    anomaly: isFlagged(center),
  })

  const rows = (count: number, radius: number, spacing: number, max: number) =>
    Math.max(1, Math.min(max, Math.ceil((count * spacing) / Math.max(1, avail * radius))))
  const rows1 = rows(ring1.length, r1, 19, 3)
  const rows2 = rows(ring2.length, r2, 10, 4)
  const gap1 = 17
  const gap2 = 12

  const angleOf = new Map<string, number>()
  const place = (list: GraphNode[], hop: 1 | 2, radius: number, nRows: number, rowGap: number) => {
    const byDept = new Map<string, GraphNode[]>()
    for (const n of list) {
      const d = n.department || '未分组'
      if (!byDept.has(d)) byDept.set(d, [])
      byDept.get(d)!.push(n)
    }
    for (const [d, members] of byDept) {
      const sec = sectorOf.get(d)
      if (!sec) continue
      const mid = (sec.a0 + sec.a1) / 2
      if (hop === 1) {
        members.sort((a, b) => a.id.localeCompare(b.id))
      } else {
        const key = new Map<string, number>()
        for (const m of members) {
          const parents = [...(r2to1.get(m.id) ?? [])]
          let sx = 0
          let sy = 0
          for (const p of parents) {
            const a = angleOf.get(p)
            if (a === undefined) continue
            sx += Math.cos(a)
            sy += Math.sin(a)
          }
          key.set(m.id, sx || sy ? wrapAngle(Math.atan2(sy, sx) - mid) : 0)
        }
        members.sort((a, b) => (key.get(a.id) ?? 0) - (key.get(b.id) ?? 0) || a.id.localeCompare(b.id))
      }
      const k = members.length
      const span = sec.a1 - sec.a0
      members.forEach((n, i) => {
        const a = sec.a0 + (span * (i + 0.5)) / k
        const off = k >= nRows ? ((i % nRows) - (nRows - 1) / 2) * rowGap : 0
        const rr = radius + off
        angleOf.set(n.id, a)
        let rel: Relation | undefined
        if (hop === 1) {
          const out = directed.has(`${center.id}>${n.id}`)
          const inn = directed.has(`${n.id}>${center.id}`)
          rel = out && inn ? 'mutual' : out ? 'out' : 'in'
        }
        targets.push({
          id: n.id,
          node: n,
          hop,
          x: cx + rr * Math.cos(a),
          y: cy + rr * Math.sin(a),
          r: hop === 1 ? 5.2 + Math.min(3.6, Math.sqrt(Math.max(0, n.degree)) * 0.62) : 3.6,
          anomaly: isFlagged(n),
          rel,
        })
      })
    }
  }
  place(ring1, 1, r1, rows1, gap1)
  place(ring2, 2, r2, rows2, gap2)

  const outerLinks: Array<[string, string]> = []
  const r1to2Arr = new Map<string, string[]>()
  const r2to1Arr = new Map<string, string[]>()
  for (const [a, set] of r1to2) {
    const arr = [...set]
    r1to2Arr.set(a, arr)
    arr.forEach((b) => outerLinks.push([a, b]))
  }
  for (const [b, set] of r2to1) r2to1Arr.set(b, [...set])

  return {
    cx,
    cy,
    r1,
    r2,
    rBand,
    center,
    targets,
    sectors,
    r1to2: r1to2Arr,
    r2to1: r2to1Arr,
    outerLinks,
  }
}
