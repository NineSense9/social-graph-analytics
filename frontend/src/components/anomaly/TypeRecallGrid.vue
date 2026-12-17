<script setup lang="ts">
import { computed } from 'vue'
import AnomalyGlyph from '@/components/ui/AnomalyGlyph.vue'
import { ANOMALY_TYPES, type AnomalyTypeKey } from '@/utils/palette'
import type { DetectAnomalyResponse, SystemStats } from '@/types/api'
import { METHODS, TYPE_KEYS, pct, type MethodMeta } from './anomalyMeta'

const props = defineProps<{ result: DetectAnomalyResponse; stats: SystemStats | null }>()

const methods = computed(() =>
  METHODS.map((meta) => ({ meta, r: props.result.method_results.find((x) => x.method === meta.id) })).filter(
    (m) => m.r,
  ),
)

/** Only show types that actually exist in the data (recall undefined → type absent). */
const types = computed(() =>
  TYPE_KEYS.filter((k) => methods.value.some((m) => typeof m.r?.per_type_recall?.[k] === 'number')),
)

function recall(k: AnomalyTypeKey, m: (typeof methods.value)[number]): number | undefined {
  const v = m.r?.per_type_recall?.[k]
  return typeof v === 'number' ? v : undefined
}

function joinNames(list: MethodMeta[]): string {
  if (list.length === 2 && list.every((m) => m.category === 'machine_learning')) return '两种机器学习方法'
  if (list.length === 2 && list.every((m) => m.category === 'statistical')) return '两种统计方法'
  if (list.length === methods.value.length) return '四种方法'
  return list.map((m) => m.short).join('、')
}

/** One-sentence takeaway: the anomaly type where methods disagree the most. */
const takeaway = computed(() => {
  let best: { k: AnomalyTypeKey; min: number; max: number; lo: MethodMeta[]; hi: MethodMeta[] } | null = null
  for (const k of types.value) {
    const vals = methods.value
      .map((m) => ({ meta: m.meta, v: recall(k, m) }))
      .filter((x): x is { meta: MethodMeta; v: number } => typeof x.v === 'number')
    if (!vals.length) continue
    const min = Math.min(...vals.map((x) => x.v))
    const max = Math.max(...vals.map((x) => x.v))
    if (!best || max - min > best.max - best.min) {
      best = {
        k,
        min,
        max,
        lo: vals.filter((x) => x.v === min).map((x) => x.meta),
        hi: vals.filter((x) => x.v === max).map((x) => x.meta),
      }
    }
  }
  if (!best) return ''
  const name = ANOMALY_TYPES[best.k].short
  if (best.max - best.min < 0.1) {
    return best.min >= 0.9 ? '三类异常，四种方法都能找出九成以上。' : '四种方法对三类异常的表现差不多。'
  }
  const loText = best.min <= 0.2 ? `几乎抓不到${name}` : `只找出了 ${pct(best.min)} 的${name}`
  const hiText = best.max >= 0.999 ? '能全部找出来' : `能找出 ${pct(best.max)}`
  return `${joinNames(best.lo)} ${loText}，${joinNames(best.hi)}${hiText}。`
})
</script>

<template>
  <div class="recall">
    <div class="recall__grid" :style="{ '--cols': methods.length }" role="table" aria-label="各算法对三类异常的召回率">
      <div class="recall__row recall__row--head" role="row">
        <span role="columnheader" class="recall__corner">异常类型</span>
        <span v-for="m in methods" :key="m.meta.id" role="columnheader" class="recall__mh" :title="m.meta.name">
          <span class="recall__mdot" :style="{ background: m.meta.cssColor }" aria-hidden="true" />
          {{ m.meta.abbr }}
        </span>
      </div>
      <div v-for="k in types" :key="k" class="recall__row" role="row">
        <span class="recall__type" role="rowheader">
          <AnomalyGlyph :type="k" detail="icon" :size="28" :play="false" />
          <span>
            <span class="recall__tlabel">{{ ANOMALY_TYPES[k].label }}</span>
            <span v-if="stats" class="recall__tcount num">共 {{ stats.anomaly_breakdown?.[k] ?? 0 }} 个</span>
          </span>
        </span>
        <span v-for="m in methods" :key="m.meta.id" class="recall__cell" role="cell">
          <span
            class="recall__val num"
            :class="{ 'is-low': (recall(k, m) ?? 0) < 0.5 }"
          >{{ pct(recall(k, m)) }}</span>
          <span class="recall__track" aria-hidden="true">
            <span
              class="recall__fill"
              :style="{ width: `${(recall(k, m) ?? 0) * 100}%`, background: m.meta.cssColor }"
            />
          </span>
        </span>
      </div>
    </div>
    <p v-if="takeaway" class="recall__takeaway">{{ takeaway }}</p>
  </div>
</template>

<style scoped>
.recall {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.recall__grid {
  display: grid;
  gap: 0;
}
.recall__row {
  display: grid;
  grid-template-columns: minmax(150px, 1.5fr) repeat(var(--cols), minmax(0, 1fr));
  align-items: center;
  gap: var(--s-4);
  padding: var(--s-4) 0;
  border-top: 1px solid var(--hairline);
}
.recall__row--head {
  border-top: 0;
  padding-top: 0;
  padding-bottom: var(--s-3);
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.recall__mh {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-caption);
  color: var(--text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.recall__mdot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.recall__type {
  display: flex;
  align-items: center;
  gap: var(--s-3);
}
.recall__tlabel {
  display: block;
  font-size: var(--fs-small);
  font-weight: 600;
  line-height: 1.3;
}
.recall__tcount {
  display: block;
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.recall__cell {
  display: grid;
  gap: 6px;
}
.recall__val {
  font-size: 22px;
  font-weight: 600;
  line-height: 1;
  letter-spacing: -0.01em;
}
.recall__val.is-low {
  color: var(--text-3);
}
.recall__track {
  display: block;
  height: 6px;
  border-radius: var(--r-pill);
  background: var(--bg-active);
  overflow: hidden;
}
.recall__fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  transition: width var(--dur-3) var(--ease);
}
.recall__takeaway {
  margin-top: auto;
  padding-top: var(--s-5);
  font-size: var(--fs-body);
  font-weight: 500;
  line-height: 1.45;
}
</style>
