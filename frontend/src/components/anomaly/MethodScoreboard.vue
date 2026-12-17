<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Trophy } from 'lucide-vue-next'
import type { DetectAnomalyResponse, MethodEvalResult } from '@/types/api'
import { METHODS, score2 } from './anomalyMeta'

const props = defineProps<{ result: DetectAnomalyResponse }>()

const rows = computed(() =>
  METHODS.map((meta) => ({
    meta,
    r: props.result.method_results.find((m) => m.method === meta.id) as MethodEvalResult | undefined,
  })),
)

/** Exactly one winner: highest F1, then AUC, then the faster one. */
const bestId = computed(() => {
  if (!props.result.has_ground_truth) return null
  const list = props.result.method_results.slice()
  if (!list.length) return null
  list.sort((a, b) => b.f1 - a.f1 || b.auc - a.auc || a.runtime_ms - b.runtime_ms)
  return list[0].method
})

/* The page's one authored moment: F1 values count up when a new result lands. */
const progress = ref(1)
let raf = 0
function play() {
  cancelAnimationFrame(raf)
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    progress.value = 1
    return
  }
  const start = performance.now()
  const dur = 900
  progress.value = 0
  const step = (t: number) => {
    const k = Math.min(1, (t - start) / dur)
    progress.value = k === 1 ? 1 : 1 - Math.pow(2, -10 * k)
    if (k < 1) raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}
watch(() => props.result, play, { immediate: true })
onBeforeUnmount(() => cancelAnimationFrame(raf))

function runtime(ms: number | undefined) {
  if (ms === undefined) return '—'
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(ms < 10 ? 1 : 0)} ms`
}
</script>

<template>
  <div class="board">
    <article
      v-for="{ meta, r } in rows"
      :key="meta.id"
      class="board__card tile"
      :class="{ 'is-best': meta.id === bestId }"
    >
      <header class="board__head">
        <div>
          <h3 class="board__name">
            <span class="board__dot" :style="{ background: meta.cssColor }" aria-hidden="true" />
            {{ meta.name }}
          </h3>
          <p class="board__cat">{{ meta.categoryLabel }}</p>
        </div>
        <span v-if="meta.id === bestId" class="board__best">
          <Trophy :size="14" :stroke-width="2" />
          本次最佳
        </span>
      </header>
      <p class="board__desc">{{ meta.desc }}</p>

      <template v-if="!r">
        <p class="board__na">本次没有运行</p>
      </template>
      <template v-else-if="result.has_ground_truth">
        <div class="board__big">
          <span class="board__f1 num">{{ (r.f1 * progress).toFixed(2) }}</span>
          <span class="board__f1-label">F1</span>
        </div>
        <div class="board__bar" aria-hidden="true">
          <span
            class="board__bar-fill"
            :style="{ width: `${Math.round(r.f1 * progress * 100)}%`, background: meta.id === bestId ? 'var(--accent)' : meta.cssColor }"
          />
        </div>
        <dl class="board__metrics">
          <div>
            <dt>精确率</dt>
            <dd class="num">{{ score2(r.precision) }}</dd>
          </div>
          <div>
            <dt>召回率</dt>
            <dd class="num">{{ score2(r.recall) }}</dd>
          </div>
          <div>
            <dt>AUC</dt>
            <dd class="num">{{ score2(r.auc) }}</dd>
          </div>
        </dl>
        <p class="board__foot">
          <span><span class="num">{{ r.tp }}</span> 命中 · <span class="num">{{ r.fp }}</span> 误报 ·
          <span class="num">{{ r.fn }}</span> 漏报</span>
          <span>用时 <span class="num">{{ runtime(r.runtime_ms) }}</span></span>
        </p>
      </template>
      <template v-else>
        <div class="board__big">
          <span class="board__f1 num">{{ Math.round(r.predicted_count * progress) }}</span>
          <span class="board__f1-label">个可疑账号</span>
        </div>
        <p class="board__foot board__foot--nogt">
          当前数据没有真实标注，无法计算准确度。用时 <span class="num">{{ runtime(r.runtime_ms) }}</span>
        </p>
      </template>
    </article>
  </div>
</template>

<style scoped>
.board {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--s-4);
}
.board__card {
  position: relative;
  padding: var(--s-5);
  display: flex;
  flex-direction: column;
  transition:
    transform var(--dur-2) var(--ease),
    box-shadow var(--dur-2) var(--ease),
    border-color var(--dur-2) var(--ease);
}
.board__card:hover {
  transform: translateY(-3px);
  border-color: var(--hairline-strong);
}
.board__card.is-best {
  border-color: var(--accent);
  background-image:
    radial-gradient(ellipse 90% 65% at 50% 0%, var(--accent-soft), transparent 72%),
    var(--tile-sheen);
  box-shadow:
    0 0 0 1px var(--accent),
    var(--shadow-tile);
}
.board__card.is-best:hover {
  border-color: var(--accent);
}
:root[data-theme='light'] .board__card.is-best {
  border-color: var(--accent);
}
.board__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--s-2);
}
.board__name {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 19px;
  font-weight: 600;
  line-height: 1.25;
}
.board__dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}
.board__cat {
  margin-top: 2px;
  padding-left: 18px;
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.board__best {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 26px;
  padding: 0 10px;
  border-radius: var(--r-pill);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: var(--fs-caption);
  font-weight: 600;
  white-space: nowrap;
}
.board__desc {
  margin-top: var(--s-3);
  font-size: var(--fs-small);
  color: var(--text-2);
  line-height: 1.45;
  min-height: calc(1.45em * 2);
}
.board__big {
  margin-top: auto;
  padding-top: var(--s-5);
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.board__f1 {
  font-size: 56px;
  font-weight: 700;
  line-height: 1;
  letter-spacing: -0.03em;
}
.board__f1-label {
  font-size: var(--fs-small);
  font-weight: 600;
  color: var(--text-2);
}
.board__card.is-best .board__f1 {
  color: var(--accent);
}
.board__bar {
  margin-top: 14px;
  height: 5px;
  border-radius: var(--r-pill);
  background: var(--bg-raised-2);
  overflow: hidden;
}
.board__bar-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
}
.board__metrics {
  margin: var(--s-4) 0 0;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--s-2);
}
.board__metrics dt {
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.board__metrics dd {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
}
.board__foot {
  margin-top: var(--s-4);
  padding-top: var(--s-3);
  border-top: 1px solid var(--hairline);
  display: flex;
  justify-content: space-between;
  gap: var(--s-2);
  flex-wrap: wrap;
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.board__foot--nogt {
  line-height: 1.5;
}
.board__na {
  margin-top: var(--s-5);
  color: var(--text-3);
}
@media (max-width: 1100px) {
  .board {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .board {
    grid-template-columns: 1fr;
  }
}
</style>
