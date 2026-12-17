<script setup lang="ts">
import {
  ref,
  shallowRef,
  computed,
  watch,
  onMounted,
  onActivated,
  onBeforeUnmount,
  nextTick,
} from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import {
  ShieldAlert,
  Syringe,
  Cpu,
  Play,
  Crosshair,
  Award,
  Clock,
  CheckCircle2,
  BarChart3,
  Radar as RadarIcon,
  Layers,
  Search,
  Sparkles,
} from 'lucide-vue-next'
import { anomalyApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import type {
  DetectAnomalyResponse,
  DetectionMethodId,
  FeatureAverages,
} from '@/types/api'
import {
  FEATURE_6D_LABELS,
  METHOD_DEFINITIONS,
  formatDecimal,
  formatInt,
  formatMs,
  formatPercent,
  getAnomalyTypeMeta,
  getEvalTagMeta,
} from '@/utils/formatters'

defineOptions({ name: 'AnomalyEvalView' })

const router = useRouter()
const store = useWorkbenchStore()

// 1. Online Anomaly Injection Parameters
const injectPct = ref(6) // 3% ~ 15%
const spammerWeight = ref(40)
const cliqueWeight = ref(35)
const randomBotWeight = ref(25)
const injectSeed = ref(42)
const isInjecting = ref(false)
const isExtracting = ref(false)

// 2. Multi-Algorithm Detection Parameters
const selectedMethods = ref<DetectionMethodId[]>([
  'zscore',
  'lof',
  'isolation_forest',
  'embedding_if',
])
const contaminationPct = ref(6) // 2% ~ 20%
const primaryMethod = ref<DetectionMethodId>('embedding_if')
const topK = ref(50)
const writeBack = ref(true)
const isDetecting = ref(false)

// 3. Detection & Evaluation Result State
const evalResult = shallowRef<DetectAnomalyResponse | null>(null)
const standaloneFeatures = shallowRef<FeatureAverages | null>(null)

// 4. Leaderboard Filtering
const rankEvalFilter = ref<'ALL' | 'TP' | 'FP' | 'FN'>('ALL')
const rankTypeFilter = ref<string>('ALL')
const rankKeyword = ref('')

// 5. ECharts DOM & shallowRef Instances
const metricsChartEl = ref<HTMLDivElement | null>(null)
const perTypeChartEl = ref<HTMLDivElement | null>(null)
const featureChartEl = ref<HTMLDivElement | null>(null)

const metricsChart = shallowRef<echarts.ECharts | null>(null)
const perTypeChart = shallowRef<echarts.ECharts | null>(null)
const featureChart = shallowRef<echarts.ECharts | null>(null)

let chartResizeObserver: ResizeObserver | null = null
const seenGraphVersion = ref(-1)

// Ensure primaryMethod always belongs to selectedMethods
watch(selectedMethods, (list) => {
  if (list.length > 0 && !list.includes(primaryMethod.value)) {
    primaryMethod.value = list[list.length - 1]
  }
})

const normalizedWeights = computed(() => {
  const sum = spammerWeight.value + cliqueWeight.value + randomBotWeight.value
  if (sum <= 0) {
    return { spammer: 0.4, clique: 0.35, random_bot: 0.25 }
  }
  return {
    spammer: Number((spammerWeight.value / sum).toFixed(3)),
    clique: Number((cliqueWeight.value / sum).toFixed(3)),
    random_bot: Number((randomBotWeight.value / sum).toFixed(3)),
  }
})

const bestMethodResult = computed(() => {
  const list = evalResult.value?.method_results ?? []
  if (list.length === 0) return null
  return [...list].sort((a, b) => (b.f1 || 0) - (a.f1 || 0))[0]
})

const activeFeatureAverages = computed<FeatureAverages | null>(() => {
  return evalResult.value?.feature_averages ?? standaloneFeatures.value ?? null
})

const filteredRankings = computed(() => {
  const rows = evalResult.value?.rankings ?? []
  const kw = rankKeyword.value.trim().toLowerCase()
  return rows.filter((r) => {
    if (rankEvalFilter.value !== 'ALL' && r.eval_tag !== rankEvalFilter.value) {
      return false
    }
    if (rankTypeFilter.value !== 'ALL' && r.anomaly_type !== rankTypeFilter.value) {
      return false
    }
    if (kw) {
      const hay = `${r.id} ${r.nickname} ${r.username} ${r.department}`.toLowerCase()
      if (!hay.includes(kw)) return false
    }
    return true
  })
})

const pairwiseJaccardEntries = computed(() => {
  const map = evalResult.value?.overlap_summary?.pairwise_jaccard ?? {}
  return Object.entries(map).slice(0, 6)
})

function formatMethodShort(id: string): string {
  return METHOD_DEFINITIONS.find((m) => m.id === id)?.shortLabel || id
}

async function handleInjectAnomalies() {
  if (store.isEmptyDatabase.value) {
    ElMessage.warning('当前图数据库为空，请先加载预置数据集后再注入异常样本')
    return
  }
  isInjecting.value = true
  try {
    const w = normalizedWeights.value
    const res = await anomalyApi.inject({
      ratio: Number((injectPct.value / 100).toFixed(3)),
      spammer_weight: w.spammer,
      clique_weight: w.clique,
      random_bot_weight: w.random_bot,
      seed: injectSeed.value,
    })
    ElMessage.success(res.message)
    await Promise.all([store.refreshSystemOverview(true), store.refreshUserOptions()])
    store.notifyGraphMutated()
    // Automatically re-run multi-algorithm evaluation on the newly injected graph
    await runDetectionComparison(true)
  } finally {
    isInjecting.value = false
  }
}

async function handleExtractFeatures() {
  if (store.isEmptyDatabase.value) {
    ElMessage.warning('当前图数据库为空，请先加载预置数据集')
    return
  }
  isExtracting.value = true
  try {
    const res = await anomalyApi.extractFeatures()
    standaloneFeatures.value = res.feature_averages
    ElMessage.success(`${res.message}（共 ${res.node_count} 节点，耗时 ${res.elapsed_ms.toFixed(1)} ms）`)
    await nextTick()
    renderAllCharts()
  } finally {
    isExtracting.value = false
  }
}

async function runDetectionComparison(silent = false) {
  if (selectedMethods.value.length === 0) {
    ElMessage.warning('请至少勾选一种异常检测算法')
    return
  }
  isDetecting.value = true
  try {
    const res = await anomalyApi.detect({
      methods: selectedMethods.value,
      contamination: Number((contaminationPct.value / 100).toFixed(3)),
      primary_method: primaryMethod.value,
      top_k: topK.value,
      write_back: writeBack.value,
    })
    evalResult.value = res
    store.setLastDetectResult(res)
    if (!silent) {
      ElMessage.success(
        `已完成 ${res.method_results.length} 种算法对比评估，主高亮算法已同步至图谱`
      )
    }
    if (writeBack.value) {
      await store.refreshSystemOverview(true)
      store.notifyGraphMutated()
      seenGraphVersion.value = store.graphVersion.value
    }
    await nextTick()
    renderAllCharts()
  } catch {
    // interceptor shows toast unless silent boot
  } finally {
    isDetecting.value = false
  }
}

async function handleBootstrapPresetAndRun() {
  const defaultId = store.presets.value[0]?.id || 'campus_social'
  const loaded = await store.loadPresetById(defaultId, true)
  if (loaded) {
    seenGraphVersion.value = store.graphVersion.value
    await runDetectionComparison(false)
  }
}

function handleJumpHighlightNode(userId: string) {
  store.requestFocusInGraph(userId, true)
  router.push('/workbench')
}

// ============================================================================
// ECharts Scientific Triad Rendering
// ============================================================================

const commonToolbox = {
  show: true,
  right: 6,
  top: 0,
  feature: {
    saveAsImage: {
      title: '导出高清插图',
      pixelRatio: 2.5,
      backgroundColor: '#FFFFFF',
    },
  },
}

function ensureChartInstance(
  el: HTMLDivElement | null,
  holder: typeof metricsChart
): echarts.ECharts | null {
  if (!el) return null
  if (holder.value && holder.value.getDom() !== el) {
    holder.value.dispose()
    holder.value = null
  }
  if (!holder.value) {
    holder.value = echarts.init(el)
  }
  return holder.value
}

function renderMetricsBarChart() {
  const results = evalResult.value?.method_results ?? []
  if (results.length === 0) return
  const chart = ensureChartInstance(metricsChartEl.value, metricsChart)
  if (!chart) return

  const xLabels = results.map((r) => formatMethodShort(r.method))

  chart.setOption(
    {
      toolbox: commonToolbox,
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: '#FFFFFF',
        borderColor: '#E2E8F0',
        textStyle: { color: '#0F172A', fontSize: 12 },
        valueFormatter: (v: number) => `${(Number(v) * 100).toFixed(2)}%`,
      },
      legend: {
        top: 2,
        left: 0,
        itemWidth: 11,
        itemHeight: 11,
        textStyle: { color: '#334155', fontSize: 11.5 },
      },
      grid: {
        top: 40,
        left: 42,
        right: 16,
        bottom: 28,
      },
      xAxis: {
        type: 'category',
        data: xLabels,
        axisLine: { lineStyle: { color: '#CBD5E1' } },
        axisLabel: { color: '#334155', fontSize: 11.5, fontWeight: 600 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 1,
        axisLabel: {
          color: '#64748B',
          fontSize: 11,
          formatter: (v: number) => `${Math.round(v * 100)}%`,
        },
        splitLine: { lineStyle: { color: '#F1F5F9' } },
      },
      series: [
        {
          name: '精确率 Precision',
          type: 'bar',
          barMaxWidth: 18,
          itemStyle: { color: '#1E40AF', borderRadius: [3, 3, 0, 0] },
          data: results.map((r) => Number((r.precision || 0).toFixed(4))),
        },
        {
          name: '召回率 Recall',
          type: 'bar',
          barMaxWidth: 18,
          itemStyle: { color: '#2563EB', borderRadius: [3, 3, 0, 0] },
          data: results.map((r) => Number((r.recall || 0).toFixed(4))),
        },
        {
          name: 'F1-Score',
          type: 'bar',
          barMaxWidth: 18,
          itemStyle: { color: '#059669', borderRadius: [3, 3, 0, 0] },
          data: results.map((r) => Number((r.f1 || 0).toFixed(4))),
        },
        {
          name: 'ROC-AUC',
          type: 'bar',
          barMaxWidth: 18,
          itemStyle: { color: '#D97706', borderRadius: [3, 3, 0, 0] },
          data: results.map((r) => Number((r.auc || 0).toFixed(4))),
        },
      ],
    },
    true
  )
}

function renderPerTypeRecallChart() {
  const results = evalResult.value?.method_results ?? []
  if (results.length === 0) return
  const chart = ensureChartInstance(perTypeChartEl.value, perTypeChart)
  if (!chart) return

  const anomalyCategories = [
    { key: 'spammer', label: '刷粉营销号' },
    { key: 'clique', label: '水军互关团伙' },
    { key: 'random_bot', label: '跨社群随机号' },
  ]

  const paletteMap: Record<string, string> = {
    zscore: '#94A3B8',
    lof: '#0284C7',
    isolation_forest: '#2563EB',
    embedding_if: '#059669',
  }

  chart.setOption(
    {
      toolbox: commonToolbox,
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: '#FFFFFF',
        borderColor: '#E2E8F0',
        textStyle: { color: '#0F172A', fontSize: 12 },
        valueFormatter: (v: number) => `${(Number(v) * 100).toFixed(1)}%`,
      },
      legend: {
        top: 2,
        left: 0,
        itemWidth: 11,
        itemHeight: 11,
        textStyle: { color: '#334155', fontSize: 11.5 },
      },
      grid: {
        top: 40,
        left: 44,
        right: 16,
        bottom: 28,
      },
      xAxis: {
        type: 'category',
        data: anomalyCategories.map((c) => c.label),
        axisLine: { lineStyle: { color: '#CBD5E1' } },
        axisLabel: { color: '#334155', fontSize: 11.5, fontWeight: 600 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 1,
        axisLabel: {
          color: '#64748B',
          fontSize: 11,
          formatter: (v: number) => `${Math.round(v * 100)}%`,
        },
        splitLine: { lineStyle: { color: '#F1F5F9' } },
      },
      series: results.map((r) => ({
        name: formatMethodShort(r.method),
        type: 'bar',
        barMaxWidth: 20,
        itemStyle: {
          color: paletteMap[r.method] || '#1E40AF',
          borderRadius: [3, 3, 0, 0],
        },
        data: anomalyCategories.map((cat) =>
          Number((r.per_type_recall?.[cat.key] ?? 0).toFixed(4))
        ),
      })),
    },
    true
  )
}

function renderFeatureContrastChart() {
  const avg = activeFeatureAverages.value
  if (!avg) return
  const chart = ensureChartInstance(featureChartEl.value, featureChart)
  if (!chart) return

  const keys = [
    'degree',
    'in_out_ratio',
    'clustering_coef',
    'pagerank',
    'avg_neighbor_degree',
    'reciprocity',
  ]

  // Normalize each axis relative to max(normal, anomaly) * 1.18 so radar proportions are balanced & clear
  const indicators = keys.map((k) => {
    const nv = Number(avg.normal?.[k] ?? 0)
    const av = Number(avg.anomaly?.[k] ?? 0)
    const maxVal = Math.max(nv, av, 1e-6) * 1.2
    return {
      name: FEATURE_6D_LABELS[k]?.label || k,
      max: maxVal,
    }
  })

  const normalVec = keys.map((k) => Number(avg.normal?.[k] ?? 0))
  const anomalyVec = keys.map((k) => Number(avg.anomaly?.[k] ?? 0))

  chart.setOption(
    {
      toolbox: commonToolbox,
      tooltip: {
        trigger: 'item',
        backgroundColor: '#FFFFFF',
        borderColor: '#E2E8F0',
        textStyle: { color: '#0F172A', fontSize: 12 },
        formatter: (params: { name: string; value: number[] }) => {
          const lines = [`<strong>${params.name}</strong>`]
          keys.forEach((k, idx) => {
            const label = FEATURE_6D_LABELS[k]?.label || k
            const raw = params.value[idx]
            const disp =
              k === 'pagerank' ? `${(raw * 1000).toFixed(3)}` : raw.toFixed(3)
            lines.push(`${label}: <b>${disp}</b>`)
          })
          return lines.join('<br/>')
        },
      },
      legend: {
        top: 2,
        left: 0,
        itemWidth: 11,
        itemHeight: 11,
        textStyle: { color: '#334155', fontSize: 11.5 },
      },
      radar: {
        center: ['50%', '56%'],
        radius: '62%',
        indicator: indicators,
        axisName: {
          color: '#334155',
          fontSize: 11,
          fontWeight: 600,
        },
        splitArea: {
          areaStyle: {
            color: ['#FFFFFF', '#F8FAFC'],
          },
        },
        splitLine: {
          lineStyle: { color: '#E2E8F0' },
        },
        axisLine: {
          lineStyle: { color: '#CBD5E1' },
        },
      },
      series: [
        {
          type: 'radar',
          data: [
            {
              value: normalVec,
              name: '正常用户均值',
              symbol: 'circle',
              symbolSize: 5,
              lineStyle: { color: '#2563EB', width: 2 },
              itemStyle: { color: '#2563EB' },
              areaStyle: { color: 'rgba(37, 99, 235, 0.16)' },
            },
            {
              value: anomalyVec,
              name: '异常节点均值',
              symbol: 'diamond',
              symbolSize: 6,
              lineStyle: { color: '#DC2626', width: 2 },
              itemStyle: { color: '#DC2626' },
              areaStyle: { color: 'rgba(220, 38, 38, 0.18)' },
            },
          ],
        },
      ],
    },
    true
  )
}

function renderAllCharts() {
  renderMetricsBarChart()
  renderPerTypeRecallChart()
  renderFeatureContrastChart()
}

function resizeAllCharts() {
  metricsChart.value?.resize()
  perTypeChart.value?.resize()
  featureChart.value?.resize()
}

onMounted(async () => {
  seenGraphVersion.value = store.graphVersion.value

  if (store.lastDetectResult.value) {
    evalResult.value = store.lastDetectResult.value
    await nextTick()
    renderAllCharts()
  } else {
    const nodeCount =
      store.stats.value?.node_count ?? store.health.value?.node_count ?? 0
    if (nodeCount > 0) {
      await runDetectionComparison(true)
    }
  }

  chartResizeObserver = new ResizeObserver(() => {
    resizeAllCharts()
  })
  if (metricsChartEl.value?.parentElement) {
    chartResizeObserver.observe(metricsChartEl.value.parentElement)
  }
})

onActivated(async () => {
  await nextTick()
  resizeAllCharts()
  const nodeCount =
    store.stats.value?.node_count ?? store.health.value?.node_count ?? 0
  if (
    nodeCount > 0 &&
    (!evalResult.value || store.graphVersion.value !== seenGraphVersion.value)
  ) {
    seenGraphVersion.value = store.graphVersion.value
    await runDetectionComparison(true)
  }
})

onBeforeUnmount(() => {
  chartResizeObserver?.disconnect()
  metricsChart.value?.dispose()
  perTypeChart.value?.dispose()
  featureChart.value?.dispose()
})
</script>

<template>
  <div class="anomaly-eval-page">
    <!-- Top Console: Online Anomaly Injection + Multi-Algorithm Detection Runner -->
    <div class="console-grid">
      <!-- Card 1: Artificial Anomaly Online Injection -->
      <section class="wb-panel console-card">
        <div class="card-head">
          <h2 class="wb-section-title">
            <Syringe :size="17" :stroke-width="1.85" class="title-icon--crimson" />
            <span>人工异常节点在线注入控制台</span>
          </h2>
          <span class="wb-badge wb-badge--crimson">样本合成实验</span>
        </div>

        <p class="card-desc">
          向现有真实社交网络动态注入刷粉营销号、水军互关团伙与跨社群随机号三类结构异常样本，构建含 Ground Truth 的评测基准集。
        </p>

        <div class="slider-row">
          <div class="slider-label-top">
            <span>异常节点注入比例</span>
            <strong class="tabular-nums val-accent--crimson">{{ injectPct }}%</strong>
          </div>
          <el-slider
            v-model="injectPct"
            :min="3"
            :max="15"
            :step="1"
            :marks="{ 3: '3%', 6: '6%', 10: '10%', 15: '15%' }"
          />
        </div>

        <div class="weights-grid tabular-nums">
          <div class="weight-item">
            <label class="weight-label">刷粉营销号权重</label>
            <el-input-number
              v-model="spammerWeight"
              :min="0"
              :max="100"
              :step="5"
              size="small"
              style="width: 100%"
            />
            <span class="weight-norm">占比 {{ formatPercent(normalizedWeights.spammer, 0) }}</span>
          </div>

          <div class="weight-item">
            <label class="weight-label">水军互关团伙权重</label>
            <el-input-number
              v-model="cliqueWeight"
              :min="0"
              :max="100"
              :step="5"
              size="small"
              style="width: 100%"
            />
            <span class="weight-norm">占比 {{ formatPercent(normalizedWeights.clique, 0) }}</span>
          </div>

          <div class="weight-item">
            <label class="weight-label">跨社群随机号权重</label>
            <el-input-number
              v-model="randomBotWeight"
              :min="0"
              :max="100"
              :step="5"
              size="small"
              style="width: 100%"
            />
            <span class="weight-norm">
              占比 {{ formatPercent(normalizedWeights.random_bot, 0) }}
            </span>
          </div>
        </div>

        <div class="card-footer-bar">
          <div class="seed-field">
            <span>随机种子</span>
            <el-input-number
              v-model="injectSeed"
              :min="1"
              :max="99999"
              size="small"
              controls-position="right"
              style="width: 96px"
            />
          </div>

          <div class="footer-btns">
            <el-button
              :loading="isExtracting"
              @click="handleExtractFeatures"
            >
              提取 6 维拓扑特征
            </el-button>
            <el-button
              type="danger"
              plain
              :loading="isInjecting"
              @click="handleInjectAnomalies"
            >
              在线注入异常样本
            </el-button>
          </div>
        </div>
      </section>

      <!-- Card 2: Multi-Algorithm Detection & Comparison Runner -->
      <section class="wb-panel console-card">
        <div class="card-head">
          <h2 class="wb-section-title">
            <Cpu :size="17" :stroke-width="1.85" class="title-icon--brand" />
            <span>多算法异常检测与效果对比面板</span>
          </h2>
          <span class="wb-badge wb-badge--brand">统计 vs 机器学习</span>
        </div>

        <div class="methods-check-grid">
          <label
            v-for="m in METHOD_DEFINITIONS"
            :key="m.id"
            class="method-option-card"
            :class="{
              'method-option-card--checked': selectedMethods.includes(m.id),
            }"
          >
            <div class="method-opt-top">
              <input
                v-model="selectedMethods"
                type="checkbox"
                :value="m.id"
                class="method-checkbox"
              />
              <span class="method-opt-title">{{ m.label }}</span>
              <span
                class="wb-badge"
                :class="
                  m.category === 'machine_learning'
                    ? 'wb-badge--brand'
                    : 'wb-badge--slate'
                "
              >
                {{ m.categoryLabel }}
              </span>
            </div>
            <p class="method-opt-desc">{{ m.desc }}</p>
          </label>
        </div>

        <div class="detect-params-row">
          <div class="param-col">
            <span class="param-label">
              预期异常比例 (Contamination):
              <strong class="tabular-nums">{{ (contaminationPct / 100).toFixed(2) }}</strong>
            </span>
            <el-slider
              v-model="contaminationPct"
              :min="2"
              :max="20"
              :step="1"
              :show-tooltip="false"
            />
          </div>

          <div class="param-col">
            <span class="param-label">主图谱高亮写回算法</span>
            <el-select v-model="primaryMethod" size="default" style="width: 100%">
              <el-option
                v-for="m in METHOD_DEFINITIONS.filter((d) =>
                  selectedMethods.includes(d.id)
                )"
                :key="m.id"
                :label="m.label"
                :value="m.id"
              />
            </el-select>
          </div>
        </div>

        <div class="card-footer-bar">
          <el-checkbox v-model="writeBack">
            写回异常得分以同步主图谱红色高亮
          </el-checkbox>

          <el-button
            type="primary"
            :loading="isDetecting"
            @click="runDetectionComparison(false)"
          >
            <Play :size="14" style="margin-right: 5px" />
            运行多算法对比评估
          </el-button>
        </div>
      </section>
    </div>

    <!-- Empty / Onboarding State when DB is empty or before first run -->
    <section v-if="!evalResult" class="wb-panel empty-eval-banner">
      <div class="empty-eval-inner">
        <div class="empty-eval-icon">
          <Sparkles :size="24" :stroke-width="1.8" />
        </div>
        <h3 class="empty-eval-title">
          {{
            store.isEmptyDatabase.value
              ? '尚未加载社交图数据集'
              : '准备就绪：点击启动四类异常检测算法对比实验'
          }}
        </h3>
        <p class="empty-eval-sub">
          {{
            store.isEmptyDatabase.value
              ? '一键导入含 18 个三类已知异常节点的中文校园社交网络预置数据集，并自动生成统计方法与机器学习方法的 Precision / Recall / F1 / AUC 对比评估报告。'
              : '将同时评估多维统计 Z-Score、局部离群因子 LOF、孤立森林 Isolation Forest 与谱图嵌入 + 孤立森林四类算法。'
          }}
        </p>
        <el-button
          v-if="store.isEmptyDatabase.value"
          type="primary"
          size="large"
          :loading="store.isLoadingPreset.value || isDetecting"
          @click="handleBootstrapPresetAndRun"
        >
          一键加载预置数据集并运行对比评估
        </el-button>
        <el-button
          v-else
          type="primary"
          size="large"
          :loading="isDetecting"
          @click="runDetectionComparison(false)"
        >
          立即运行四算法对比评估
        </el-button>
      </div>
    </section>

    <!-- Results Visualization & Comparison Suite -->
    <template v-else>
      <!-- Summary Benchmark Strip -->
      <section class="wb-panel summary-strip tabular-nums">
        <div class="sum-cell">
          <span class="sum-label">评测网络总节点</span>
          <strong class="sum-val">{{ formatInt(evalResult.total_nodes) }}</strong>
        </div>
        <div class="sum-cell">
          <span class="sum-label">真实异常样本 (Ground Truth)</span>
          <strong class="sum-val sum-val--crimson">
            {{ formatInt(evalResult.ground_truth_anomalies) }}
          </strong>
        </div>
        <div class="sum-cell">
          <span class="sum-label">最优综合 F1 算法</span>
          <strong class="sum-val sum-val--emerald">
            {{ bestMethodResult?.method_label || '—' }}
            <span v-if="bestMethodResult" class="best-f1-chip">
              F1 {{ formatDecimal(bestMethodResult.f1, 4) }}
            </span>
          </strong>
        </div>
        <div class="sum-cell">
          <span class="sum-label">多算法一致共检节点数</span>
          <strong class="sum-val sum-val--brand">
            {{ formatInt(evalResult.overlap_summary?.consensus_count ?? 0) }} 个
          </strong>
        </div>
      </section>

      <!-- Middle Section: ECharts Triad -->
      <div class="charts-triad">
        <section class="wb-panel chart-card">
          <div class="chart-card-head">
            <h3 class="wb-section-title">
              <BarChart3 :size="16" class="title-icon--brand" />
              <span>多算法核心评估指标对比</span>
            </h3>
            <span class="chart-sub">Precision / Recall / F1 / ROC-AUC</span>
          </div>
          <div ref="metricsChartEl" class="echart-box" />
        </section>

        <section class="wb-panel chart-card">
          <div class="chart-card-head">
            <h3 class="wb-section-title">
              <Layers :size="16" class="title-icon--amber" />
              <span>三类异常模式分项召回率对比</span>
            </h3>
            <span class="chart-sub">机器学习显著提升水军互关团伙检出率</span>
          </div>
          <div ref="perTypeChartEl" class="echart-box" />
        </section>

        <section class="wb-panel chart-card">
          <div class="chart-card-head">
            <h3 class="wb-section-title">
              <RadarIcon :size="16" class="title-icon--crimson" />
              <span>正常 vs 异常节点 6 维拓扑特征对比</span>
            </h3>
            <span class="chart-sub">归一化多维雷达轮廓</span>
          </div>
          <div ref="featureChartEl" class="echart-box" />
        </section>
      </div>

      <!-- Detailed Quantitative Algorithm Metrics Comparison Table -->
      <section class="wb-panel detail-table-panel">
        <div class="panel-head-line">
          <h3 class="wb-section-title">
            <Award :size="16" class="title-icon--brand" />
            <span>各检测方法定量评估指标与运行耗时明细表</span>
          </h3>

          <div v-if="pairwiseJaccardEntries.length > 0" class="jaccard-pills tabular-nums">
            <span class="jaccard-caption">算法检出集 Jaccard 相似度:</span>
            <span
              v-for="[pairKey, jVal] in pairwiseJaccardEntries"
              :key="pairKey"
              class="wb-badge wb-badge--slate"
            >
              {{ pairKey.replace('_vs_', ' vs ') }}: {{ formatDecimal(jVal, 3) }}
            </span>
          </div>
        </div>

        <el-table
          :data="evalResult.method_results"
          border
          stripe
          style="width: 100%"
        >
          <el-table-column prop="method_label" label="检测算法名称" min-width="185">
            <template #default="{ row }">
              <div class="method-name-cell">
                <strong>{{ row.method_label }}</strong>
                <span
                  v-if="bestMethodResult?.method === row.method"
                  class="wb-badge wb-badge--emerald"
                >
                  最优 F1
                </span>
                <span
                  v-if="evalResult?.primary_method === row.method"
                  class="wb-badge wb-badge--brand"
                >
                  主高亮
                </span>
              </div>
            </template>
          </el-table-column>

          <el-table-column prop="category" label="方法范式" width="115" align="center">
            <template #default="{ row }">
              <span
                class="wb-badge"
                :class="
                  row.category === 'machine_learning'
                    ? 'wb-badge--brand'
                    : 'wb-badge--slate'
                "
              >
                {{ row.category === 'machine_learning' ? '机器学习' : '统计离群' }}
              </span>
            </template>
          </el-table-column>

          <el-table-column label="TP / FP / FN" width="135" align="center">
            <template #default="{ row }">
              <span class="tabular-nums">
                <strong class="txt-emerald">{{ row.tp }}</strong> /
                <span class="txt-amber">{{ row.fp }}</span> /
                <span class="txt-crimson">{{ row.fn }}</span>
              </span>
            </template>
          </el-table-column>

          <el-table-column label="精确率 Precision" width="132" align="right">
            <template #default="{ row }">
              <span class="tabular-nums">{{ formatPercent(row.precision, 2) }}</span>
            </template>
          </el-table-column>

          <el-table-column label="召回率 Recall" width="125" align="right">
            <template #default="{ row }">
              <span class="tabular-nums">{{ formatPercent(row.recall, 2) }}</span>
            </template>
          </el-table-column>

          <el-table-column label="F1-Score" width="120" align="right">
            <template #default="{ row }">
              <strong class="tabular-nums txt-brand">{{ formatDecimal(row.f1, 4) }}</strong>
            </template>
          </el-table-column>

          <el-table-column label="ROC-AUC" width="115" align="right">
            <template #default="{ row }">
              <span class="tabular-nums">{{ formatDecimal(row.auc, 4) }}</span>
            </template>
          </el-table-column>

          <el-table-column label="分类型召回率 (营销 / 团伙 / 随机)" min-width="220" align="center">
            <template #default="{ row }">
              <div class="per-type-inline tabular-nums">
                <span>营销 {{ formatPercent(row.per_type_recall?.spammer ?? 0, 0) }}</span>
                <span>·</span>
                <strong class="txt-brand">
                  团伙 {{ formatPercent(row.per_type_recall?.clique ?? 0, 0) }}
                </strong>
                <span>·</span>
                <span>随机 {{ formatPercent(row.per_type_recall?.random_bot ?? 0, 0) }}</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="计算耗时" width="115" align="right">
            <template #default="{ row }">
              <span class="tabular-nums latency-txt">
                <Clock :size="12" />
                {{ formatMs(row.runtime_ms) }}
              </span>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <!-- Bottom Section: Top-K Anomaly Score Leaderboard -->
      <section class="wb-panel leaderboard-panel">
        <div class="leaderboard-head">
          <div>
            <h3 class="wb-section-title">
              <ShieldAlert :size="17" class="title-icon--crimson" />
              <span>异常分数排行榜 (Top-{{ topK }} Anomaly Leaderboard)</span>
            </h3>
            <p class="leaderboard-sub">
              以主算法 ({{ formatMethodShort(evalResult.primary_method) }}) 归一化异常分数降序排列，点击“图谱高亮定位”自动跳转画布平滑放大聚焦该节点。
            </p>
          </div>

          <div class="leaderboard-filters">
            <el-input
              v-model="rankKeyword"
              placeholder="搜索账号昵称或 ID…"
              clearable
              size="default"
              style="width: 195px"
            >
              <template #prefix>
                <Search :size="14" />
              </template>
            </el-input>

            <el-select v-model="rankEvalFilter" style="width: 140px">
              <el-option label="全部评估判定" value="ALL" />
              <el-option label="TP 命中 (检出正确)" value="TP" />
              <el-option label="FP 误报 (正常误判)" value="FP" />
              <el-option label="FN 漏报 (未检出)" value="FN" />
            </el-select>

            <el-select v-model="rankTypeFilter" style="width: 155px">
              <el-option label="全部真实类型" value="ALL" />
              <el-option label="刷粉营销号 (spammer)" value="spammer" />
              <el-option label="水军互关团伙 (clique)" value="clique" />
              <el-option label="跨社群随机号 (random_bot)" value="random_bot" />
              <el-option label="正常用户 (normal)" value="normal" />
            </el-select>
          </div>
        </div>

        <el-table
          :data="filteredRankings"
          stripe
          border
          style="width: 100%"
          empty-text="当前筛选条件下暂无排行记录"
        >
          <el-table-column prop="rank" label="排名" width="68" align="center" fixed="left">
            <template #default="{ row }">
              <span
                class="rank-badge tabular-nums"
                :class="{ 'rank-badge--top3': row.rank <= 3 }"
              >
                #{{ row.rank }}
              </span>
            </template>
          </el-table-column>

          <el-table-column label="用户昵称 / ID" min-width="155" fixed="left">
            <template #default="{ row }">
              <div class="rank-user-cell">
                <strong class="rank-user-name">{{ row.nickname || row.id }}</strong>
                <span class="mono-id rank-user-id">{{ row.id }}</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column prop="department" label="所属分组" width="120" />

          <el-table-column label="主算法异常得分" width="185">
            <template #default="{ row }">
              <div class="rank-score-wrap tabular-nums">
                <div class="rank-score-bar-bg">
                  <div
                    class="rank-score-bar-fill"
                    :class="{
                      'rank-score-bar-fill--high': row.anomaly_score >= 0.65,
                      'rank-score-bar-fill--mid':
                        row.anomaly_score >= 0.4 && row.anomaly_score < 0.65,
                    }"
                    :style="{
                      width: `${Math.min(100, Math.round((row.anomaly_score || 0) * 100))}%`,
                    }"
                  />
                </div>
                <strong class="rank-score-num">{{ formatDecimal(row.anomaly_score, 4) }}</strong>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="各算法分项得分" min-width="235">
            <template #default="{ row }">
              <div class="sub-scores-wrap tabular-nums">
                <span
                  v-for="(sc, mKey) in row.method_scores"
                  :key="mKey"
                  class="sub-score-chip"
                >
                  {{ formatMethodShort(String(mKey)) }}:
                  <strong>{{ formatDecimal(sc, 3) }}</strong>
                </span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="预测标签" width="105" align="center">
            <template #default="{ row }">
              <span
                v-if="row.predicted_anomaly === 1"
                class="wb-badge wb-badge--crimson"
              >
                检出异常
              </span>
              <span v-else class="wb-badge wb-badge--slate">预测正常</span>
            </template>
          </el-table-column>

          <el-table-column label="真实异常类型" width="132" align="center">
            <template #default="{ row }">
              <span
                class="wb-badge"
                :class="getAnomalyTypeMeta(row.anomaly_type).badgeClass"
              >
                {{ getAnomalyTypeMeta(row.anomaly_type).label }}
              </span>
            </template>
          </el-table-column>

          <el-table-column label="评估判定" width="105" align="center">
            <template #default="{ row }">
              <span class="wb-badge" :class="getEvalTagMeta(row.eval_tag).badgeClass">
                <CheckCircle2 v-if="row.eval_tag === 'TP'" :size="12" />
                {{ getEvalTagMeta(row.eval_tag).label }}
              </span>
            </template>
          </el-table-column>

          <el-table-column label="关键拓扑特征 (度 / 聚类 / 互关率)" min-width="215">
            <template #default="{ row }">
              <div class="topo-mini-metrics tabular-nums">
                <span>度 <strong>{{ row.degree }}</strong> ({{ row.in_degree }}/{{ row.out_degree }})</span>
                <span>·</span>
                <span>聚类 <strong>{{ formatDecimal(row.clustering_coef, 3) }}</strong></span>
                <span>·</span>
                <span>互关 <strong>{{ formatPercent(row.reciprocity, 0) }}</strong></span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="跨页图谱联动" width="136" fixed="right" align="center">
            <template #default="{ row }">
              <button
                type="button"
                class="jump-highlight-btn"
                @click="handleJumpHighlightNode(row.id)"
              >
                <Crosshair :size="13" :stroke-width="1.9" />
                <span>图谱高亮定位</span>
              </button>
            </template>
          </el-table-column>
        </el-table>
      </section>
    </template>
  </div>
</template>

<style scoped>
.anomaly-eval-page {
  width: 100%;
  height: 100%;
  overflow-y: auto;
  padding: 16px 20px 30px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.console-grid {
  display: grid;
  grid-template-columns: 1fr 1.18fr;
  gap: 16px;
}

@media (max-width: 1180px) {
  .console-grid {
    grid-template-columns: 1fr;
  }
}

.console-card {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.title-icon--crimson {
  color: var(--crimson-anomaly);
}

.title-icon--brand {
  color: var(--brand-primary);
}

.title-icon--amber {
  color: var(--amber-highlight);
}

.card-desc {
  margin: 0;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
}

.slider-row {
  padding: 2px 4px 12px;
}

.slider-label-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: -4px;
}

.val-accent--crimson {
  color: var(--crimson-anomaly);
  font-size: 14px;
}

.weights-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.weight-item {
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.weight-label {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-secondary);
}

.weight-norm {
  font-size: 11px;
  color: var(--text-muted);
}

.card-footer-bar {
  margin-top: auto;
  padding-top: 6px;
  border-top: 1px solid var(--border-hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.seed-field {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-secondary);
}

.footer-btns {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* Algorithm Check Cards */
.methods-check-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.method-option-card {
  padding: 9px 11px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-canvas);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: border-color var(--duration-fast) ease, background-color var(--duration-fast) ease;
}

.method-option-card:hover {
  border-color: var(--border-strong);
}

.method-option-card--checked {
  border-color: var(--brand-border);
  background-color: #F8FBFF;
}

.method-opt-top {
  display: flex;
  align-items: center;
  gap: 7px;
}

.method-checkbox {
  accent-color: var(--brand-primary);
  width: 14px;
  height: 14px;
  cursor: pointer;
}

.method-opt-title {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--text-primary);
  flex: 1;
}

.method-opt-desc {
  margin: 0;
  font-size: 11px;
  color: var(--text-muted);
  line-height: 1.4;
}

.detect-params-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  align-items: center;
}

.param-col {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.param-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

/* Empty Onboarding Banner */
.empty-eval-banner {
  padding: 40px 24px;
  display: flex;
  justify-content: center;
  align-items: center;
}

.empty-eval-inner {
  max-width: 520px;
  text-align: center;
}

.empty-eval-icon {
  width: 48px;
  height: 48px;
  margin: 0 auto 12px;
  border-radius: 12px;
  background-color: var(--brand-soft);
  color: var(--brand-primary);
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-eval-title {
  margin: 0 0 8px;
  font-size: 16px;
  font-weight: 700;
}

.empty-eval-sub {
  margin: 0 0 18px;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.6;
}

/* Summary Strip */
.summary-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  padding: 12px 18px;
  gap: 16px;
}

@media (max-width: 960px) {
  .summary-strip {
    grid-template-columns: repeat(2, 1fr);
  }
}

.sum-cell {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.sum-label {
  font-size: 12px;
  color: var(--text-muted);
}

.sum-val {
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  display: flex;
  align-items: center;
  gap: 8px;
}

.sum-val--crimson {
  color: var(--crimson-anomaly);
}

.sum-val--emerald {
  color: var(--emerald-tp);
  font-size: 14.5px;
}

.sum-val--brand {
  color: var(--brand-primary);
}

.best-f1-chip {
  font-size: 12px;
  padding: 1px 7px;
  border-radius: var(--radius-pill);
  background-color: var(--emerald-soft);
  border: 1px solid var(--emerald-border);
}

/* ECharts Triad */
.charts-triad {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}

@media (max-width: 1260px) {
  .charts-triad {
    grid-template-columns: 1fr;
  }
}

.chart-card {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chart-card-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.chart-sub {
  font-size: 11.5px;
  color: var(--text-muted);
}

.echart-box {
  width: 100%;
  height: 280px;
}

/* Detail Comparison Table */
.detail-table-panel,
.leaderboard-panel {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.panel-head-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.jaccard-pills {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.jaccard-caption {
  font-size: 12px;
  color: var(--text-muted);
}

.method-name-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.txt-emerald {
  color: var(--emerald-tp);
}

.txt-amber {
  color: var(--amber-highlight);
}

.txt-crimson {
  color: var(--crimson-anomaly);
}

.txt-brand {
  color: var(--brand-primary);
}

.per-type-inline {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.latency-txt {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--text-secondary);
}

/* Top-K Leaderboard */
.leaderboard-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
}

.leaderboard-sub {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--text-muted);
}

.leaderboard-filters {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.rank-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 32px;
  height: 22px;
  padding: 0 6px;
  border-radius: 5px;
  background-color: var(--bg-subtle);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
}

.rank-badge--top3 {
  background-color: var(--crimson-soft);
  color: var(--crimson-anomaly);
  border: 1px solid var(--crimson-border);
}

.rank-user-cell {
  display: flex;
  flex-direction: column;
  line-height: 1.3;
}

.rank-user-name {
  color: var(--text-primary);
}

.rank-user-id {
  color: var(--text-muted);
  font-size: 11px;
}

.rank-score-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rank-score-bar-bg {
  flex: 1;
  height: 7px;
  border-radius: 999px;
  background-color: #E2E8F0;
  overflow: hidden;
}

.rank-score-bar-fill {
  height: 100%;
  border-radius: 999px;
  background-color: var(--brand-interactive);
}

.rank-score-bar-fill--mid {
  background-color: var(--amber-highlight);
}

.rank-score-bar-fill--high {
  background-color: var(--crimson-anomaly);
}

.rank-score-num {
  font-size: 12.5px;
  color: var(--text-primary);
  min-width: 46px;
  text-align: right;
}

.sub-scores-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.sub-score-chip {
  padding: 1px 6px;
  border-radius: 4px;
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  font-size: 11px;
  color: var(--text-secondary);
}

.topo-mini-metrics {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: var(--text-secondary);
}

.jump-highlight-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 28px;
  padding: 0 10px;
  border-radius: 6px;
  border: 1px solid var(--crimson-border);
  background-color: var(--crimson-soft);
  color: var(--crimson-anomaly);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, border-color var(--duration-fast) ease;
}

.jump-highlight-btn:hover {
  background-color: #FEE2E2;
  border-color: #F87171;
}
</style>
