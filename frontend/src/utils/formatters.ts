import type { AnomalyType, DetectionMethodId, EvalTag } from '@/types/api'

export function formatInt(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '0'
  return new Intl.NumberFormat('zh-CN').format(Math.round(val))
}

export function formatDecimal(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '0.0000'
  return Number(val).toFixed(digits)
}

export function formatPercent(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '0.0%'
  return `${(Number(val) * 100).toFixed(digits)}%`
}

export function formatMs(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '0.0 ms'
  return `${Number(val).toFixed(1)} ms`
}

export const ANOMALY_TYPE_META: Record<
  AnomalyType | string,
  { label: string; badgeClass: string; color: string }
> = {
  normal: {
    label: '正常用户',
    badgeClass: 'wb-badge--slate',
    color: '#475569',
  },
  spammer: {
    label: '刷粉营销号',
    badgeClass: 'wb-badge--crimson',
    color: '#DC2626',
  },
  clique: {
    label: '水军互关团伙',
    badgeClass: 'wb-badge--amber',
    color: '#D97706',
  },
  random_bot: {
    label: '跨社群随机号',
    badgeClass: 'wb-badge--brand',
    color: '#1E40AF',
  },
}

export function getAnomalyTypeMeta(type?: string) {
  return (
    ANOMALY_TYPE_META[type || 'normal'] || {
      label: type || '未知类型',
      badgeClass: 'wb-badge--slate',
      color: '#475569',
    }
  )
}

export const EVAL_TAG_META: Record<
  EvalTag,
  { label: string; desc: string; badgeClass: string }
> = {
  TP: { label: 'TP 命中', desc: '检出为异常且确为真实异常', badgeClass: 'wb-badge--emerald' },
  FP: { label: 'FP 误报', desc: '检出为异常但实为正常用户', badgeClass: 'wb-badge--amber' },
  FN: { label: 'FN 漏报', desc: '未检出但实为真实异常', badgeClass: 'wb-badge--crimson' },
  TN: { label: 'TN 正常', desc: '正常用户且判定为正常', badgeClass: 'wb-badge--slate' },
}

export function getEvalTagMeta(tag?: string) {
  return (
    EVAL_TAG_META[tag || 'TN'] || {
      label: tag || '—',
      desc: '',
      badgeClass: 'wb-badge--slate',
    }
  )
}

export const METHOD_DEFINITIONS: Array<{
  id: DetectionMethodId
  label: string
  shortLabel: string
  category: 'statistical' | 'machine_learning'
  categoryLabel: string
  desc: string
  color: string
}> = [
  {
    id: 'zscore',
    label: '多维统计 Z-Score',
    shortLabel: 'Z-Score',
    category: 'statistical',
    categoryLabel: '统计方法',
    desc: '基于 6 维拓扑特征标准化离群距离，擅长捕获极端度数异常',
    color: '#64748B',
  },
  {
    id: 'lof',
    label: '局部离群因子 LOF',
    shortLabel: 'LOF',
    category: 'statistical',
    categoryLabel: '统计方法',
    desc: '度量特征空间局部密度偏差，识别局部稀疏离群点',
    color: '#0284C7',
  },
  {
    id: 'isolation_forest',
    label: '孤立森林 Isolation Forest',
    shortLabel: 'Isolation Forest',
    category: 'machine_learning',
    categoryLabel: '机器学习',
    desc: '无监督随机树空间切分，高效识别多维特征组合异常',
    color: '#2563EB',
  },
  {
    id: 'embedding_if',
    label: '谱图嵌入 + 孤立森林',
    shortLabel: 'Spectral + IF',
    category: 'machine_learning',
    categoryLabel: '机器学习',
    desc: '融合拉普拉斯谱图结构嵌入与拓扑特征，精准捕获水军互关团伙',
    color: '#059669',
  },
]

export const FEATURE_6D_LABELS: Record<string, { label: string; unit?: string }> = {
  degree: { label: '节点总度数' },
  in_out_ratio: { label: '入出度比值' },
  clustering_coef: { label: '局部聚类系数' },
  pagerank: { label: 'PageRank (×10³)' },
  avg_neighbor_degree: { label: '邻居平均度' },
  reciprocity: { label: '双向互关率' },
}

// Restrained scientific palette for community / department node fills (high readability, zero neon)
const DEPARTMENT_PALETTE = [
  '#2563EB', // Royal Blue
  '#0D9488', // Teal
  '#4F46E5', // Indigo
  '#0284C7', // Sky Blue
  '#059669', // Emerald
  '#7C3AED', // Deep Violet
  '#CA8A04', // Ochre
  '#475569', // Slate
]

const deptColorCache = new Map<string, string>()

export function getDepartmentColor(dept?: string): string {
  const key = (dept || '未分组').trim()
  if (key.includes('异常')) return '#DC2626'
  const cached = deptColorCache.get(key)
  if (cached) return cached
  let hash = 0
  for (let i = 0; i < key.length; i++) {
    hash = (hash * 31 + key.charCodeAt(i)) >>> 0
  }
  const color = DEPARTMENT_PALETTE[hash % DEPARTMENT_PALETTE.length]
  deptColorCache.set(key, color)
  return color
}

export function getAvatarInitial(nickname?: string, id?: string): string {
  const raw = (nickname || id || 'U').trim()
  return raw.slice(0, 1).toUpperCase()
}

export function downloadTextFile(filename: string, content: string, mime = 'text/csv;charset=utf-8;') {
  // Prepend UTF-8 BOM so Excel opens Chinese CSV cleanly without mojibake
  const blob = new Blob(['\uFEFF' + content], { type: mime })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
