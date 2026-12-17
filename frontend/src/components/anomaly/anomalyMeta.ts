import { ref } from 'vue'
import type { DetectionMethodId } from '@/types/api'
import type { AnomalyTypeKey } from '@/utils/palette'

/** Method vocabulary for this page (plain copy; colors come from tokens below). */
export interface MethodMeta {
  id: DetectionMethodId
  name: string
  short: string
  /** Very short column header. */
  abbr: string
  category: 'statistical' | 'machine_learning'
  categoryLabel: string
  desc: string
  /** CSS color expression — statistical methods are neutral, ML methods carry the accent. */
  cssColor: string
}

export const METHODS: MethodMeta[] = [
  {
    id: 'zscore',
    name: 'Z-Score',
    short: 'Z-Score',
    abbr: 'Z-Score',
    category: 'statistical',
    categoryLabel: '统计方法',
    desc: '看每项特征偏离平均值多远，偏得越远越可疑。',
    cssColor: 'var(--text-3)',
  },
  {
    id: 'lof',
    name: 'LOF',
    short: 'LOF',
    abbr: 'LOF',
    category: 'statistical',
    categoryLabel: '统计方法',
    desc: '和周围相似的账号比，落在稀疏处的就是离群点。',
    cssColor: 'var(--text-2)',
  },
  {
    id: 'isolation_forest',
    name: 'Isolation Forest',
    short: 'Isolation Forest',
    abbr: 'IF',
    category: 'machine_learning',
    categoryLabel: '机器学习',
    desc: '随机切分特征空间，越容易被单独切出来越异常。',
    cssColor: 'color-mix(in srgb, var(--accent) 55%, transparent)',
  },
  {
    id: 'embedding_if',
    name: '谱图嵌入 + 孤立森林',
    short: '谱图嵌入',
    abbr: '谱图嵌入',
    category: 'machine_learning',
    categoryLabel: '机器学习',
    desc: '先把图结构压成向量，再交给孤立森林，抱团的号也藏不住。',
    cssColor: 'var(--accent)',
  },
]

export const METHOD_BY_ID = Object.fromEntries(METHODS.map((m) => [m.id, m])) as Record<
  DetectionMethodId,
  MethodMeta
>

export const ALL_METHOD_IDS: DetectionMethodId[] = METHODS.map((m) => m.id)

export const TYPE_KEYS: AnomalyTypeKey[] = ['spammer', 'clique', 'random_bot']

export const FEATURE_META: Record<string, { label: string; hint: string }> = {
  degree: { label: '连接数', hint: '关注和被关注的总人数（度数）' },
  in_out_ratio: { label: '关注与被关注之比', hint: '只关注别人、没人回关时会很大' },
  clustering_coef: { label: '好友互相认识的程度', hint: '聚类系数：好友之间也是好友的比例' },
  pagerank: { label: 'PageRank 影响力', hint: '被重要的人关注得越多越高' },
  avg_neighbor_degree: { label: '好友的平均连接数', hint: '他关注的人平均有多少连接' },
  reciprocity: { label: '互关比例', hint: '关注关系中双向互关的比例' },
}

export function featureLabel(key: string): string {
  return FEATURE_META[key]?.label ?? key
}

/** Format a raw feature value compactly but honestly. */
export function formatFeature(key: string, v: number): string {
  if (!Number.isFinite(v)) return '—'
  if (key === 'pagerank') return v.toFixed(4)
  if (key === 'degree' || key === 'avg_neighbor_degree') return v.toFixed(1)
  if (key === 'in_out_ratio') return v.toFixed(2)
  return v.toFixed(2)
}

export function pct(v: number | undefined | null, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${(v * 100).toFixed(digits)}%`
}

export function score2(v: number | undefined | null): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return v.toFixed(2)
}

/**
 * Page-session state that should survive navigating away and back:
 * detection settings and the graph version the cached result was computed at.
 */
export const anomalySession = {
  contamination: ref(0.06),
  contaminationTouched: ref(false),
  primaryMethod: ref<DetectionMethodId>('isolation_forest'),
  /** graphVersion at the moment the cached detection result was produced; null = unknown. */
  resultVersion: ref<number | null>(null),
  autoRunDone: ref(false),
}
