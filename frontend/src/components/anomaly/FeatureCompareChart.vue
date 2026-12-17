<script setup lang="ts">
import { computed, ref } from 'vue'
import type { EChartsOption } from 'echarts'
import { chartBase, useEchart } from '@/composables/useEchart'
import { useThemeColors, withAlpha } from '@/utils/palette'
import type { FeatureAverages } from '@/types/api'
import { FEATURE_META, featureLabel, formatFeature } from './anomalyMeta'

const props = defineProps<{ averages: FeatureAverages; featureNames: string[] }>()
const colors = useThemeColors()
const el = ref<HTMLDivElement | null>(null)

const rows = computed(() => {
  const names = props.featureNames?.length ? props.featureNames : Object.keys(props.averages.normal ?? {})
  return names.map((key) => {
    const n = Number(props.averages.normal?.[key] ?? 0)
    const a = Number(props.averages.anomaly?.[key] ?? 0)
    const max = Math.max(Math.abs(n), Math.abs(a)) || 1
    return { key, label: featureLabel(key), n, a, nn: Math.abs(n) / max, na: Math.abs(a) / max }
  })
})

function ratioText(n: number, a: number): string {
  if (n === 0 && a === 0) return '两者相同'
  if (n === 0) return '正常人几乎为 0'
  const r = a / n
  if (r >= 1.15) return `异常账号是正常人的 ${r.toFixed(1)} 倍`
  if (r <= 0.87) return `异常账号只有正常人的 ${Math.round(r * 100)}%`
  return '两者接近'
}

/** One-line takeaway: the feature with the biggest relative gap. */
const takeaway = computed(() => {
  let best: (typeof rows.value)[number] | null = null
  let bestGap = 0
  for (const r of rows.value) {
    const lo = Math.min(Math.abs(r.n), Math.abs(r.a))
    const hi = Math.max(Math.abs(r.n), Math.abs(r.a))
    const gap = lo === 0 ? (hi > 0 ? Infinity : 0) : hi / lo
    if (gap > bestGap) {
      bestGap = gap
      best = r
    }
  }
  if (!best || bestGap < 1.2) return ''
  return `差别最大的是「${best.label}」：${ratioText(best.n, best.a)}。`
})

function build(): EChartsOption {
  const base = chartBase()
  const c = colors.value
  const list = rows.value.slice().reverse() // first feature on top
  const normalColor = c.text3
  const anomalyColor = c.danger
  return {
    ...base,
    grid: { left: 4, right: 72, top: 40, bottom: 0, containLabel: true },
    legend: {
      ...(base.legend as object),
      top: 0,
      left: 0,
      itemGap: 18,
      data: ['正常账号', '异常账号'],
      textStyle: { color: c.text2, fontSize: 14 },
    },
    tooltip: {
      ...(base.tooltip as object),
      trigger: 'axis',
      axisPointer: { type: 'shadow', shadowStyle: { color: withAlpha(c.text, 0.04) } },
      formatter: (params: unknown) => {
        const arr = params as Array<{ dataIndex: number }>
        const r = list[arr[0]?.dataIndex ?? 0]
        if (!r) return ''
        const hint = FEATURE_META[r.key]?.hint ?? ''
        return `<div style="font-weight:600;margin-bottom:4px">${r.label}</div>
          <div style="color:${c.text2};font-size:13px;margin-bottom:8px">${hint}</div>
          <div>正常账号平均 <b>${formatFeature(r.key, r.n)}</b></div>
          <div>异常账号平均 <b style="color:${anomalyColor}">${formatFeature(r.key, r.a)}</b></div>
          <div style="color:${c.text2};font-size:13px;margin-top:6px">${ratioText(r.n, r.a)}</div>`
      },
    },
    xAxis: { type: 'value', min: 0, max: 1, show: false },
    yAxis: {
      ...(base.yAxis as object),
      type: 'category',
      data: list.map((r) => r.label),
      axisLabel: { color: c.text, fontSize: 15, margin: 16 },
      splitLine: { show: false },
    },
    series: [
      {
        name: '正常账号',
        type: 'bar',
        data: list.map((r) => r.nn),
        barWidth: 12,
        barGap: '40%',
        barCategoryGap: '36%',
        itemStyle: { color: normalColor, borderRadius: [0, 6, 6, 0] },
        label: {
          show: true,
          position: 'right',
          color: c.text2,
          fontSize: 13,
          formatter: (p: { dataIndex: number }) => formatFeature(list[p.dataIndex].key, list[p.dataIndex].n),
        },
      },
      {
        name: '异常账号',
        type: 'bar',
        data: list.map((r) => r.na),
        barWidth: 12,
        itemStyle: { color: anomalyColor, borderRadius: [0, 6, 6, 0] },
        label: {
          show: true,
          position: 'right',
          color: anomalyColor,
          fontWeight: 600,
          fontSize: 13,
          formatter: (p: { dataIndex: number }) => formatFeature(list[p.dataIndex].key, list[p.dataIndex].a),
        },
      },
    ],
  } as EChartsOption
}

useEchart(el, build, [() => props.averages])
</script>

<template>
  <div class="feat">
    <div ref="el" class="feat__chart" role="img" aria-label="正常账号与异常账号六项结构特征平均值对比" />
    <p v-if="takeaway" class="feat__takeaway">{{ takeaway }}</p>
    <p class="feat__note">每项特征单独缩放到同一长度比较，数字是真实平均值。</p>
  </div>
</template>

<style scoped>
.feat__chart {
  width: 100%;
  height: 400px;
}
.feat__takeaway {
  margin-top: var(--s-4);
  font-size: var(--fs-body);
  font-weight: 500;
}
.feat__note {
  margin-top: 4px;
  font-size: var(--fs-caption);
  color: var(--text-3);
}
</style>
