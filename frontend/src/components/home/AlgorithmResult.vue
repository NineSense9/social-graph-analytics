<script setup lang="ts">
/**
 * Slide 05: Four detection methods side-by-side with full Precision/Recall/AUC metrics,
 * plus a rich bottom 2-column executive summary:
 *   Left  → Per-anomaly-type recall matrix across all 4 methods
 *   Right → Best model verdict, consensus stats, and direct CTAs (workbench + export report)
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, FileText, Trophy } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import { anomalyApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { ANOMALY_TYPES, type AnomalyTypeKey } from '@/utils/palette'
import { exportAnomalyReportPdf } from '@/utils/exporters'
import type { DetectAnomalyResponse, DetectionMethodId, MethodEvalResult } from '@/types/api'
import { useInView } from './useInView'

const props = withDefaults(defineProps<{ active?: boolean }>(), { active: false })

const store = useWorkbenchStore()
const router = useRouter()

const root = ref<HTMLElement | null>(null)
const ioSeen = useInView(root, { threshold: 0.2 })
const seen = computed(() => props.active || ioSeen.value)

const METHODS: Array<{ id: DetectionMethodId; name: string; short: string; kind: string; desc: string }> = [
  { id: 'zscore', name: '多维 Z-Score', short: 'Z-Score', kind: '统计阈值基线', desc: '度量特征偏离全网均值的标准差距离' },
  { id: 'lof', name: '局部离群因子 LOF', short: 'LOF', kind: '局部密度对比', desc: '对比近邻局部密度，识别孤立稀疏点' },
  { id: 'isolation_forest', name: '孤立森林', short: 'Isolation Forest', kind: '随机树空间切分', desc: '随机超平面递归切分六维结构空间' },
  { id: 'embedding_if', name: '谱图嵌入 + 孤立森林', short: '谱图嵌入 + IF', kind: '拓扑嵌入融合', desc: '融合拉普拉斯谱向量，识破抱团水军' },
]
const TYPE_KEYS: AnomalyTypeKey[] = ['spammer', 'clique', 'random_bot']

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
      top_k: 50,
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
  let bestIdx = -1
  cols.forEach((c, idx) => {
    if (hasTruth.value && c.res != null && metric(c.res) === best && best > 0) bestIdx = idx
  })
  return cols.map((c, idx) => ({ ...c, best: idx === bestIdx }))
})

const bestCol = computed(() => columns.value.find((c) => c.best) ?? null)

const fmt = (v: number | undefined) => (v == null || !Number.isFinite(v) ? '—' : v.toFixed(2))
const pct = (v: number | undefined) => (v == null || !Number.isFinite(v) ? '—' : `${Math.round(v * 100)}%`)

/* Smooth count-up when slide enters view */
const animProgress = ref(0)
let animRaf = 0
function playCountUp() {
  cancelAnimationFrame(animRaf)
  if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    animProgress.value = 1
    return
  }
  const start = performance.now()
  const dur = 880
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

const exportingPdf = ref(false)
const datasetName = computed(
  () => store.presets.value.find((p) => p.id === store.activePresetId.value)?.name ?? '当前数据集',
)

async function exportSummaryPdf() {
  const r = result.value
  if (!r || exportingPdf.value) return
  exportingPdf.value = true
  try {
    await exportAnomalyReportPdf(r, datasetName.value)
  } catch {
    /* toast handled by axios interceptor */
  } finally {
    exportingPdf.value = false
  }
}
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
          <span v-if="c.best" class="mcard__crown">
            <Trophy :size="12" :stroke-width="2.2" />
            最佳表现
          </span>
        </div>
        <h3 class="mcard__name">{{ c.name }}</h3>
        <p class="mcard__desc">{{ c.desc }}</p>

        <template v-if="c.res">
          <template v-if="hasTruth">
            <div class="mcard__score-row">
              <span class="mcard__big num">{{ fmt((c.res.f1 ?? 0) * animProgress) }}</span>
              <span class="mcard__unit">F1</span>
              <span class="mcard__time num">{{ c.res.runtime_ms.toFixed(1) }} ms</span>
            </div>
            <div class="mcard__bar">
              <span class="mcard__bar-fill" :style="{ width: `${Math.round((c.res.f1 || 0) * animProgress * 100)}%` }" />
            </div>
            <dl class="mcard__subgrid num">
              <div>
                <dt>精确率</dt>
                <dd>{{ fmt(c.res.precision) }}</dd>
              </div>
              <div>
                <dt>召回率</dt>
                <dd>{{ fmt(c.res.recall) }}</dd>
              </div>
              <div>
                <dt>AUC</dt>
                <dd>{{ fmt(c.res.auc) }}</dd>
              </div>
            </dl>
            <p class="mcard__hits num">
              命中 {{ c.res.tp }} · 误报 {{ c.res.fp }} · 漏报 {{ c.res.fn }}
            </p>
          </template>
          <template v-else>
            <div class="mcard__score-row">
              <span class="mcard__big num">{{ Math.round(c.res.predicted_count * animProgress) }}</span>
              <span class="mcard__unit">个可疑账号</span>
            </div>
            <p class="mcard__hits num">运行耗时 {{ c.res.runtime_ms.toFixed(1) }} ms</p>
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

    <!-- Rich Bottom 2-Column Executive Panel -->
    <div v-if="result" class="bottom-grid">
      <div v-if="hasTruth" class="matrix-card tile">
        <div class="matrix__head">
          <h4 class="matrix__title">三类异常分算法检出率</h4>
          <span class="matrix__sub">谱图嵌入补齐了传统统计对抱团水军的盲区</span>
        </div>
        <div class="matrix__table">
          <div class="matrix__row matrix__row--head">
            <span>算法</span>
            <span v-for="tk in TYPE_KEYS" :key="tk">{{ ANOMALY_TYPES[tk].short }}</span>
          </div>
          <div
            v-for="c in columns"
            :key="c.id"
            class="matrix__row"
            :class="{ 'is-best': c.best }"
          >
            <span class="matrix__method">{{ c.short }}</span>
            <span v-for="tk in TYPE_KEYS" :key="tk" class="matrix__cell num">
              <span class="mbar">
                <span
                  class="mbar__fill"
                  :class="{ 'is-zero': (c.res?.per_type_recall?.[tk] ?? 0) === 0 }"
                  :style="{ width: `${Math.round((c.res?.per_type_recall?.[tk] ?? 0) * animProgress * 100)}%` }"
                />
              </span>
              <span class="matrix__pct">{{ pct(c.res?.per_type_recall?.[tk]) }}</span>
            </span>
          </div>
        </div>
      </div>

      <div class="verdict-card tile" :class="{ 'verdict-card--full': !hasTruth }">
        <div class="verdict__body">
          <template v-if="bestCol && bestCol.res && hasTruth">
            <h4 class="verdict__title">
              {{ bestCol.name }} 夺得最佳综合表现
            </h4>
            <p class="verdict__text num">
              在 <strong>{{ result.ground_truth_anomalies }}</strong> 个真实异常账号中精准命中
              <strong>{{ bestCol.res.tp }}</strong> 个（F1 <strong>{{ fmt(bestCol.res.f1) }}</strong> · ROC-AUC
              <strong>{{ fmt(bestCol.res.auc) }}</strong>），四算法共同锁定
              <strong>{{ result.overlap_summary?.consensus_count ?? 0 }}</strong> 个高置信度异常。
            </p>
          </template>
          <template v-else>
            <h4 class="verdict__title">四种算法同场检测已完成</h4>
            <p class="verdict__text">
              进入异常检测工作台可查看 7 组深度评估图表、调整异常占比阈值、现场注入新型异常并浏览得分排行。
            </p>
          </template>
        </div>
        <div class="verdict__actions">
          <UiButton variant="primary" @click="router.push('/anomaly')">
            <span>进入异常检测工作台</span>
            <ArrowRight :size="16" :stroke-width="2" />
          </UiButton>
          <UiButton variant="secondary" :loading="exportingPdf" @click="exportSummaryPdf">
            <FileText v-if="!exportingPdf" :size="15" :stroke-width="2" />
            <span>导出检测报告 PDF</span>
          </UiButton>
        </div>
      </div>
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
  padding: 20px 20px 18px;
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
    radial-gradient(ellipse 90% 65% at 50% 0%, var(--accent-soft), transparent 72%),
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
  min-height: 22px;
}
.mcard__kind {
  font-size: 12.5px;
  color: var(--text-3);
}
.mcard__crown {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11.5px;
  font-weight: 600;
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
}
.mcard__name {
  margin-top: 5px;
  font-size: 18px;
  font-weight: 650;
  line-height: 1.25;
}
.mcard__desc {
  margin-top: 4px;
  font-size: 13px;
  color: var(--text-2);
  line-height: 1.45;
  min-height: 2.8em;
}
.mcard__score-row {
  margin-top: 12px;
  display: flex;
  align-items: baseline;
  gap: 7px;
}
.mcard__big {
  font-size: 46px;
  line-height: 1;
  font-weight: 700;
  letter-spacing: -0.03em;
  color: var(--text);
}
.mcard--best .mcard__big {
  color: var(--accent);
}
.mcard__unit {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-2);
}
.mcard__time {
  margin-left: auto;
  font-size: 12.5px;
  color: var(--text-3);
}
.mcard__bar {
  margin-top: 12px;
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
}
.mcard--best .mcard__bar-fill {
  background: var(--accent);
}
.mcard__subgrid {
  margin: 14px 0 0;
  padding-top: 12px;
  border-top: 1px solid var(--hairline);
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}
.mcard__subgrid dt {
  font-size: 11.5px;
  color: var(--text-3);
}
.mcard__subgrid dd {
  margin: 2px 0 0;
  font-size: 15px;
  font-weight: 650;
  color: var(--text);
}
.mcard__hits {
  margin-top: 10px;
  font-size: 12.5px;
  color: var(--text-3);
}

/* Bottom 2-column executive summary */
.bottom-grid {
  margin-top: var(--s-4);
  display: grid;
  grid-template-columns: minmax(0, 7.2fr) minmax(320px, 4.8fr);
  gap: var(--s-4);
  align-items: stretch;
}
.matrix-card {
  padding: 18px 22px;
}
.matrix__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.matrix__title {
  font-size: 16px;
  font-weight: 650;
}
.matrix__sub {
  font-size: 13px;
  color: var(--text-2);
}
.matrix__table {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.matrix__row {
  display: grid;
  grid-template-columns: 124px repeat(3, minmax(0, 1fr));
  align-items: center;
  gap: 14px;
  font-size: 13.5px;
}
.matrix__row--head {
  font-size: 12px;
  color: var(--text-3);
  padding-bottom: 4px;
  border-bottom: 1px solid var(--hairline);
}
.matrix__method {
  font-weight: 500;
  color: var(--text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.matrix__row.is-best .matrix__method {
  color: var(--accent);
  font-weight: 650;
}
.matrix__cell {
  display: grid;
  grid-template-columns: 1fr 38px;
  align-items: center;
  gap: 8px;
}
.mbar {
  height: 6px;
  border-radius: var(--r-pill);
  background: var(--bg-raised-2);
  overflow: hidden;
}
.mbar__fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--text-2);
}
.matrix__row.is-best .mbar__fill {
  background: var(--accent);
}
.mbar__fill.is-zero {
  background: var(--danger);
}
.matrix__pct {
  font-size: 12.5px;
  font-weight: 600;
  text-align: right;
  color: var(--text);
}

.verdict-card {
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 16px;
  background-image:
    radial-gradient(ellipse 85% 75% at 100% 0%, var(--accent-soft), transparent 72%),
    var(--tile-sheen);
}
.verdict-card--full {
  grid-column: 1 / -1;
  flex-direction: row;
  align-items: center;
}
.verdict__title {
  font-size: 18px;
  font-weight: 700;
  letter-spacing: -0.015em;
}
.verdict__text {
  margin-top: 8px;
  font-size: 14px;
  line-height: 1.65;
  color: var(--text-2);
}
.verdict__text strong {
  color: var(--text);
  font-weight: 650;
}
.verdict__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.skel {
  display: block;
  border-radius: 10px;
  background: var(--bg-active);
  animation: skel-pulse 1.4s ease-in-out infinite;
}
.skel--big {
  margin-top: 18px;
  width: 110px;
  height: 46px;
}
.skel--small {
  margin-top: 16px;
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

@media (max-width: 1080px) {
  .cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .bottom-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 600px) {
  .cards {
    grid-template-columns: 1fr;
  }
}
</style>
