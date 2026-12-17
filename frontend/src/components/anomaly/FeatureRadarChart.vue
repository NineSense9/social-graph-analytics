<script setup lang="ts">
/**
 * 6D structural feature fingerprint radar chart:
 * Compares normal users against each anomaly archetype (spammer / clique / random_bot)
 * normalized per dimension so every axis fills the radar cleanly, while tooltips report raw values.
 */
import { computed, ref } from 'vue'
import type { EChartsOption } from 'echarts'
import { chartBase, useEchart } from '@/composables/useEchart'
import type { DetectAnomalyResponse } from '@/types/api'
import { ANOMALY_TYPES, cssVar, withAlpha, type AnomalyTypeKey } from '@/utils/palette'
import { formatFeature } from './anomalyMeta'

const props = defineProps<{ result: DetectAnomalyResponse }>()
const el = ref<HTMLDivElement | null>(null)

const AXES: Array<{ key: string; label: string }> = [
  { key: 'degree', label: '连接数' },
  { key: 'in_out_ratio', label: '出入度比' },
  { key: 'clustering_coef', label: '聚类系数' },
  { key: 'pagerank', label: 'PageRank' },
  { key: 'avg_neighbor_degree', label: '邻居平均度' },
  { key: 'reciprocity', label: '互关比例' },
]

interface Profile {
  name: string
  colorKey: 'normal' | AnomalyTypeKey | 'anomaly'
  raw: number[]
}

const profiles = computed<Profile[]>(() => {
  const avgs = props.result.feature_averages
  if (!avgs) return []

  const normRaw = AXES.map((a) => Number(avgs.normal?.[a.key] ?? 0))
  const list: Profile[] = [{ name: '正常同学均值', colorKey: 'normal', raw: normRaw }]

  const types: AnomalyTypeKey[] = ['spammer', 'clique', 'random_bot']
  let addedTyped = 0
  for (const tk of types) {
    const group = props.result.rankings.filter((r) => r.is_anomaly === 1 && r.anomaly_type === tk)
    if (!group.length) continue
    addedTyped++
    const raw = AXES.map((a) => {
      const vals = group.map((g) => Number((g as unknown as Record<string, unknown>)[a.key] ?? 0))
      return vals.reduce((s, v) => s + v, 0) / vals.length
    })
    list.push({ name: ANOMALY_TYPES[tk].short, colorKey: tk, raw })
  }

  if (!addedTyped) {
    const anomRaw = AXES.map((a) => Number(avgs.anomaly?.[a.key] ?? 0))
    list.push({ name: '异常账号均值', colorKey: 'anomaly', raw: anomRaw })
  }
  return list
})

function buildOption(): EChartsOption | null {
  const list = profiles.value
  if (!list.length) return null
  const { xAxis: _x, yAxis: _y, grid: _g, ...radarBase } = chartBase() as Record<string, any>
  const text2 = cssVar('--text-2')
  const hair = cssVar('--hairline')
  const hairStrong = cssVar('--hairline-strong')

  const palette: Record<Profile['colorKey'], string> = {
    normal: cssVar('--accent'),
    spammer: cssVar('--anom-spammer'),
    clique: cssVar('--dept-5'),
    random_bot: cssVar('--dept-3'),
    anomaly: cssVar('--danger'),
  }

  const maxPerAxis = AXES.map((_, idx) => {
    const mx = Math.max(...list.map((p) => p.raw[idx]), 1e-6)
    return mx * 1.12
  })

  return {
    ...radarBase,
    animationDuration: 620,
    legend: {
      ...radarBase.legend,
      bottom: 0,
      itemWidth: 12,
      itemHeight: 8,
      itemGap: 16,
    },
    tooltip: {
      ...radarBase.tooltip,
      trigger: 'item',
      formatter: (p: any) => {
        const prof = list[p.dataIndex]
        if (!prof) return ''
        const rows = AXES.map(
          (a, idx) =>
            `<div style="display:flex;justify-content:space-between;gap:18px;font-size:12.5px;margin-top:3px">` +
            `<span style="opacity:.74">${a.label}</span>` +
            `<strong style="font-variant-numeric:tabular-nums">${formatFeature(a.key, prof.raw[idx])}</strong></div>`,
        ).join('')
        return `<div style="font-weight:650;font-size:14px;margin-bottom:6px">${prof.name}</div>${rows}`
      },
    },
    radar: {
      center: ['50%', '46%'],
      radius: '66%',
      splitNumber: 4,
      axisName: {
        color: text2,
        fontSize: 12.5,
        fontWeight: 500,
      },
      splitLine: { lineStyle: { color: hair } },
      axisLine: { lineStyle: { color: hairStrong } },
      splitArea: { show: false },
      indicator: AXES.map((a) => ({ name: a.label, max: 100 })),
    },
    series: [
      {
        type: 'radar',
        symbol: 'circle',
        symbolSize: 5,
        data: list.map((prof) => {
          const col = palette[prof.colorKey]
          return {
            name: prof.name,
            value: prof.raw.map((v, idx) => Math.round((v / maxPerAxis[idx]) * 1000) / 10),
            lineStyle: { color: col, width: prof.colorKey === 'normal' ? 2.2 : 2 },
            itemStyle: { color: col },
            areaStyle: { color: withAlpha(col, prof.colorKey === 'normal' ? 0.16 : 0.12) },
          }
        }),
      },
    ],
  } as EChartsOption
}

useEchart(el, buildOption, [() => props.result])
</script>

<template>
  <div ref="el" class="radar-chart" role="img" aria-label="六维结构特征归一化雷达图" />
</template>

<style scoped>
.radar-chart {
  width: 100%;
  height: 330px;
  min-height: 330px;
}
</style>
