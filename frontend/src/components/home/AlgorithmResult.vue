<script setup lang="ts">
/**
 * Four detection methods side by side, plus the signature comparison capsule strip.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import { anomalyApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import type { DetectAnomalyResponse, DetectionMethodId, MethodEvalResult } from '@/types/api'
import { useInView } from './useInView'

const props = withDefaults(defineProps<{ active?: boolean }>(), { active: false })

const store = useWorkbenchStore()
const router = useRouter()

const root = ref<HTMLElement | null>(null)
const ioSeen = useInView(root, { threshold: 0.2 })
const seen = computed(() => props.active || ioSeen.value)

const METHODS: Array<{ id: DetectionMethodId; name: string; kind: string }> = [
  { id: 'zscore', name: '多维 Z-Score', kind: '统计阈值基线' },
  { id: 'lof', name: '局部离群因子 LOF', kind: '局部密度对比' },
  { id: 'isolation_forest', name: '孤立森林', kind: '随机树空间切分' },
  { id: 'embedding_if', name: '谱图嵌入 + 孤立森林', kind: '拓扑嵌入融合' },
]

const running = ref(false)
const failed = ref(false)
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

watch([store.graphVersion, store.activePresetId], () => {
  failed.value = false
})

const hasTruth = computed(() => Boolean(result.value?.has_ground_truth))

const columns = computed(() => {
  const r = result.value
  if (!r) return []
  const byId = new Map<string, MethodEvalResult>(r.method_results.map((m) => [m.method, m]))
  const cols = METHODS.map((m) => ({ ...m, res: byId.get(m.id) ?? null }))
  const metric = (x: MethodEvalResult | null) => (x ? (hasTruth.value ? x.f1 ?? -1 : x.auc ?? -1) : -1)
  const best = Math.max(...cols.map((c) => metric(c.res)))
  // Prefer the last method when tied for best (Spectral+IF)
  let bestIdx = -1
  cols.forEach((c, idx) => {
    if (hasTruth.value && c.res != null && metric(c.res) === best && best > 0) bestIdx = idx
  })
  return cols.map((c, idx) => ({ ...c, best: idx === bestIdx }))
})

const bestSummary = computed(() => {
  const r = result.value
  if (!r) return null
  const winner = columns.value.find((c) => c.best)?.res
  if (!winner || !r.has_ground_truth) return null
  return {
    f1: fmt(winner.f1 ?? undefined),
    auc: fmt(winner.auc ?? undefined),
    detail: `在 ${r.ground_truth_anomalies} 个真实异常账号中命中 ${winner.tp} 个 · 误报 ${winner.fp} · 漏报 ${winner.fn}`,
  }
})

const fmt = (v: number | undefined) => (v == null || !Number.isFinite(v) ? '—' : v.toFixed(2))

/* Smooth count-up when scrolled into view or new result arrives */
const animProgress = ref(0)
let animRaf = 0
function playCountUp() {
  cancelAnimationFrame(animRaf)
  if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    animProgress.value = 1
    return
  }
  const start = performance.now()
  const dur = 950
  animProgress.value = 0
  const step = (now: number) => {
    const t = Math.min(1, (now - start) / dur)
    animProgress.value = t === 1 ? 1 : 1 - Math.pow(2, -10 * t)
    if (t < 1) animRaf = requestAnimationFrame(step)
  }
  animRaf = requestAnimationFrame(step)
}

watch(
  () => [seen.value, result.value] as const,
  ([isSeen, res]) => {
    if (isSeen && res) playCountUp()
  },
  { immediate: true },
)
onBeforeUnmount(() => cancelAnimationFrame(animRaf))
</script>

<template>
  <div ref="root" class="result">
    <div v-if="result" class="cards">
      <div
        v-for="c in columns"
        :key="c.id"
        class="mcard tile"
        :class="{ 'mcard--best': c.best }"
      >
        <div class="mcard__top">
          <span class="mcard__kind">{{ c.kind }}</span>
          <span v-if="c.best" class="mcard__crown">最佳表现</span>
        </div>
        <h3 class="mcard__name">{{ c.name }}</h3>

        <template v-if="c.res">
          <template v-if="hasTruth">
            <div class="mcard__score-row">
              <span class="mcard__big num">{{ fmt((c.res.f1 ?? 0) * animProgress) }}</span>
              <span class="mcard__unit">F1</span>
            </div>
            <div class="mcard__bar">
              <span class="mcard__bar-fill" :style="{ width: `${Math.round((c.res.f1 || 0) * animProgress * 100)}%` }" />
            </div>
            <div class="mcard__meta num">
              <span>AUC {{ fmt(c.res.auc ?? undefined) }}</span>
              <span>耗时 {{ c.res.runtime_ms.toFixed(1) }} ms</span>
            </div>
          </template>
          <template v-else>
            <div class="mcard__score-row">
              <span class="mcard__big num">{{ c.res.predicted_count }}</span>
              <span class="mcard__unit">个可疑账号</span>
            </div>
            <div class="mcard__meta num">
              <span>耗时 {{ c.res.runtime_ms.toFixed(1) }} ms</span>
            </div>
          </template>
        </template>
      </div>
    </div>

    <div v-else-if="running || !failed" class="cards">
      <div v-for="m in METHODS" :key="m.id" class="mcard tile">
        <span class="mcard__kind">{{ m.kind }}</span>
        <h3 class="mcard__name">{{ m.name }}</h3>
        <span class="skel skel--big" />
        <span class="skel skel--small" />
      </div>
    </div>

    <div v-else class="tile board__error">
      <p>检测没有跑完，请确认后端服务在线后重试。</p>
      <UiButton variant="secondary" @click="run">重新运行检测</UiButton>
    </div>

    <!-- Bottom signature capsule strip matching approved dark-story comp -->
    <div class="summary-strip tile">
      <div class="summary-strip__text num">
        <template v-if="bestSummary">
          <strong>四种算法同场对比 · 最佳 F1 {{ bestSummary.f1 }} · ROC-AUC {{ bestSummary.auc }}</strong>
          <span class="summary-strip__sub">{{ bestSummary.detail }}</span>
        </template>
        <template v-else>
          <strong>四种算法同场对比评估</strong>
          <span class="summary-strip__sub">进入异常检测页可调整注入比例、查看分类型检出率与完整得分榜单</span>
        </template>
      </div>
      <button type="button" class="summary-strip__link" @click="router.push('/anomaly')">
        <span>查看完整检测结果</span>
        <ArrowRight :size="16" :stroke-width="2" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.cards {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--s-4);
}
.mcard {
  padding: 24px 22px;
  display: flex;
  flex-direction: column;
  transition:
    transform var(--dur-2) var(--ease),
    border-color var(--dur-2) var(--ease),
    box-shadow var(--dur-2) var(--ease);
}
.mcard:hover {
  transform: translateY(-3px);
  border-color: var(--hairline-strong);
}
.mcard--best {
  border-color: var(--accent);
  background-image:
    radial-gradient(ellipse 90% 70% at 50% 0%, var(--accent-soft), transparent 72%),
    var(--tile-sheen);
  box-shadow:
    0 0 0 1px var(--accent),
    var(--shadow-tile);
}
.mcard--best:hover {
  border-color: var(--accent);
}
.mcard__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 24px;
}
.mcard__kind {
  font-size: 13px;
  color: var(--text-3);
}
.mcard__crown {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 10px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
}
.mcard__name {
  margin-top: 6px;
  font-size: 19px;
  font-weight: 600;
  min-height: 2.6em;
}
.mcard__score-row {
  margin-top: 16px;
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.mcard__big {
  font-size: 54px;
  line-height: 1;
  font-weight: 700;
  letter-spacing: -0.03em;
  color: var(--text);
}
.mcard--best .mcard__big {
  color: var(--accent);
}
.mcard__unit {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-2);
}
.mcard__bar {
  margin-top: 16px;
  height: 5px;
  border-radius: 999px;
  background: var(--bg-raised-2);
  overflow: hidden;
}
.mcard__bar-fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--text-3);
  transition: width 700ms var(--ease);
}
.mcard--best .mcard__bar-fill {
  background: var(--accent);
}
.mcard__meta {
  margin-top: 14px;
  display: flex;
  justify-content: space-between;
  font-size: 13.5px;
  color: var(--text-2);
}

.summary-strip {
  margin-top: var(--s-5);
  padding: 18px 26px;
  border-radius: 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
}
.summary-strip__text {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px 16px;
  font-size: 16px;
}
.summary-strip__sub {
  font-size: 14px;
  color: var(--text-2);
}
.summary-strip__link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: 0;
  background: transparent;
  color: var(--accent);
  font-size: 15.5px;
  font-weight: 600;
  cursor: pointer;
  padding: 6px 10px;
  border-radius: 999px;
  transition:
    background-color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.summary-strip__link:hover {
  background: var(--accent-soft);
  transform: translateX(2px);
}

.skel {
  display: block;
  border-radius: 10px;
  background: var(--bg-active);
  animation: skel-pulse 1.4s ease-in-out infinite;
}
.skel--big {
  margin-top: 22px;
  width: 110px;
  height: 54px;
}
.skel--small {
  margin-top: 18px;
  width: 100%;
  height: 16px;
}
@keyframes skel-pulse {
  50% {
    opacity: 0.45;
  }
}
.board__error {
  padding: 36px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  color: var(--text-2);
}

@media (max-width: 1020px) {
  .cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .cards {
    grid-template-columns: 1fr;
  }
}
</style>
