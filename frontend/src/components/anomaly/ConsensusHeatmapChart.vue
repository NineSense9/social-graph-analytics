<script setup lang="ts">
/**
 * 4×4 Pairwise Algorithm Consensus (Jaccard Similarity) Heatmap:
 * Visualizes result.overlap_summary.pairwise_jaccard so reviewers can see
 * how closely statistical baselines vs. graph-embedding detectors agree.
 */
import { computed, ref } from 'vue'
import type { EChartsOption } from 'echarts'
import { chartBase, useEchart } from '@/composables/useEchart'
import type { DetectAnomalyResponse } from '@/types/api'
import { cssVar, withAlpha } from '@/utils/palette'
import { METHODS } from './anomalyMeta'

const props = defineProps<{ result: DetectAnomalyResponse }>()
const el = ref<HTMLDivElement | null>(null)

const activeMethods = computed(() =>
  METHODS.filter((m) => props.result.method_results.some((r) => r.method === m.id)),
)

const consensusCount = computed(() => props.result.overlap_summary?.consensus_count ?? 0)

function buildOption(): EChartsOption | null {
  const ms = activeMethods.value
  if (!ms.length) return null
  const base = chartBase() as Record<string, any>
  const text = cssVar('--text')
  const text2 = cssVar('--text-2')
  const accent = cssVar('--accent')
  const raised = cssVar('--bg-raised')
  const bg2 = cssVar('--bg-raised-2')
  const pairMap = props.result.overlap_summary?.pairwise_jaccard ?? {}

  const labels = ms.map((m) => m.abbr)
  const cells: Array<[number, number, number]> = []

  for (let i = 0; i < ms.length; i++) {
    for (let j = 0; j < ms.length; j++) {
      if (i === j) {
        cells.push([j, i, 1])
      } else {
        const k1 = `${ms[i].id}|${ms[j].id}`
        const k2 = `${ms[j].id}|${ms[i].id}`
        const k3 = `${ms[i].id}_vs_${ms[j].id}`
        const k4 = `${ms[j].id}_vs_${ms[i].id}`
        const raw = pairMap[k1] ?? pairMap[k2] ?? pairMap[k3] ?? pairMap[k4]
        let v = raw
        if (v === undefined) {
          // Compute exact Jaccard directly from predicted_ids if key format differs
          const rA = props.result.method_results.find((r) => r.method === ms[i].id)?.predicted_ids ?? []
          const rB = props.result.method_results.find((r) => r.method === ms[j].id)?.predicted_ids ?? []
          const setA = new Set(rA)
          const setB = new Set(rB)
          const inter = [...setA].filter((x) => setB.has(x)).length
          const union = new Set([...setA, ...setB]).size
          v = union ? inter / union : 0
        }
        cells.push([j, i, Math.round(v * 100) / 100])
      }
    }
  }

  return {
    ...base,
    animationDuration: 520,
    grid: { left: 12, right: 16, top: 14, bottom: 26, containLabel: true },
    tooltip: {
      ...base.tooltip,
      trigger: 'item',
      formatter: (p: any) => {
        const [x, y, val] = p.value as [number, number, number]
        return `<div style="font-weight:650;font-size:14px">${ms[y].name} ↔ ${ms[x].name}</div>
<div style="margin-top:4px;font-size:13px;font-variant-numeric:tabular-nums">预测集合 Jaccard 相似度：<strong>${val.toFixed(2)}</strong></div>`
      },
    },
    xAxis: {
      type: 'category',
      data: labels,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: text2, fontSize: 12.5, fontWeight: 500 },
    },
    yAxis: {
      type: 'category',
      data: labels,
      inverse: true,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: text2, fontSize: 12.5, fontWeight: 500 },
    },
    visualMap: {
      show: false,
      min: 0,
      max: 1,
      inRange: {
        color: [bg2, withAlpha(accent, 0.28), withAlpha(accent, 0.56), accent],
      },
    },
    series: [
      {
        type: 'heatmap',
        data: cells,
        itemStyle: {
          borderRadius: 10,
          borderColor: raised,
          borderWidth: 4,
        },
        label: {
          show: true,
          fontSize: 13.5,
          fontWeight: 650,
          formatter: (p: any) => Number(p.value[2]).toFixed(2),
          color: text,
        },
      },
    ],
  } as EChartsOption
}

useEchart(el, buildOption, [() => props.result])
</script>

<template>
  <div class="hm-wrap">
    <div ref="el" class="hm-chart" role="img" aria-label="四种算法预测一致性热力图" />
    <p class="hm-note num">
      四种算法完全共识锁定 <strong>{{ consensusCount }}</strong> 个高置信度异常账号
    </p>
  </div>
</template>

<style scoped>
.hm-wrap {
  display: flex;
  flex-direction: column;
}
.hm-chart {
  width: 100%;
  height: 292px;
}
.hm-note {
  margin-top: 6px;
  font-size: 13px;
  color: var(--text-2);
  text-align: center;
}
.hm-note strong {
  color: var(--accent);
  font-weight: 700;
}
</style>
