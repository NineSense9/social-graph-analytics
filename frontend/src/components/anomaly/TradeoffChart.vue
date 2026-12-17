<script setup lang="ts">
/**
 * Accuracy vs. Runtime Efficiency Frontier Bubble Chart:
 * X = runtime_ms (log scale), Y = F1 (or predicted_count), Bubble size = ROC-AUC.
 */
import { ref } from 'vue'
import type { EChartsOption } from 'echarts'
import { chartBase, useEchart } from '@/composables/useEchart'
import type { DetectAnomalyResponse } from '@/types/api'
import { cssVar, withAlpha } from '@/utils/palette'
import { METHOD_BY_ID } from './anomalyMeta'

const props = defineProps<{ result: DetectAnomalyResponse }>()
const el = ref<HTMLDivElement | null>(null)

function buildOption(): EChartsOption | null {
  const rs = props.result.method_results
  if (!rs.length) return null
  const base = chartBase() as Record<string, any>
  const text = cssVar('--text')
  const text2 = cssVar('--text-2')
  const text3 = cssVar('--text-3')
  const hair = cssVar('--hairline')
  const raised = cssVar('--bg-raised')

  const colors: Record<string, string> = {
    zscore: cssVar('--dept-6'),
    lof: cssVar('--dept-5'),
    isolation_forest: cssVar('--dept-2'),
    embedding_if: cssVar('--accent'),
  }

  const hasGT = props.result.has_ground_truth
  const maxTime = Math.max(10, ...rs.map((r) => r.runtime_ms || 0.1))

  return {
    ...base,
    animationDuration: 600,
    grid: { left: 16, right: 32, top: 38, bottom: 32, containLabel: true },
    tooltip: {
      ...base.tooltip,
      trigger: 'item',
      formatter: (p: any) => {
        const r = p.data.raw
        const meta = METHOD_BY_ID[r.method as keyof typeof METHOD_BY_ID]
        return `<div style="font-weight:650;font-size:14px">${meta?.name ?? r.method}</div>
<div style="margin-top:5px;font-size:12.5px;font-variant-numeric:tabular-nums">
运行耗时：<strong>${r.runtime_ms.toFixed(1)} ms</strong><br/>
${hasGT ? `F1：<strong>${r.f1.toFixed(2)}</strong> · 精确率 ${r.precision.toFixed(2)} · 召回率 ${r.recall.toFixed(2)}<br/>ROC-AUC：<strong>${r.auc.toFixed(2)}</strong>` : `标出可疑账号：<strong>${r.predicted_count}</strong> 个`}
</div>`
      },
    },
    xAxis: {
      ...base.xAxis,
      type: 'log',
      logBase: 10,
      min: 0.05,
      max: Math.pow(10, Math.ceil(Math.log10(maxTime * 2.5))),
      name: '运行耗时 (ms，对数刻度)',
      nameLocation: 'middle',
      nameGap: 24,
      nameTextStyle: { color: text2, fontSize: 12 },
      splitLine: { show: true, lineStyle: { color: hair, type: 'dashed' } },
      axisLabel: { color: text3, fontSize: 12 },
    },
    yAxis: {
      ...base.yAxis,
      type: 'value',
      min: hasGT ? 0.4 : 0,
      max: hasGT ? 1.08 : undefined,
      name: hasGT ? 'F1 综合得分' : '可疑账号数',
      nameTextStyle: { color: text2, fontSize: 12, align: 'left' },
      axisLabel: { color: text3, fontSize: 12, formatter: (v: number) => (hasGT ? v.toFixed(2) : String(v)) },
    },
    series: [
      {
        type: 'scatter',
        data: rs.map((r) => {
          const col = colors[r.method] ?? cssVar('--accent')
          const meta = METHOD_BY_ID[r.method as keyof typeof METHOD_BY_ID]
          return {
            value: [Math.max(0.08, r.runtime_ms), hasGT ? r.f1 : r.predicted_count],
            symbolSize: hasGT ? 22 + Math.max(0, (r.auc - 0.5) * 44) : 30,
            raw: r,
            itemStyle: {
              color: withAlpha(col, 0.85),
              borderColor: raised,
              borderWidth: 2,
              shadowBlur: 14,
              shadowColor: withAlpha(col, 0.45),
            },
            label: {
              show: true,
              position: 'top',
              distance: 8,
              color: text,
              fontSize: 12,
              fontWeight: 600,
              formatter: meta?.short ?? r.method,
            },
          }
        }),
      },
    ],
  } as EChartsOption
}

useEchart(el, buildOption, [() => props.result])
</script>

<template>
  <div ref="el" class="tradeoff-chart" role="img" aria-label="四种算法精度与运行耗时权衡气泡图" />
</template>

<style scoped>
.tradeoff-chart {
  width: 100%;
  height: 318px;
  min-height: 318px;
}
</style>
