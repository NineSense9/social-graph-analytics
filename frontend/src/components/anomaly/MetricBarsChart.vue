<script setup lang="ts">
import { computed, ref } from 'vue'
import type { EChartsOption } from 'echarts'
import { chartBase, useEchart } from '@/composables/useEchart'
import { useThemeColors, withAlpha } from '@/utils/palette'
import type { DetectAnomalyResponse, DetectionMethodId } from '@/types/api'
import { METHODS } from './anomalyMeta'

const props = defineProps<{ result: DetectAnomalyResponse }>()
const colors = useThemeColors()
const el = ref<HTMLDivElement | null>(null)

const METRICS = [
  { key: 'precision', label: '精确率' },
  { key: 'recall', label: '召回率' },
  { key: 'f1', label: 'F1' },
  { key: 'auc', label: 'AUC' },
] as const

function methodColor(id: DetectionMethodId): string {
  const c = colors.value
  switch (id) {
    case 'zscore':
      return c.text3
    case 'lof':
      return c.text2
    case 'isolation_forest':
      return withAlpha(c.accent, 0.5)
    default:
      return c.accent
  }
}

const series = computed(() =>
  METHODS.map((m) => {
    const r = props.result.method_results.find((x) => x.method === m.id)
    return { meta: m, values: METRICS.map((k) => (r ? Number(r[k.key]) : 0)), present: Boolean(r) }
  }).filter((s) => s.present),
)

function build(): EChartsOption {
  const base = chartBase()
  const c = colors.value
  return {
    ...base,
    grid: { left: 4, right: 8, top: 48, bottom: 4, containLabel: true },
    legend: {
      ...(base.legend as object),
      top: 0,
      left: 0,
      itemGap: 18,
      textStyle: { color: c.text2, fontSize: 14 },
    },
    tooltip: {
      ...(base.tooltip as object),
      trigger: 'axis',
      axisPointer: { type: 'shadow', shadowStyle: { color: withAlpha(c.text, 0.04) } },
      valueFormatter: (v) => (typeof v === 'number' ? v.toFixed(3) : String(v)),
    },
    xAxis: {
      ...(base.xAxis as object),
      type: 'category',
      data: METRICS.map((m) => m.label),
      axisLabel: { color: c.text, fontSize: 15, fontWeight: 500, margin: 14 },
      splitLine: { show: false },
    },
    yAxis: {
      ...(base.yAxis as object),
      type: 'value',
      min: 0,
      max: 1,
      interval: 0.25,
      axisLabel: { color: c.text3, fontSize: 13, formatter: (v: number) => v.toFixed(2) },
    },
    series: series.value.map((s) => ({
      name: s.meta.name,
      type: 'bar',
      data: s.values,
      barMaxWidth: 22,
      barGap: '18%',
      barCategoryGap: '28%',
      itemStyle: { color: methodColor(s.meta.id), borderRadius: [6, 6, 0, 0] },
      emphasis: { focus: 'series' },
    })),
  } as EChartsOption
}

useEchart(el, build, [() => props.result])
</script>

<template>
  <div ref="el" class="chart" role="img" aria-label="四种算法的精确率、召回率、F1、AUC 对比柱状图" />
</template>

<style scoped>
.chart {
  width: 100%;
  height: 320px;
}
</style>
