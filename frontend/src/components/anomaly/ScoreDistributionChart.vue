<script setup lang="ts">
/**
 * Ranked anomaly score separation curve & threshold cliff chart:
 * Shows how sharply real anomalies separate from normal users along the primary method's score ranking.
 */
import { computed, ref } from 'vue'
import type { EChartsOption } from 'echarts'
import { chartBase, useEchart } from '@/composables/useEchart'
import type { DetectAnomalyResponse } from '@/types/api'
import { ANOMALY_TYPES, cssVar, withAlpha, type AnomalyTypeKey } from '@/utils/palette'
import { METHOD_BY_ID } from './anomalyMeta'

const props = defineProps<{ result: DetectAnomalyResponse }>()
const el = ref<HTMLDivElement | null>(null)

const topItems = computed(() => props.result.rankings.slice(0, 40))

function buildOption(): EChartsOption | null {
  const items = topItems.value
  if (!items.length) return null
  const base = chartBase() as Record<string, any>
  const text2 = cssVar('--text-2')
  const text3 = cssVar('--text-3')
  const hair = cssVar('--hairline')
  const accent = cssVar('--accent')
  const danger = cssVar('--danger')
  const raised = cssVar('--bg-raised')

  const predicted = items.filter((i) => i.predicted_anomaly === 1)
  const cutoff = predicted.length ? predicted[predicted.length - 1].anomaly_score : null
  const methodName = METHOD_BY_ID[props.result.primary_method]?.short ?? props.result.primary_method

  const esc = (s: string) =>
    s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string)

  return {
    ...base,
    animationDuration: 580,
    grid: { left: 12, right: 20, top: 34, bottom: 26, containLabel: true },
    tooltip: {
      ...base.tooltip,
      trigger: 'item',
      formatter: (p: any) => {
        const it = items[p.dataIndex]
        if (!it) return ''
        const aMeta = it.is_anomaly === 1 && it.anomaly_type in ANOMALY_TYPES
          ? ANOMALY_TYPES[it.anomaly_type as AnomalyTypeKey].label
          : '正常账号'
        return `<div style="font-weight:650;font-size:14px">#${it.rank} ${esc(it.nickname || it.id)}</div>
<div style="opacity:.75;font-size:12.5px;margin-top:2px">${esc(it.department)} · ${aMeta}</div>
<div style="margin-top:6px;font-size:13px;font-variant-numeric:tabular-nums">${esc(methodName)} 得分：<strong>${it.anomaly_score.toFixed(3)}</strong>（${it.eval_tag}）</div>`
      },
    },
    xAxis: {
      ...base.xAxis,
      type: 'category',
      data: items.map((i) => `#${i.rank}`),
      axisLabel: { color: text3, fontSize: 11.5, interval: Math.max(0, Math.floor(items.length / 8) - 1) },
      axisLine: { lineStyle: { color: hair } },
    },
    yAxis: {
      ...base.yAxis,
      type: 'value',
      min: 0,
      max: 1,
      interval: 0.25,
      name: `${methodName} 得分`,
      nameTextStyle: { color: text2, fontSize: 12, align: 'left' },
      axisLabel: { color: text3, fontSize: 12, formatter: (v: number) => v.toFixed(2) },
    },
    series: [
      {
        name: '得分曲线',
        type: 'line',
        smooth: 0.25,
        showSymbol: true,
        symbolSize: (_val: any, params: any) => (items[params.dataIndex]?.is_anomaly === 1 ? 9 : 6),
        lineStyle: { color: accent, width: 2 },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: withAlpha(accent, 0.22) },
              { offset: 1, color: withAlpha(accent, 0.01) },
            ],
          },
        },
        data: items.map((it) => ({
          value: it.anomaly_score,
          itemStyle: {
            color: it.is_anomaly === 1 ? danger : accent,
            borderColor: raised,
            borderWidth: 1.5,
          },
        })),
        markLine: cutoff != null
          ? {
              silent: true,
              symbol: 'none',
              lineStyle: { color: danger, type: 'dashed', width: 1.4 },
              label: {
                color: danger,
                fontSize: 11.5,
                fontWeight: 600,
                backgroundColor: raised,
                padding: [2, 6],
                borderRadius: 4,
                position: 'insideEndTop',
                formatter: `判定阈值 ${cutoff.toFixed(2)}`,
              },
              data: [{ yAxis: cutoff }],
            }
          : undefined,
      },
    ],
  } as EChartsOption
}

useEchart(el, buildOption, [() => props.result])
</script>

<template>
  <div ref="el" class="dist-chart" role="img" aria-label="异常得分排序曲线与阈值分离图" />
</template>

<style scoped>
.dist-chart {
  width: 100%;
  height: 330px;
  min-height: 330px;
}
</style>
