<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ChevronDown, CircleAlert, Database, Download, RefreshCw, ServerOff } from 'lucide-vue-next'
import { anomalyApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import {
  exportAnomalyRankingsCsv,
  exportAnomalyReportMarkdown,
  exportAnomalyReportPdf,
} from '@/utils/exporters'
import EmptyState from '@/components/ui/EmptyState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import ControlTile from '@/components/anomaly/ControlTile.vue'
import MethodScoreboard from '@/components/anomaly/MethodScoreboard.vue'
import MetricBarsChart from '@/components/anomaly/MetricBarsChart.vue'
import TypeRecallGrid from '@/components/anomaly/TypeRecallGrid.vue'
import FeatureRadarChart from '@/components/anomaly/FeatureRadarChart.vue'
import ScoreDistributionChart from '@/components/anomaly/ScoreDistributionChart.vue'
import ConsensusHeatmapChart from '@/components/anomaly/ConsensusHeatmapChart.vue'
import TradeoffChart from '@/components/anomaly/TradeoffChart.vue'
import FeatureCompareChart from '@/components/anomaly/FeatureCompareChart.vue'
import RankingList from '@/components/anomaly/RankingList.vue'
import ResultsSkeleton from '@/components/anomaly/ResultsSkeleton.vue'
import { ALL_METHOD_IDS, METHOD_BY_ID, anomalySession, pct } from '@/components/anomaly/anomalyMeta'
import type { InjectAnomalyResponse } from '@/types/api'

const router = useRouter()
const store = useWorkbenchStore()
const { stats, presets, activePresetId, lastDetectResult, graphVersion, isLoadingPreset } = store
const { contamination, contaminationTouched, primaryMethod, resultVersion } = anomalySession

const running = ref(false)
const exporting = ref(false)
const bootTimedOut = ref(false)
let autoRunConsumed = false
let bootTimer: ReturnType<typeof setTimeout> | null = null

const result = computed(() => lastDetectResult.value)
const isEmpty = computed(() => stats.value !== null && stats.value.node_count === 0)

const defaultContamination = computed(() => {
  const s = stats.value
  if (s && s.node_count > 0 && s.anomaly_count > 0) {
    return Math.min(0.2, Math.max(0.01, s.anomaly_count / s.node_count))
  }
  return 0.06
})
watch(
  defaultContamination,
  (v) => {
    if (!contaminationTouched.value) contamination.value = v
  },
  { immediate: true },
)

const datasetName = computed(
  () => presets.value.find((p) => p.id === activePresetId.value)?.name ?? '当前数据集',
)

const stale = computed(
  () => Boolean(result.value) && resultVersion.value !== null && resultVersion.value !== graphVersion.value,
)

const metaLine = computed(() => {
  const r = result.value
  if (!r) return ''
  const parts = [
    `${r.total_nodes} 个账号`,
    `预计异常占比 ${pct(r.contamination, 1)}`,
    r.has_ground_truth ? `真实异常 ${r.ground_truth_anomalies} 个` : '没有真实标注',
    `排行依据 ${METHOD_BY_ID[r.primary_method]?.name ?? r.primary_method}`,
  ]
  return parts.join(' · ')
})

async function runDetection() {
  if (running.value) return
  running.value = true
  try {
    const res = await anomalyApi.detect({
      methods: ALL_METHOD_IDS,
      contamination: Number(contamination.value.toFixed(4)),
      primary_method: primaryMethod.value,
      top_k: 50,
      write_back: true,
    })
    store.setLastDetectResult(res)
    // Predicted flags were written back to the graph: let other pages refresh,
    // and record that this result matches the new graph version.
    store.notifyGraphMutated()
    resultVersion.value = graphVersion.value
    void store.refreshSystemOverview(true)
  } catch {
    /* toast handled by the axios interceptor; keep the page usable */
  } finally {
    running.value = false
  }
}

async function onInjected(_res: InjectAnomalyResponse) {
  store.notifyGraphMutated()
  // New anomalies change the known ratio: let the default contamination follow it again.
  contaminationTouched.value = false
  await Promise.all([store.refreshSystemOverview(true), store.refreshUserOptions()])
}

async function loadSample() {
  try {
    await store.loadPresetById(activePresetId.value || 'campus_social', true)
  } catch {
    /* handled by interceptor */
  }
}

function retryBoot() {
  bootTimedOut.value = false
  void store.refreshSystemOverview(false)
  if (bootTimer) clearTimeout(bootTimer)
  bootTimer = setTimeout(() => (bootTimedOut.value = true), 6000)
}

async function handleExport(cmd: 'pdf' | 'csv' | 'md') {
  const r = result.value
  if (!r || exporting.value) return
  if (cmd === 'csv') {
    exportAnomalyRankingsCsv(r)
    return
  }
  if (cmd === 'md') {
    exportAnomalyReportMarkdown(r, datasetName.value)
    return
  }
  exporting.value = true
  try {
    await exportAnomalyReportPdf(r, datasetName.value)
  } catch {
    /* toast handled by axios interceptor */
  } finally {
    exporting.value = false
  }
}

// Demo-friendly: if nothing has been detected yet and the graph has data, run once.
watch(
  stats,
  (s) => {
    if (autoRunConsumed || result.value || running.value) return
    if (s && s.node_count > 0) {
      autoRunConsumed = true
      void runDetection()
    }
  },
  { immediate: true },
)

onMounted(() => {
  if (result.value) {
    if (resultVersion.value === null) resultVersion.value = graphVersion.value
    primaryMethod.value = result.value.primary_method
  }
  bootTimer = setTimeout(() => (bootTimedOut.value = true), 6000)
})
onBeforeUnmount(() => {
  if (bootTimer) clearTimeout(bootTimer)
})
</script>

<template>
  <main class="page anomaly">
    <header class="anomaly__header">
      <h1 class="page-title">异常检测</h1>
      <p class="page-lede">提取 6 维结构特征，用四种算法找出不是真人的账号，再和真实标注对比打分。</p>
    </header>

    <ControlTile
      v-model:contamination="contamination"
      v-model:primary-method="primaryMethod"
      class="anomaly__control"
      data-tour="anomaly-control"
      :stats="stats"
      :dataset-name="datasetName"
      :running="running"
      :default-contamination="defaultContamination"
      @run="runDetection"
      @injected="onInjected"
      @touch-contamination="contaminationTouched = true"
    />

    <section class="anomaly__results" aria-live="polite" :aria-busy="running">
      <template v-if="running">
        <div class="anomaly__results-head">
          <div>
            <h2 class="anomaly__h2">正在检测</h2>
            <p class="anomaly__meta">正在提取特征并依次运行四种算法，通常需要几秒钟。</p>
          </div>
        </div>
        <ResultsSkeleton />
      </template>

      <template v-else-if="result">
        <div class="anomaly__results-head">
          <div>
            <h2 class="anomaly__h2">检测结果</h2>
            <p class="anomaly__meta num">{{ metaLine }}</p>
          </div>
          <div class="anomaly__head-tools">
            <div v-if="stale" class="anomaly__stale" role="status">
              <CircleAlert :size="18" :stroke-width="2" />
              <span>数据已变化，重新运行检测以更新结果</span>
              <UiButton variant="secondary" size="sm" @click="runDetection">
                <RefreshCw :size="14" :stroke-width="2" />
                重新运行检测
              </UiButton>
            </div>
            <el-dropdown trigger="click" @command="handleExport">
              <UiButton variant="secondary" size="md" :loading="exporting">
                <Download v-if="!exporting" :size="15" :stroke-width="2" />
                <span>导出检测报告</span>
                <ChevronDown :size="14" :stroke-width="2" />
              </UiButton>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="pdf">导出完整分析报告（PDF）</el-dropdown-item>
                  <el-dropdown-item command="csv">导出异常得分排行（CSV / Excel）</el-dropdown-item>
                  <el-dropdown-item command="md">导出论文实验摘要（Markdown）</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>

        <MethodScoreboard :result="result" />

        <div v-if="result.has_ground_truth" class="anomaly__pair">
          <section class="tile anomaly__chart-tile">
            <h3 class="tile-title">四项指标对比</h3>
            <p class="tile-sub">每组柱子依次是四种算法，越高越好。</p>
            <MetricBarsChart class="anomaly__chart" :result="result" />
          </section>
          <section class="tile anomaly__chart-tile">
            <h3 class="tile-title">三类异常各被找出了多少</h3>
            <p class="tile-sub">每类异常账号里，各算法找出了几成。</p>
            <TypeRecallGrid class="anomaly__chart" :result="result" :stats="stats" />
          </section>
        </div>

        <div class="anomaly__pair" data-tour="anomaly-charts">
          <section v-if="result.feature_averages" class="tile anomaly__chart-tile">
            <h3 class="tile-title">6 维结构特征画像雷达图</h3>
            <p class="tile-sub">各维度归一化后叠加对比，直观看出三类异常如何偏离正常人轮廓。</p>
            <FeatureRadarChart class="anomaly__chart" :result="result" />
          </section>
          <section class="tile anomaly__chart-tile">
            <h3 class="tile-title">异常得分排序与阈值分离曲线</h3>
            <p class="tile-sub">按主算法得分从高到低排列，红色圆点为真实异常，虚线为模型判定阈值。</p>
            <ScoreDistributionChart class="anomaly__chart" :result="result" />
          </section>
        </div>

        <div class="anomaly__pair">
          <section class="tile anomaly__chart-tile">
            <h3 class="tile-title">四算法预测一致性热力图</h3>
            <p class="tile-sub">格内数字为两种算法检出集合的 Jaccard 相似度，越接近 1 越一致。</p>
            <ConsensusHeatmapChart class="anomaly__chart" :result="result" />
          </section>
          <section class="tile anomaly__chart-tile">
            <h3 class="tile-title">算法精度与运行耗时权衡</h3>
            <p class="tile-sub">横轴为运行耗时（对数刻度），纵轴为 F1 得分，气泡大小代表 ROC-AUC。</p>
            <TradeoffChart class="anomaly__chart" :result="result" />
          </section>
        </div>

        <section v-if="result.feature_averages" class="tile anomaly__chart-tile">
          <h3 class="tile-title">异常账号和正常人差在哪</h3>
          <p class="tile-sub">六项结构特征的平均值对比，红色是异常账号。</p>
          <FeatureCompareChart
            class="anomaly__chart"
            :averages="result.feature_averages"
            :feature-names="result.feature_names"
          />
        </section>

        <RankingList :result="result" data-tour="anomaly-ranking" />
      </template>

      <section v-else-if="isEmpty" class="tile anomaly__empty">
        <EmptyState
          title="数据库里还没有账号"
          text="先加载校园示例数据，或者到数据管理页导入自己的 CSV，然后就能运行检测。"
        >
          <template #icon><Database :size="36" :stroke-width="1.8" /></template>
          <UiButton variant="primary" :loading="isLoadingPreset" @click="loadSample">加载校园示例数据</UiButton>
          <UiButton variant="secondary" @click="router.push('/data')">去数据管理</UiButton>
        </EmptyState>
      </section>

      <section v-else-if="stats" class="tile anomaly__empty">
        <EmptyState title="还没有检测结果" text="点“运行检测”，四种算法会同时跑一遍并和真实标注对比。">
          <template #icon><CircleAlert :size="36" :stroke-width="1.8" /></template>
          <UiButton variant="primary" @click="runDetection">运行检测</UiButton>
        </EmptyState>
      </section>

      <section v-else-if="bootTimedOut" class="tile anomaly__empty">
        <EmptyState title="暂时连不上后端服务" text="请确认 FastAPI 服务（127.0.0.1:8000）已经启动，然后重试。">
          <template #icon><ServerOff :size="36" :stroke-width="1.8" /></template>
          <UiButton variant="secondary" @click="retryBoot">重新连接</UiButton>
        </EmptyState>
      </section>

      <ResultsSkeleton v-else />
    </section>
  </main>
</template>

<style scoped>
.anomaly__control {
  margin-top: var(--s-7);
}
.anomaly__results {
  margin-top: var(--s-8);
  display: grid;
  gap: var(--s-4);
}
.anomaly__results-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--s-4);
  flex-wrap: wrap;
  margin-bottom: var(--s-3);
}
.anomaly__h2 {
  font-size: var(--fs-h2);
  font-weight: 700;
  line-height: 1.15;
}
.anomaly__meta {
  margin-top: var(--s-2);
  font-size: var(--fs-small);
  color: var(--text-2);
}
.anomaly__head-tools {
  display: flex;
  align-items: center;
  gap: var(--s-3);
  flex-wrap: wrap;
}
.anomaly__stale {
  display: inline-flex;
  align-items: center;
  gap: var(--s-3);
  padding: 6px 6px 6px 16px;
  border-radius: var(--r-pill);
  background: var(--warning-soft);
  color: var(--warning);
  font-size: var(--fs-small);
  font-weight: 500;
}
.anomaly__pair {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--s-4);
}
.anomaly__chart-tile {
  padding: var(--s-6);
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.anomaly__chart {
  margin-top: var(--s-5);
  flex: 1 0 auto;
}
.anomaly__empty {
  padding: var(--s-5);
}
@media (max-width: 1000px) {
  .anomaly__pair {
    grid-template-columns: 1fr;
  }
}
</style>
