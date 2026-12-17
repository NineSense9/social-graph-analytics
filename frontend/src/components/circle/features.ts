/**
 * The six structural features shown in the "体检报告" list, with plain Chinese
 * labels, formatters and the normal range (p10–p90) computed from normal users.
 */
import { quantileSorted } from 'd3-array'
import type { GraphNode } from '@/types/api'

export type FeatureKey =
  | 'degree'
  | 'in_out_ratio'
  | 'clustering_coef'
  | 'pagerank'
  | 'avg_neighbor_degree'
  | 'reciprocity'

export interface FeatureMeta {
  key: FeatureKey
  label: string
  hint: string
  fmt: (v: number) => string
}

const fixed = (d: number) => (v: number) => (Number.isFinite(v) ? v.toFixed(d) : '—')

export const FEATURES: FeatureMeta[] = [
  { key: 'degree', label: '连接数', hint: '关注和被关注的总人数', fmt: (v) => String(Math.round(v)) },
  { key: 'in_out_ratio', label: '出入度比', hint: '关注别人的数量 ÷ 被关注的数量', fmt: fixed(1) },
  { key: 'clustering_coef', label: '聚类系数', hint: '好友之间互相认识的比例', fmt: fixed(2) },
  {
    key: 'pagerank',
    label: 'PageRank 影响力',
    hint: '被重要的人关注得越多，数值越高',
    fmt: (v) => (Number.isFinite(v) ? Number(v.toPrecision(2)).toString() : '—'),
  },
  { key: 'avg_neighbor_degree', label: '好友的平均连接数', hint: '他的好友平均认识多少人', fmt: fixed(1) },
  {
    key: 'reciprocity',
    label: '互关比例',
    hint: '关系中双方互相关注的比例',
    fmt: (v) => (Number.isFinite(v) ? `${Math.round(v * 100)}%` : '—'),
  },
]

export interface FeatureRange {
  p10: number
  p90: number
  /** Display domain of the range bar (band sits in the middle). */
  lo: number
  hi: number
}

export function computeRanges(users: GraphNode[]): Record<FeatureKey, FeatureRange> | null {
  const normal = users.filter((u) => u.is_anomaly !== 1)
  if (normal.length < 5) return null
  const out = {} as Record<FeatureKey, FeatureRange>
  for (const f of FEATURES) {
    const vals = normal
      .map((u) => Number(u[f.key]))
      .filter((v) => Number.isFinite(v))
      .sort((a, b) => a - b)
    const p10 = quantileSorted(vals, 0.1) ?? 0
    const p90 = quantileSorted(vals, 0.9) ?? 0
    const spread = Math.max(p90 - p10, Math.abs(p90) * 0.2, 1e-6)
    const lo = Math.max(vals[0] ?? 0, p10 - spread * 0.7, p10 >= 0 ? 0 : -Infinity)
    const hi = p90 + spread * 0.7
    out[f.key] = { p10, p90, lo: Math.min(lo, p10), hi }
  }
  return out
}

/** Position 0..1 on the bar; values beyond the domain pin to the edge. */
export function barPos(v: number, r: FeatureRange): number {
  if (r.hi <= r.lo) return 0.5
  return Math.min(1, Math.max(0, (v - r.lo) / (r.hi - r.lo)))
}
