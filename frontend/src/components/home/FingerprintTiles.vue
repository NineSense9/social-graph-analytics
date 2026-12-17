<script setup lang="ts">
/**
 * Three anomaly fingerprints backed by real HiDPI 3D Canvas specimens
 * and architectural 3-column structural telemetry bars.
 */
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowUpRight } from 'lucide-vue-next'
import AnomalySpecimenCanvas from '@/components/home/AnomalySpecimenCanvas.vue'
import type { GraphEdge, GraphNode } from '@/types/api'
import { ANOMALY_TYPES, type AnomalyTypeKey } from '@/utils/palette'

const props = withDefaults(
  defineProps<{
    nodes: GraphNode[]
    edges: GraphEdge[]
    scores: Map<string, number>
    active?: boolean
  }>(),
  { active: true },
)

const router = useRouter()
const TYPES: AnomalyTypeKey[] = ['spammer', 'clique', 'random_bot']
const TOPO_TAG: Record<AnomalyTypeKey, string> = {
  spammer: '星型辐射',
  clique: 'K6 闭合晶格',
  random_bot: '跨圈随机桥接',
}

const hoveredIdx = ref<number | null>(null)
const fmt2 = (v: number) => (Number.isFinite(v) ? v.toFixed(2) : '—')

interface Metric {
  label: string
  value: string
  highlight?: boolean
}
interface Tile {
  type: AnomalyTypeKey
  tag: string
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
      return { type, tag: TOPO_TAG[type], label, node: null, sentence: '当前数据集中没有这类账号', metrics: [] }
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
      sentence = `单向关注了 ${rep.out_degree} 人，仅 ${rep.in_degree} 人回关`
      metrics = [
        { label: '出度', value: String(rep.out_degree) },
        { label: '聚类系数', value: fmt2(rep.clustering_coef) },
        { label: '异常得分', value: scoreText(rep), highlight: true },
      ]
    } else if (type === 'clique') {
      sentence = `${group.length} 个号全互联抱团，制造虚假热度`
      metrics = [
        { label: '聚类系数', value: fmt2(rep.clustering_coef) },
        { label: '互关率', value: `${Math.round((rep.reciprocity || 0) * 100)}%` },
        { label: '异常得分', value: scoreText(rep), highlight: true },
      ]
    } else {
      const dCount = deptDegree(rep)
      sentence = `随机跨越 ${dCount} 个院系，好友互不相识`
      metrics = [
        { label: '跨院连接', value: String(dCount) },
        { label: '聚类系数', value: fmt2(rep.clustering_coef) },
        { label: '异常得分', value: scoreText(rep), highlight: true },
      ]
    }
    return { type, tag: TOPO_TAG[type], label, node: rep, sentence, metrics }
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
      :type="t.node ? 'button' : undefined"
      class="print tile"
      :class="{ 'print--link': t.node }"
      :aria-label="t.node ? `${t.label}：${t.sentence}，查看 ${t.node.nickname} 的社交圈` : undefined"
      @mouseenter="hoveredIdx = i"
      @mouseleave="hoveredIdx = null"
      @click="open(t)"
    >
      <div class="print__stage">
        <span class="print__tag">{{ t.tag }}</span>
        <AnomalySpecimenCanvas :type="t.type" :active="active" :boosted="hoveredIdx === i" />
      </div>

      <div class="print__body">
        <h3 class="print__title">{{ t.label }}</h3>
        <p class="print__line">{{ t.sentence }}</p>

        <dl v-if="t.metrics.length" class="print__stats">
          <div v-for="m in t.metrics" :key="m.label" class="pstat">
            <dd class="pstat__v num" :class="{ 'is-danger': m.highlight }">{{ m.value }}</dd>
            <dt class="pstat__k">{{ m.label }}</dt>
          </div>
        </dl>

        <div v-if="t.node" class="print__who">
          <span class="print__sample">代表样本 · {{ t.node.nickname || t.node.id }}</span>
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
  padding: 16px;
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
  border-color: color-mix(in srgb, var(--danger) 38%, var(--hairline-strong));
  transform: translateY(-5px);
  box-shadow: var(--shadow-pop);
}
.print--link:active {
  transform: translateY(-1px) scale(0.99);
}

.print__stage {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 10;
  border-radius: 18px;
  background-color: var(--bg-inset);
  background-image:
    radial-gradient(circle at 50% 50%, color-mix(in srgb, var(--danger) 10%, transparent) 0%, transparent 72%);
  border: 1px solid var(--hairline);
  overflow: hidden;
}
.print__tag {
  position: absolute;
  top: 12px;
  left: 12px;
  z-index: 2;
  padding: 3px 10px;
  border-radius: var(--r-pill);
  background: var(--nav-bg);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border: 1px solid var(--hairline);
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-2);
  pointer-events: none;
}

.print__body {
  padding: 18px 8px 4px;
  display: flex;
  flex-direction: column;
  flex: 1;
}
.print__title {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.02em;
}
.print__line {
  margin-top: 5px;
  font-size: 15px;
  color: var(--text-2);
}

.print__stats {
  margin: 16px 0 0;
  padding: 13px 0;
  border-top: 1px solid var(--hairline);
  border-bottom: 1px solid var(--hairline);
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}
.pstat {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.pstat + .pstat {
  padding-left: 10px;
  border-left: 1px solid var(--hairline);
}
.pstat__v {
  margin: 0;
  font-size: 21px;
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: -0.02em;
  color: var(--text);
}
.pstat__v.is-danger {
  color: var(--danger);
}
.pstat__k {
  font-size: 12px;
  color: var(--text-3);
}

.print__who {
  margin-top: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
  color: var(--text-3);
}
.print__sample {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.print__go {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--accent);
  font-weight: 600;
  flex-shrink: 0;
  transition: transform var(--dur-1) var(--ease);
}
.print--link:hover .print__go {
  transform: translateX(3px);
}

@media (max-width: 960px) {
  .prints {
    grid-template-columns: 1fr;
  }
}
</style>
