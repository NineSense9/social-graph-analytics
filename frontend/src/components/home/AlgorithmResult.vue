<script setup lang="ts">
/**
 * Four detection methods side by side. Uses the cached detection result if it matches
 * the current graph, otherwise runs detection (no write-back) the first time this
 * section scrolls into view.
 */
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import UiButton from '@/components/ui/UiButton.vue'
import { anomalyApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import type { DetectAnomalyResponse, DetectionMethodId, MethodEvalResult } from '@/types/api'
import { useInView } from './useInView'

const store = useWorkbenchStore()
const router = useRouter()

const root = ref<HTMLElement | null>(null)
const seen = useInView(root, { threshold: 0.2 })

const METHODS: Array<{ id: DetectionMethodId; name: string; kind: string }> = [
  { id: 'zscore', name: 'Z-Score', kind: '统计方法' },
  { id: 'lof', name: 'LOF', kind: '局部密度' },
  { id: 'isolation_forest', name: 'Isolation Forest', kind: '机器学习' },
  { id: 'embedding_if', name: '谱图嵌入 + 孤立森林', kind: '图嵌入 + 机器学习' },
]

const running = ref(false)
const failed = ref(false)
/** Graph version the cached result is trusted for; a mutation invalidates it. */
let trustedVersion = `${store.graphVersion.value}|${store.activePresetId.value}`

const result = computed<DetectAnomalyResponse | null>(() => {
  const r = store.lastDetectResult.value
  if (!r) return null
  const n = store.stats.value?.node_count
  if (n != null && r.total_nodes !== n) return null
  if (trustedVersion !== `${store.graphVersion.value}|${store.activePresetId.value}`) return null
  return r
})

async function run() {
  if (running.value) return
  const s = store.stats.value
  if (s && s.node_count === 0) return
  running.value = true
  failed.value = false
  const ratio = s && s.node_count ? s.anomaly_count / s.node_count : 0
  const contamination = ratio > 0 ? Math.min(0.5, Math.max(0.01, ratio)) : 0.06
  const version = `${store.graphVersion.value}|${store.activePresetId.value}`
  try {
    const res = await anomalyApi.detect({
      methods: ['zscore', 'lof', 'isolation_forest', 'embedding_if'],
      contamination,
      primary_method: 'embedding_if',
      top_k: 20,
      write_back: false,
    })
    trustedVersion = version
    store.setLastDetectResult(res)
  } catch {
    failed.value = true
  } finally {
    running.value = false
  }
}

watch(
  () => [seen.value, result.value, store.graphVersion.value, store.activePresetId.value, store.stats.value?.node_count] as const,
  ([isSeen, res]) => {
    if (isSeen && !res && !running.value && !failed.value) run()
  },
  { immediate: true },
)
// A dataset change should allow a fresh attempt even after a failure.
watch([store.graphVersion, store.activePresetId], () => {
  failed.value = false
})

const hasTruth = computed(() => Boolean(result.value?.has_ground_truth))

const columns = computed(() => {
  const r = result.value
  if (!r) return []
  const byId = new Map<string, MethodEvalResult>(r.method_results.map((m) => [m.method, m]))
  const cols = METHODS.map((m) => ({ ...m, res: byId.get(m.id) ?? null }))
  const metric = (x: MethodEvalResult | null) => (x ? (hasTruth.value ? x.f1 : x.auc) : -1)
  const best = Math.max(...cols.map((c) => metric(c.res)))
  return cols.map((c) => ({ ...c, best: hasTruth.value && c.res != null && metric(c.res) === best && best > 0 }))
})

const summary = computed(() => {
  const r = result.value
  if (!r) return ''
  if (!r.has_ground_truth) {
    return '这份数据没有标注哪些账号是假的，所以算不出 F1。每种算法都会给每个账号打一个异常得分，得分越高越可疑；下面是每种算法圈出的可疑账号数。'
  }
  const best = columns.value.find((c) => c.best)?.res
  if (!best) return ''
  const label = METHODS.find((m) => m.id === best.method)?.name ?? best.method_label
  return `${label} 在 ${r.ground_truth_anomalies} 个真实异常账号中找出了 ${best.tp} 个，误报 ${best.fp} 个，漏掉 ${best.fn} 个。`
})

const fmt = (v: number | undefined) => (v == null || !Number.isFinite(v) ? '—' : v.toFixed(2))
</script>

<template>
  <div ref="root" class="result">
    <div class="board tile" :aria-busy="running">
      <template v-if="result">
        <div
          v-for="c in columns"
          :key="c.id"
          class="col"
          :class="{ 'col--best': c.best }"
        >
          <p class="col__name">{{ c.name }}</p>
          <p class="col__kind">{{ c.kind }}</p>
          <template v-if="c.res">
            <template v-if="hasTruth">
              <p class="col__big num">{{ fmt(c.res.f1) }}</p>
              <p class="col__unit">F1</p>
              <p class="col__sub num">AUC {{ fmt(c.res.auc) }}</p>
            </template>
            <template v-else>
              <p class="col__big num">{{ c.res.predicted_count }}</p>
              <p class="col__unit">个可疑账号</p>
              <p class="col__sub num">用时 {{ c.res.runtime_ms.toFixed(0) }} ms</p>
            </template>
          </template>
          <p v-else class="col__sub">这次没有运行</p>
        </div>
      </template>
      <template v-else-if="running || !failed">
        <div v-for="m in METHODS" :key="m.id" class="col">
          <p class="col__name">{{ m.name }}</p>
          <p class="col__kind">{{ m.kind }}</p>
          <span class="skel skel--big" />
          <span class="skel skel--small" />
        </div>
      </template>
      <div v-else class="board__error">
        <p>检测没有跑完，可能是后端暂时不可用。</p>
        <UiButton variant="secondary" @click="run">重新运行检测</UiButton>
      </div>
    </div>

    <p class="result__summary">
      <template v-if="result">{{ summary }}</template>
      <template v-else-if="running">正在用四种算法检测全部账号…</template>
    </p>

    <div class="result__cta">
      <UiButton variant="primary" size="lg" @click="router.push('/anomaly')">查看完整检测结果</UiButton>
    </div>
  </div>
</template>

<style scoped>
.board {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  padding: var(--s-7) var(--s-5);
  min-height: 300px;
}
.col {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 0 var(--s-4);
  border-left: 1px solid var(--hairline);
}
.col:first-child {
  border-left: 0;
}
.col__name {
  font-size: var(--fs-body);
  font-weight: 600;
  min-height: 2.9em;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  text-wrap: balance;
}
.col__kind {
  margin-top: 2px;
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.col__big {
  margin-top: var(--s-5);
  font-size: 64px;
  line-height: 1;
  font-weight: 700;
  letter-spacing: -0.03em;
  color: var(--text);
  transition: color var(--dur-2) var(--ease);
}
.col--best .col__big {
  color: var(--accent);
}
.col__unit {
  margin-top: 6px;
  font-size: var(--fs-small);
  color: var(--text-2);
}
.col--best .col__unit {
  color: var(--accent);
}
.col__sub {
  margin-top: var(--s-4);
  font-size: var(--fs-small);
  color: var(--text-2);
}
.skel {
  display: block;
  border-radius: 10px;
  background: var(--bg-active);
  animation: skel-pulse 1.4s ease-in-out infinite;
}
.skel--big {
  margin-top: var(--s-5);
  width: 120px;
  height: 64px;
}
.skel--small {
  margin-top: var(--s-4);
  width: 84px;
  height: 16px;
}
@keyframes skel-pulse {
  50% {
    opacity: 0.45;
  }
}
.board__error {
  grid-column: 1 / -1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--s-4);
  color: var(--text-2);
}
.result__summary {
  margin: var(--s-6) auto 0;
  max-width: 62ch;
  min-height: 1.6em;
  text-align: center;
  font-size: var(--fs-body);
  color: var(--text-2);
}
.result__cta {
  margin-top: var(--s-6);
  display: flex;
  justify-content: center;
}
@media (max-width: 860px) {
  .board {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    row-gap: var(--s-7);
  }
  .col:nth-child(3) {
    border-left: 0;
  }
}
</style>
