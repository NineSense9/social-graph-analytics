<script setup lang="ts">
/**
 * Three anomaly fingerprints. Each tile describes ONE real representative account
 * of that type (sorted by defining structural trait first) in plain words.
 */
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowUpRight } from 'lucide-vue-next'
import AnomalyGlyph from '@/components/ui/AnomalyGlyph.vue'
import type { GraphEdge, GraphNode } from '@/types/api'
import { ANOMALY_TYPES, type AnomalyTypeKey } from '@/utils/palette'
import { useInView } from './useInView'

const props = defineProps<{
  nodes: GraphNode[]
  edges: GraphEdge[]
  /** id → anomaly score from the latest detection run (if any). */
  scores: Map<string, number>
}>()

const router = useRouter()
const TYPES: AnomalyTypeKey[] = ['spammer', 'clique', 'random_bot']

const tileEls = TYPES.map(() => ref<HTMLElement | null>(null))
const inView = tileEls.map((el) => useInView(el, { threshold: 0.35 }))

const fmt2 = (v: number) => (Number.isFinite(v) ? v.toFixed(2) : '—')

interface Metric {
  label: string
  value: string
  highlight?: boolean
}
interface Tile {
  type: AnomalyTypeKey
  label: string
  node: GraphNode | null
  sentence: string
  metrics: Metric[]
}

const tiles = computed<Tile[]>(() => {
  const byId = new Map(props.nodes.map((n) => [n.id, n]))
  const neighbors = new Map<string, Set<string>>()
  for (const e of props.edges) {
    if (!neighbors.has(e.source)) neighbors.set(e.source, new Set())
    if (!neighbors.has(e.target)) neighbors.set(e.target, new Set())
    neighbors.get(e.source)!.add(e.target)
    neighbors.get(e.target)!.add(e.source)
  }
  const scoreOf = (n: GraphNode): number | null => {
    const s = props.scores.get(n.id)
    if (s != null) return s
    return n.predicted_anomaly === 1 || n.anomaly_score > 0 ? n.anomaly_score : null
  }
  const scoreText = (n: GraphNode) => {
    const s = scoreOf(n)
    return s == null ? '待检' : fmt2(s)
  }

  return TYPES.map((type) => {
    const group = props.nodes.filter((n) => n.is_anomaly === 1 && n.anomaly_type === type)
    const label = ANOMALY_TYPES[type].label
    if (!group.length) {
      return { type, label, node: null, sentence: '当前数据集中没有这类账号', metrics: [] }
    }
    const deptDegree = (n: GraphNode) => {
      const ds = new Set<string>()
      neighbors.get(n.id)?.forEach((id) => {
        const nb = byId.get(id)
        if (nb && nb.is_anomaly !== 1) ds.add(nb.department)
      })
      return ds.size
    }
    const primaryTrait = (n: GraphNode) => {
      if (type === 'spammer') return n.out_degree || 0
      if (type === 'clique') return n.clustering_coef || 0
      return deptDegree(n)
    }
    const rep = [...group].sort(
      (a, b) => primaryTrait(b) - primaryTrait(a) || (scoreOf(b) ?? -1) - (scoreOf(a) ?? -1),
    )[0]

    let sentence = ''
    let metrics: Metric[] = []
    if (type === 'spammer') {
      sentence = `关注了 ${rep.out_degree} 人，只有 ${rep.in_degree} 人回关`
      metrics = [
        { label: '出度', value: String(rep.out_degree) },
        { label: '聚类系数', value: fmt2(rep.clustering_coef) },
        { label: '异常得分', value: scoreText(rep), highlight: true },
      ]
    } else if (type === 'clique') {
      sentence = `${group.length} 个号互相全关注，抱团刷热度`
      metrics = [
        { label: '聚类系数', value: fmt2(rep.clustering_coef) },
        { label: '互关率', value: `${Math.round((rep.reciprocity || 0) * 100)}%` },
        { label: '异常得分', value: scoreText(rep), highlight: true },
      ]
    } else {
      const dCount = deptDegree(rep)
      sentence = `随机连接 ${dCount} 个院系，好友之间互不认识`
      metrics = [
        { label: '跨院连接', value: String(dCount) },
        { label: '聚类系数', value: fmt2(rep.clustering_coef) },
        { label: '异常得分', value: scoreText(rep), highlight: true },
      ]
    }
    return { type, label, node: rep, sentence, metrics }
  })
})

function open(t: Tile) {
  if (t.node) router.push('/circle?user=' + encodeURIComponent(t.node.id))
}
</script>

<template>
  <div class="prints">
    <component
      :is="t.node ? 'button' : 'div'"
      v-for="(t, i) in tiles"
      :key="t.type"
      :ref="(el: unknown) => (tileEls[i].value = (el as HTMLElement) ?? null)"
      :type="t.node ? 'button' : undefined"
      class="print tile"
      :class="{ 'print--link': t.node }"
      :aria-label="t.node ? `${t.label}：${t.sentence}，查看 ${t.node.nickname} 的社交圈` : undefined"
      @click="open(t)"
    >
      <div class="print__stage">
        <AnomalyGlyph :type="t.type" :size="244" :play="inView[i].value" />
      </div>
      <div class="print__body">
        <h3 class="print__title">{{ t.label }}</h3>
        <p class="print__line">{{ t.sentence }}</p>
        <div v-if="t.metrics.length" class="print__metrics num">
          <span
            v-for="m in t.metrics"
            :key="m.label"
            class="metric-chip"
            :class="{ 'metric-chip--danger': m.highlight }"
          >
            <span class="metric-chip__k">{{ m.label }}</span>
            <strong class="metric-chip__v">{{ m.value }}</strong>
          </span>
        </div>
        <div v-if="t.node" class="print__who">
          <span>代表样本：{{ t.node.nickname || t.node.id }}</span>
          <span class="print__go">
            查看社交圈
            <ArrowUpRight :size="14" :stroke-width="2" />
          </span>
        </div>
      </div>
    </component>
  </div>
</template>

<style scoped>
.prints {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--s-5);
}
.print {
  display: flex;
  flex-direction: column;
  padding: 20px;
  text-align: left;
  color: inherit;
  font: inherit;
  transition:
    transform var(--dur-2) var(--ease),
    border-color var(--dur-2) var(--ease),
    box-shadow var(--dur-2) var(--ease);
}
.print--link {
  cursor: pointer;
}
.print--link:hover {
  border-color: var(--hairline-strong);
  transform: translateY(-4px);
  box-shadow: var(--shadow-pop);
}
.print--link:active {
  transform: translateY(0) scale(0.99);
}
.print__stage {
  display: grid;
  place-items: center;
  aspect-ratio: 4 / 3;
  border-radius: var(--r-card);
  background-color: var(--bg-inset);
  background-image: var(--stage-glow);
  border: 1px solid var(--hairline);
  overflow: hidden;
}
.print__body {
  padding: 22px 6px 4px;
  display: flex;
  flex-direction: column;
  flex: 1;
}
.print__title {
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.015em;
}
.print__line {
  margin-top: 6px;
  font-size: 16.5px;
  color: var(--text-2);
}
.print__metrics {
  margin-top: 16px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.metric-chip {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  padding: 5px 11px;
  border-radius: 999px;
  background: var(--bg-raised-2);
  border: 1px solid var(--hairline);
  font-size: 13px;
}
.metric-chip__k {
  color: var(--text-2);
}
.metric-chip__v {
  font-weight: 600;
  color: var(--text);
}
.metric-chip--danger {
  background: var(--danger-soft);
  border-color: transparent;
}
.metric-chip--danger .metric-chip__k,
.metric-chip--danger .metric-chip__v {
  color: var(--danger);
}
.print__who {
  margin-top: auto;
  padding-top: 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 13.5px;
  color: var(--text-3);
}
.print__go {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--accent);
  font-weight: 500;
  opacity: 0.85;
  transition:
    opacity var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.print--link:hover .print__go {
  opacity: 1;
  transform: translateX(2px);
}
@media (max-width: 960px) {
  .prints {
    grid-template-columns: 1fr;
  }
}
</style>
