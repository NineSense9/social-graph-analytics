<script setup lang="ts">
/**
 * Degree × clustering-coefficient scatter. Normal users are small dept-colored dots;
 * the three anomaly types get red symbols of different shapes.
 */
import { computed, ref } from 'vue'
import type { EChartsOption } from 'echarts'
import { chartBase, useEchart } from '@/composables/useEchart'
import type { GraphNode } from '@/types/api'
import { ANOMALY_TYPES, cssVar, deptSlot, isAnomalyGroup, withAlpha, type AnomalyTypeKey } from '@/utils/palette'
import { quantile } from 'd3-array'

const props = defineProps<{ nodes: GraphNode[] }>()

const el = ref<HTMLDivElement | null>(null)

const SYMBOL: Record<AnomalyTypeKey, string> = {
  spammer: 'triangle',
  clique: 'diamond',
  random_bot: 'rect',
}
const TYPES: AnomalyTypeKey[] = ['spammer', 'clique', 'random_bot']

const normals = computed(() => props.nodes.filter((n) => n.is_anomaly !== 1))
const byType = computed(() => {
  const m: Record<AnomalyTypeKey, GraphNode[]> = { spammer: [], clique: [], random_bot: [] }
  props.nodes.forEach((n) => {
    if (n.is_anomaly === 1 && n.anomaly_type in m) m[n.anomaly_type as AnomalyTypeKey].push(n)
  })
  return m
})

const xOf = (n: GraphNode) => Math.max(1, n.degree || 0)

function tooltipHtml(n: GraphNode, kind: string) {
  const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string)
  return `<div style="font-weight:600;font-size:15px">${esc(n.nickname || n.username || n.id)}</div>
<div style="opacity:.72;font-size:13px;margin-top:2px">${esc(n.department || '未分组')}${kind ? ' · ' + kind : ''}</div>
<div style="margin-top:6px;font-size:13px;font-variant-numeric:tabular-nums">连接数 ${n.degree} · 聚类系数 ${(n.clustering_coef || 0).toFixed(2)}</div>`
}

function buildOption(): EChartsOption | null {
  if (!props.nodes.length) return null
  const base = chartBase() as Record<string, any>
  const text2 = cssVar('--text-2')
  const text3 = cssVar('--text-3')
  const hair = cssVar('--hairline')
  const raised = cssVar('--bg-raised')
  const deptColor = (d: string) => (isAnomalyGroup(d) ? cssVar('--danger') : cssVar(`--dept-${deptSlot(d)}`))
  const anomColor: Record<AnomalyTypeKey, string> = {
    spammer: cssVar('--anom-spammer'),
    clique: cssVar('--anom-clique'),
    random_bot: cssVar('--anom-bot'),
  }
  const maxDeg = Math.max(2, ...props.nodes.map(xOf))

  const normalSeries = {
    name: '普通同学',
    type: 'scatter',
    symbolSize: 7,
    z: 2,
    data: normals.value.map((n) => ({
      value: [xOf(n), n.clustering_coef || 0],
      itemStyle: { color: withAlpha(deptColor(n.department), 0.55) },
      node: n,
    })),
    emphasis: { scale: 1.6, itemStyle: { opacity: 1 } },
    tooltip: { formatter: (p: any) => tooltipHtml(p.data.node as GraphNode, '') },
  }

  const anomalySeries = TYPES.map((t) => ({
    name: ANOMALY_TYPES[t].label,
    type: 'scatter',
    symbol: SYMBOL[t],
    symbolSize: t === 'spammer' ? 15 : 13,
    z: 5,
    itemStyle: { color: anomColor[t], borderColor: raised, borderWidth: 1.5 },
    emphasis: { scale: 1.3 },
    data: byType.value[t].map((n) => ({ value: [xOf(n), n.clustering_coef || 0], node: n })),
    tooltip: { formatter: (p: any) => tooltipHtml(p.data.node as GraphNode, ANOMALY_TYPES[t].label) },
  }))

  return {
    ...base,
    animationDuration: 600,
    grid: { left: 12, right: 24, top: 56, bottom: 12, containLabel: true },
    legend: {
      ...base.legend,
      top: 0,
      right: 8,
      itemGap: 22,
      itemWidth: 12,
      itemHeight: 12,
      data: TYPES.map((t) => ({ name: ANOMALY_TYPES[t].label, icon: SYMBOL[t] })),
    },
    tooltip: { ...base.tooltip, trigger: 'item' },
    xAxis: {
      ...base.xAxis,
      type: 'log',
      logBase: 10,
      min: 1,
      max: Math.pow(10, Math.ceil(Math.log10(maxDeg * 1.1) * 4) / 4),
      name: '连接数（对数刻度）',
      nameLocation: 'middle',
      nameGap: 32,
      nameTextStyle: { color: text2, fontSize: 13 },
      splitLine: { show: false },
      axisLine: { lineStyle: { color: hair } },
      axisLabel: { color: text3, fontSize: 13 },
    },
    yAxis: {
      ...base.yAxis,
      type: 'value',
      min: 0,
      max: 1,
      interval: 0.25,
      name: '聚类系数',
      nameLocation: 'end',
      nameGap: 16,
      nameTextStyle: { color: text2, fontSize: 13, align: 'left' },
      axisLabel: { color: text3, fontSize: 13, formatter: (v: number) => v.toFixed(2) },
    },
    series: [normalSeries, ...anomalySeries],
  } as EChartsOption
}

useEchart(el, buildOption, [() => props.nodes])

/** Data-derived caption: where each type lands relative to ordinary students. */
const caption = computed(() => {
  const ns = normals.value
  if (!ns.length) return []
  const degs = ns.map((n) => n.degree || 0).sort((a, b) => a - b)
  const ccs = ns.map((n) => n.clustering_coef || 0).sort((a, b) => a - b)
  const medDeg = quantile(degs, 0.5) ?? 0
  const medCc = quantile(ccs, 0.5) ?? 0
  const avg = (arr: number[]) => (arr.length ? arr.reduce((s, v) => s + v, 0) / arr.length : 0)
  const lines: Array<{ type: AnomalyTypeKey; text: string }> = []
  TYPES.forEach((t) => {
    const g = byType.value[t]
    if (!g.length) return
    const d = avg(g.map((n) => n.degree || 0))
    const c = avg(g.map((n) => n.clustering_coef || 0))
    const horiz = d > medDeg * 2.5 ? '最右边' : d < medDeg * 0.6 ? '左边' : '中间'
    const vert = c > Math.max(0.5, medCc * 1.6) ? '顶部' : c < medCc * 0.35 ? '底部' : '中部'
    lines.push({
      type: t,
      text: `${ANOMALY_TYPES[t].short}落在${horiz}${vert}：平均 ${d.toFixed(0)} 个连接，聚类系数 ${c.toFixed(2)}。`,
    })
  })
  return [
    { type: null, text: `普通同学集中在中间：中位数 ${medDeg.toFixed(0)} 个连接，聚类系数 ${medCc.toFixed(2)}。` },
    ...lines,
  ] as Array<{ type: AnomalyTypeKey | null; text: string }>
})
</script>

<template>
  <div class="scatter">
    <div class="scatter__chart tile">
      <div ref="el" class="scatter__canvas" role="img" aria-label="每个用户的连接数与聚类系数散点图" />
    </div>
    <ul class="scatter__caption">
      <li v-for="(c, i) in caption" :key="i">
        <span
          class="cap__mark"
          :class="c.type ? `cap__mark--${c.type}` : 'cap__mark--normal'"
          aria-hidden="true"
        />
        <span>{{ c.text }}</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.scatter__chart {
  padding: var(--s-5) var(--s-5) var(--s-4);
}
.scatter__canvas {
  width: 100%;
  height: min(560px, 62vh);
  min-height: 380px;
}
.scatter__caption {
  list-style: none;
  margin: var(--s-5) auto 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px var(--s-6);
  max-width: 980px;
  font-size: var(--fs-small);
  color: var(--text-2);
}
.scatter__caption li {
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.cap__mark {
  flex: none;
  width: 10px;
  height: 10px;
  transform: translateY(1px);
}
.cap__mark--normal {
  border-radius: 50%;
  background: var(--text-3);
}
.cap__mark--spammer {
  background: var(--anom-spammer);
  clip-path: polygon(50% 0, 100% 100%, 0 100%);
}
.cap__mark--clique {
  background: var(--anom-clique);
  clip-path: polygon(50% 0, 100% 50%, 50% 100%, 0 50%);
}
.cap__mark--random_bot {
  background: var(--anom-bot);
}
@media (max-width: 860px) {
  .scatter__caption {
    grid-template-columns: 1fr;
  }
}
</style>
