<script setup lang="ts">
/**
 * Degree × clustering-coefficient quadrant scatter (upgraded):
 * - Tight dynamic log domain so normal & anomaly distributions fill the plot without empty wastelands
 * - Median crosshairs + soft shaded structural quadrant annotations
 * - Balanced 8:4 layout with 4 interactive quadrant insight cards that highlight the matching group on hover
 */
import { computed, ref } from 'vue'
import type { EChartsOption } from 'echarts'
import { chartBase, useEchart } from '@/composables/useEchart'
import type { GraphNode } from '@/types/api'
import { ANOMALY_TYPES, cssVar, deptSlot, isAnomalyGroup, withAlpha, type AnomalyTypeKey } from '@/utils/palette'
import { quantile } from 'd3-array'

const props = defineProps<{ nodes: GraphNode[] }>()

const el = ref<HTMLDivElement | null>(null)
const focusGroup = ref<'normal' | AnomalyTypeKey | null>(null)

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

const stats = computed(() => {
  const ns = normals.value
  const degs = ns.map(xOf).sort((a, b) => a - b)
  const ccs = ns.map((n) => n.clustering_coef || 0).sort((a, b) => a - b)
  const medDeg = quantile(degs, 0.5) ?? 12
  const medCc = quantile(ccs, 0.5) ?? 0.24
  const allDegs = props.nodes.map(xOf)
  const rawMin = allDegs.length ? Math.min(...allDegs) : 1
  const rawMax = allDegs.length ? Math.max(...allDegs) : 60
  const axisMin = rawMin >= 5 ? Math.max(3, Math.floor(rawMin * 0.72)) : 1
  const axisMax = Math.max(20, Math.ceil((rawMax * 1.18) / 10) * 10)
  return { medDeg, medCc, axisMin, axisMax }
})

function tooltipHtml(n: GraphNode, kind: string) {
  const esc = (s: string) =>
    s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string)
  return `<div style="font-weight:600;font-size:15px">${esc(n.nickname || n.username || n.id)}</div>
<div style="opacity:.74;font-size:13px;margin-top:2px">${esc(n.department || '未分组')}${kind ? ' · ' + kind : ''}</div>
<div style="margin-top:6px;font-size:13px;font-variant-numeric:tabular-nums">连接数 ${n.degree} · 聚类系数 ${(n.clustering_coef || 0).toFixed(2)} · 互关率 ${Math.round((n.reciprocity || 0) * 100)}%</div>`
}

function buildOption(): EChartsOption | null {
  if (!props.nodes.length) return null
  const base = chartBase() as Record<string, any>
  const text2 = cssVar('--text-2')
  const text3 = cssVar('--text-3')
  const hair = cssVar('--hairline')
  const hairStrong = cssVar('--hairline-strong')
  const raised = cssVar('--bg-raised')
  const accent = cssVar('--accent')
  const danger = cssVar('--danger')
  const deptColor = (d: string) => (isAnomalyGroup(d) ? danger : cssVar(`--dept-${deptSlot(d)}`))
  const anomColor: Record<AnomalyTypeKey, string> = {
    spammer: cssVar('--anom-spammer'),
    clique: cssVar('--anom-clique'),
    random_bot: cssVar('--anom-bot'),
  }
  const { medDeg, medCc, axisMin, axisMax } = stats.value
  const fg = focusGroup.value

  const normalOpacity = fg && fg !== 'normal' ? 0.14 : 0.72

  const normalSeries = {
    name: '普通同学',
    type: 'scatter',
    symbolSize: fg === 'normal' ? 10 : 8.5,
    z: 2,
    data: normals.value.map((n) => ({
      value: [xOf(n), n.clustering_coef || 0],
      itemStyle: { color: withAlpha(deptColor(n.department), normalOpacity) },
      node: n,
    })),
    emphasis: { scale: 1.55, itemStyle: { opacity: 1 } },
    tooltip: { formatter: (p: any) => tooltipHtml(p.data.node as GraphNode, '') },
    markLine: {
      silent: true,
      symbol: 'none',
      lineStyle: { color: hairStrong, type: 'dashed', width: 1.1 },
      label: { color: text3, fontSize: 11.5, backgroundColor: raised, padding: [2, 6], borderRadius: 4 },
      data: [
        { xAxis: medDeg, label: { formatter: `中位度数 ${medDeg.toFixed(0)}`, position: 'insideEndTop' } },
        { yAxis: Number(medCc.toFixed(2)), label: { formatter: `中位聚类 ${medCc.toFixed(2)}`, position: 'insideEndTop' } },
      ],
    },
    markArea: {
      silent: true,
      label: { fontSize: 11.5, fontWeight: 500, distance: 10 },
      data: [
        [
          {
            name: '高聚类抱团区',
            xAxis: Math.max(axisMin, medDeg * 0.78),
            yAxis: 0.6,
            itemStyle: { color: withAlpha(danger, 0.065), borderColor: withAlpha(danger, 0.2), borderWidth: 1, borderType: 'dashed' },
            label: { color: withAlpha(danger, 0.85), position: 'insideTopRight' },
          },
          { xAxis: Math.min(axisMax, medDeg * 2.2), yAxis: 0.96 },
        ],
        [
          {
            name: '高连接星暴区',
            xAxis: Math.min(axisMax * 0.62, Math.max(medDeg * 2.4, 34)),
            yAxis: 0,
            itemStyle: { color: withAlpha(danger, 0.065), borderColor: withAlpha(danger, 0.2), borderWidth: 1, borderType: 'dashed' },
            label: { color: withAlpha(danger, 0.85), position: 'insideTop' },
          },
          { xAxis: axisMax, yAxis: 0.14 },
        ],
        [
          {
            name: '正常同窗核心区',
            xAxis: Math.max(axisMin * 1.15, medDeg * 0.56),
            yAxis: 0.09,
            itemStyle: { color: withAlpha(accent, 0.05) },
            label: { color: withAlpha(accent, 0.82), position: 'insideTopLeft' },
          },
          { xAxis: Math.min(axisMax * 0.7, medDeg * 2.0), yAxis: 0.54 },
        ],
      ],
    },
  }

  const anomalySeries = TYPES.map((t) => {
    const dim = Boolean(fg && fg !== t)
    const active = fg === t
    return {
      name: ANOMALY_TYPES[t].label,
      type: 'scatter',
      symbol: SYMBOL[t],
      symbolSize: active ? 20 : t === 'spammer' ? 16 : 14,
      z: active ? 8 : 5,
      itemStyle: {
        color: anomColor[t],
        opacity: dim ? 0.14 : 1,
        borderColor: raised,
        borderWidth: 1.8,
        shadowBlur: active ? 14 : 6,
        shadowColor: withAlpha(anomColor[t], active ? 0.6 : 0.25),
      },
      emphasis: { scale: 1.3 },
      data: byType.value[t].map((n) => ({ value: [xOf(n), n.clustering_coef || 0], node: n })),
      tooltip: { formatter: (p: any) => tooltipHtml(p.data.node as GraphNode, ANOMALY_TYPES[t].label) },
    }
  })

  return {
    ...base,
    animationDuration: 520,
    grid: { left: 16, right: 24, top: 46, bottom: 32, containLabel: true },
    legend: {
      ...base.legend,
      top: 0,
      right: 8,
      itemGap: 18,
      itemWidth: 12,
      itemHeight: 12,
      data: ['普通同学', ...TYPES.map((t) => ({ name: ANOMALY_TYPES[t].label, icon: SYMBOL[t] }))],
    },
    tooltip: { ...base.tooltip, trigger: 'item' },
    xAxis: {
      ...base.xAxis,
      type: 'log',
      logBase: 10,
      min: axisMin,
      max: axisMax,
      name: '连接数（对数刻度）',
      nameLocation: 'middle',
      nameGap: 26,
      nameTextStyle: { color: text2, fontSize: 12.5 },
      splitLine: { show: true, lineStyle: { color: hair, type: 'dashed' } },
      axisLine: { lineStyle: { color: hairStrong } },
      axisLabel: { color: text3, fontSize: 12.5 },
    },
    yAxis: {
      ...base.yAxis,
      type: 'value',
      min: 0,
      max: 1,
      interval: 0.25,
      name: '聚类系数',
      nameLocation: 'end',
      nameGap: 12,
      nameTextStyle: { color: text2, fontSize: 12.5, align: 'left' },
      axisLabel: { color: text3, fontSize: 12.5, formatter: (v: number) => v.toFixed(2) },
    },
    series: [normalSeries, ...anomalySeries],
  } as EChartsOption
}

useEchart(el, buildOption, [() => props.nodes, () => focusGroup.value])

interface QuadrantCard {
  id: 'normal' | AnomalyTypeKey
  label: string
  zone: string
  count: number
  degText: string
  ccText: string
  desc: string
  danger: boolean
}

const quadrantCards = computed<QuadrantCard[]>(() => {
  const ns = normals.value
  if (!ns.length) return []
  const avg = (arr: number[]) => (arr.length ? arr.reduce((s, v) => s + v, 0) / arr.length : 0)
  const { medDeg, medCc } = stats.value

  const out: QuadrantCard[] = [
    {
      id: 'normal',
      label: '普通同窗核心',
      zone: '中位带聚集',
      count: ns.length,
      degText: medDeg.toFixed(0),
      ccText: medCc.toFixed(2),
      desc: '熟人圈密度自然平衡，连接数与聚类系数稳定集中在中部核心区。',
      danger: false,
    },
  ]

  const meta: Record<AnomalyTypeKey, { zone: string; desc: string }> = {
    spammer: {
      zone: '最右侧底部',
      desc: '疯狂单向广撒网，连接数极端偏高，但被关注对象彼此毫无交集。',
    },
    clique: {
      zone: '中上方孤岛',
      desc: '团伙成员两两全互关，形成远超正常社群密度的异常高聚类三角。',
    },
    random_bot: {
      zone: '中下零聚类带',
      desc: '随机跨院系连接陌生人，度数看似正常但好友间聚类系数归零。',
    },
  }

  for (const t of TYPES) {
    const g = byType.value[t]
    if (!g.length) continue
    out.push({
      id: t,
      label: ANOMALY_TYPES[t].label,
      zone: meta[t].zone,
      count: g.length,
      degText: avg(g.map(xOf)).toFixed(0),
      ccText: avg(g.map((n) => n.clustering_coef || 0)).toFixed(2),
      desc: meta[t].desc,
      danger: true,
    })
  }
  return out
})
</script>

<template>
  <div class="scatter">
    <div class="scatter__chart tile">
      <div ref="el" class="scatter__canvas" role="img" aria-label="每个用户的连接数与聚类系数二维象限散点图" />
    </div>

    <div class="quads">
      <button
        v-for="q in quadrantCards"
        :key="q.id"
        type="button"
        class="quad tile"
        :class="{
          'is-danger': q.danger,
          'is-active': focusGroup === q.id,
          'is-dim': focusGroup != null && focusGroup !== q.id,
        }"
        @mouseenter="focusGroup = q.id"
        @mouseleave="focusGroup = null"
        @focus="focusGroup = q.id"
        @blur="focusGroup = null"
        @click="focusGroup = focusGroup === q.id ? null : q.id"
      >
        <div class="quad__top">
          <span class="quad__title">
            <span class="quad__mark" :class="`quad__mark--${q.id}`" aria-hidden="true" />
            {{ q.label }}
          </span>
          <span class="quad__zone">{{ q.zone }}</span>
        </div>
        <p class="quad__desc">{{ q.desc }}</p>
        <div class="quad__nums num">
          <span><strong>{{ q.count }}</strong> 人</span>
          <span>平均连接 <strong>{{ q.degText }}</strong></span>
          <span>聚类 <strong>{{ q.ccText }}</strong></span>
        </div>
      </button>
    </div>
  </div>
</template>

<style scoped>
.scatter {
  display: grid;
  grid-template-columns: minmax(0, 8.2fr) minmax(300px, 3.8fr);
  gap: var(--s-5);
  align-items: stretch;
}
.scatter__chart {
  padding: 20px 22px 14px;
  display: flex;
  flex-direction: column;
}
.scatter__canvas {
  width: 100%;
  flex: 1;
  min-height: clamp(360px, 52vh, 500px);
}

.quads {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 10px;
}
.quad {
  padding: 14px 16px;
  border-radius: 18px;
  text-align: left;
  color: inherit;
  font: inherit;
  cursor: pointer;
  transition:
    transform var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease),
    opacity var(--dur-1) var(--ease),
    box-shadow var(--dur-1) var(--ease);
}
.quad:hover,
.quad.is-active {
  transform: translateX(-3px);
  border-color: var(--hairline-strong);
}
.quad.is-danger.is-active,
.quad.is-danger:hover {
  border-color: color-mix(in srgb, var(--danger) 48%, transparent);
}
.quad.is-dim {
  opacity: 0.45;
}
.quad__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.quad__title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 650;
  color: var(--text);
}
.quad__zone {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: var(--r-pill);
  background: var(--bg-raised-2);
  color: var(--text-2);
}
.quad.is-danger .quad__zone {
  background: var(--danger-soft);
  color: var(--danger);
}
.quad__mark {
  width: 10px;
  height: 10px;
  flex-shrink: 0;
}
.quad__mark--normal {
  border-radius: 50%;
  background: var(--accent);
}
.quad__mark--spammer {
  background: var(--anom-spammer);
  clip-path: polygon(50% 0, 100% 100%, 0 100%);
}
.quad__mark--clique {
  background: var(--anom-clique);
  clip-path: polygon(50% 0, 100% 50%, 50% 100%, 0 50%);
}
.quad__mark--random_bot {
  background: var(--anom-bot);
}
.quad__desc {
  margin-top: 6px;
  font-size: 13px;
  line-height: 1.5;
  color: var(--text-2);
}
.quad__nums {
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12.5px;
  color: var(--text-3);
}
.quad__nums strong {
  color: var(--text);
  font-weight: 650;
}
.quad.is-danger .quad__nums strong {
  color: var(--danger);
}

@media (max-width: 1040px) {
  .scatter {
    grid-template-columns: 1fr;
  }
  .quads {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 640px) {
  .quads {
    grid-template-columns: 1fr;
  }
}
</style>
