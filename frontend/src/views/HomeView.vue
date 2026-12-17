<script setup lang="ts">
/**
 * 总览 — a scroll story in five beats:
 * hero 3D constellation → anomaly fingerprints → department chord → degree scatter → algorithm results.
 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, ChevronDown, Database } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import NetworkConstellation from '@/components/home/NetworkConstellation.vue'
import FingerprintTiles from '@/components/home/FingerprintTiles.vue'
import DepartmentChord from '@/components/home/DepartmentChord.vue'
import DegreeScatter from '@/components/home/DegreeScatter.vue'
import AlgorithmResult from '@/components/home/AlgorithmResult.vue'
import { prefersReducedMotion, useInView } from '@/components/home/useInView'
import { graphApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { isAnomalyGroup } from '@/utils/palette'
import type { GraphData } from '@/types/api'

const router = useRouter()
const store = useWorkbenchStore()
const { stats, isLoadingPreset, lastDetectResult } = store

const graph = shallowRef<GraphData | null>(null)
const loading = ref(true)
const loadFailed = ref(false)
const ready = ref(false)
let ticket = 0

async function load() {
  const my = ++ticket
  loading.value = true
  loadFailed.value = false
  try {
    const res = await graphApi.getSubgraph({ limit: 2000, prioritize_anomalies: true })
    if (my !== ticket) return
    graph.value = res
  } catch {
    if (my !== ticket) return
    loadFailed.value = true
  } finally {
    if (my === ticket) loading.value = false
  }
}

onMounted(load)
watch([store.graphVersion, store.activePresetId], () => {
  ready.value = false
  load()
})

const nodes = computed(() => graph.value?.nodes ?? [])
const edges = computed(() => graph.value?.edges ?? [])
const hasData = computed(() => nodes.value.length > 0)

const isEmpty = computed(() => {
  if (loading.value) return false
  if (store.isEmptyDatabase.value) return true
  return !loadFailed.value && graph.value != null && nodes.value.length === 0
})

const deptCount = computed(() => {
  const fromStats = stats.value?.departments?.filter((d) => !isAnomalyGroup(d.name) && d.count > 0).length
  if (fromStats) return fromStats
  return new Set(nodes.value.filter((n) => n.is_anomaly !== 1).map((n) => n.department)).size
})
const nodeCount = computed(() => stats.value?.node_count ?? graph.value?.meta.total_nodes_in_db ?? nodes.value.length)
const edgeCount = computed(() => stats.value?.edge_count ?? graph.value?.meta.total_edges_in_db ?? edges.value.length)
const anomalyCount = computed(
  () => stats.value?.anomaly_count ?? nodes.value.filter((n) => n.is_anomaly === 1).length,
)
const fmtInt = (v: number) => Math.round(v).toLocaleString('zh-CN')

/* Smooth rolling count-up telemetry on load and dataset switches */
const animNodes = ref(0)
const animEdges = ref(0)
const animAnomalies = ref(0)
let countRaf = 0

function animateTelemetry() {
  cancelAnimationFrame(countRaf)
  const targetN = nodeCount.value
  const targetE = edgeCount.value
  const targetA = anomalyCount.value
  if (!targetN || prefersReducedMotion()) {
    animNodes.value = targetN
    animEdges.value = targetE
    animAnomalies.value = targetA
    return
  }
  const fromN = animNodes.value
  const fromE = animEdges.value
  const fromA = animAnomalies.value
  const start = performance.now()
  const dur = 920
  const step = (now: number) => {
    const t = Math.min(1, (now - start) / dur)
    const e = t === 1 ? 1 : 1 - Math.pow(2, -10 * t)
    animNodes.value = fromN + (targetN - fromN) * e
    animEdges.value = fromE + (targetE - fromE) * e
    animAnomalies.value = fromA + (targetA - fromA) * e
    if (t < 1) countRaf = requestAnimationFrame(step)
  }
  countRaf = requestAnimationFrame(step)
}

watch([nodeCount, edgeCount, anomalyCount], animateTelemetry, { immediate: true })
onBeforeUnmount(() => cancelAnimationFrame(countRaf))

const scores = computed(() => {
  const m = new Map<string, number>()
  lastDetectResult.value?.rankings?.forEach((r) => m.set(r.id, r.anomaly_score))
  return m
})

/* Scroll-triggered reveal observers for the 4 narrative beats below the fold */
const beat1 = ref<HTMLElement | null>(null)
const beat2 = ref<HTMLElement | null>(null)
const beat3 = ref<HTMLElement | null>(null)
const beat4 = ref<HTMLElement | null>(null)
const inBeat1 = useInView(beat1, { threshold: 0.14 })
const inBeat2 = useInView(beat2, { threshold: 0.14 })
const inBeat3 = useInView(beat3, { threshold: 0.14 })
const inBeat4 = useInView(beat4, { threshold: 0.14 })

function scrollToStory() {
  beat1.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

async function loadSample() {
  try {
    await store.loadPresetById('campus_social', true)
  } catch {
    /* toast handled by interceptor */
  }
}
</script>

<template>
  <div class="home">
    <section class="hero" aria-label="社交网络全景">
      <NetworkConstellation
        v-if="hasData"
        class="hero__graph"
        :class="{ 'is-ready': ready }"
        :nodes="nodes"
        :edges="edges"
        @ready="ready = true"
      />

      <div v-if="isEmpty" class="hero__empty">
        <EmptyState
          title="数据库还是空的"
          text="先载入示例数据：一所大学几个院系的同学和他们之间的关注关系，其中混入了少量异常账号。"
        >
          <template #icon><Database :size="36" :stroke-width="1.6" /></template>
          <UiButton variant="primary" size="lg" :loading="isLoadingPreset" @click="loadSample">载入示例数据</UiButton>
        </EmptyState>
      </div>

      <div v-else class="hero__copy">
        <h1 class="hero__title">
          真实的人际脉络，<br />
          <span class="hero__title-tone">藏不住伪装的<span class="hero__title-mark">异类</span>。</span>
        </h1>

        <p class="hero__lede">
          将整张社交关系网实时展开为三维星座图谱——同窗社群自然凝聚，潜伏其间的刷粉营销、抱团水军与机器账号便在拓扑结构下无处隐身。
        </p>

        <dl v-if="nodeCount" class="hero__telemetry">
          <div class="telemetry__cell">
            <dd class="telemetry__val num">{{ fmtInt(animNodes) }}</dd>
            <dt class="telemetry__key">社交账号 · {{ deptCount }} 个社群</dt>
          </div>
          <div class="telemetry__cell">
            <dd class="telemetry__val num">{{ fmtInt(animEdges) }}</dd>
            <dt class="telemetry__key">关注连接脉络</dt>
          </div>
          <div class="telemetry__cell">
            <dd class="telemetry__val num" :class="{ 'is-danger': anomalyCount > 0 }">
              <span v-if="anomalyCount > 0" class="telemetry__pulse" aria-hidden="true" />
              {{ fmtInt(animAnomalies) }}
            </dd>
            <dt class="telemetry__key">{{ anomalyCount > 0 ? '潜伏异常节点' : '当前无标注异常' }}</dt>
          </div>
        </dl>
        <p v-else-if="loadFailed" class="hero__error">没能读到图数据，请确认后端服务已启动。</p>
        <div v-else class="hero__telemetry hero__telemetry--skel" aria-hidden="true" />

        <div class="hero__actions">
          <UiButton variant="primary" size="lg" class="hero__cta" @click="router.push('/anomaly')">
            <span>开始异常检测</span>
            <ArrowRight :size="18" :stroke-width="2.1" class="hero__cta-arrow" />
          </UiButton>
          <UiButton variant="secondary" size="lg" @click="router.push('/circle')">探索个人社交圈</UiButton>
          <UiButton v-if="loadFailed" variant="secondary" size="lg" @click="load">重新读取</UiButton>
        </div>
      </div>

      <button v-if="hasData" type="button" class="hero__hint" aria-label="向下滚动查看结构指纹" @click="scrollToStory">
        <ChevronDown :size="22" :stroke-width="1.9" />
      </button>
    </section>

    <template v-if="hasData">
      <section ref="beat1" class="beat" :class="{ 'is-inview': inBeat1 }">
        <div class="beat__inner">
          <header class="beat__head">
            <h2 class="beat__title">三种不是真人的账号，留下了三种形状。</h2>
            <p class="beat__lede">它们的行为藏不住：无需查看发言内容，仅凭连接拓扑就能把它们暴露出来。</p>
          </header>
          <div class="beat__body">
            <FingerprintTiles :nodes="nodes" :edges="edges" :scores="scores" />
          </div>
        </div>
      </section>

      <section ref="beat2" class="beat" :class="{ 'is-inview': inBeat2 }">
        <div class="beat__inner">
          <header class="beat__head">
            <h2 class="beat__title">{{ deptCount }} 个社群之间，谁和谁走得最近。</h2>
            <p class="beat__lede">每条色带代表两个社群之间的跨圈关注往来，越宽则联系越紧密。移入任意弧段即可追踪流向。</p>
          </header>
          <div class="beat__body">
            <DepartmentChord :nodes="nodes" :edges="edges" />
          </div>
        </div>
      </section>

      <section ref="beat3" class="beat" :class="{ 'is-inview': inBeat3 }">
        <div class="beat__inner">
          <header class="beat__head">
            <h2 class="beat__title">把每个人投射到二维坐标，异类自己跑到了角落。</h2>
            <p class="beat__lede">横轴是连接数，纵轴是聚类系数——即一个人的朋友之间彼此也互相认识的紧密程度。</p>
          </header>
          <div class="beat__body">
            <DegreeScatter :nodes="nodes" />
          </div>
        </div>
      </section>

      <section ref="beat4" class="beat beat--last" :class="{ 'is-inview': inBeat4 }">
        <div class="beat__inner">
          <header class="beat__head">
            <h2 class="beat__title">四种算法，同一份答卷。</h2>
            <p class="beat__lede">提取完全相同的六维结构特征，交给统计基线与谱图嵌入模型同场竞技。</p>
          </header>
          <div class="beat__body">
            <AlgorithmResult />
          </div>
        </div>
      </section>
    </template>

    <footer class="home__footer">面向社交网络的图数据管理与分析系统 · Neo4j + FastAPI + Vue 3</footer>
  </div>
</template>

<style scoped>
.home {
  position: relative;
  z-index: 1;
  min-height: 100vh;
}

/* ---------- Hero ---------- */
.hero {
  position: relative;
  height: 100vh;
  min-height: 700px;
  overflow: hidden;
  background: var(--hero-bg);
}
.hero__graph {
  opacity: 0;
  transition: opacity 720ms var(--ease);
}
.hero__graph.is-ready {
  opacity: 1;
}

/* Vertically centered optical lockup on the left ~35% column */
.hero__copy {
  position: absolute;
  left: clamp(44px, 5.4vw, 104px);
  top: 50%;
  transform: translateY(-44%);
  z-index: 2;
  width: min(512px, 34.5vw);
  pointer-events: none;
}
.hero__copy > * {
  pointer-events: auto;
  animation: hero-rise 680ms var(--ease) both;
}
.hero__copy > *:nth-child(1) {
  animation-delay: 40ms;
}
.hero__copy > *:nth-child(2) {
  animation-delay: 120ms;
}
.hero__copy > *:nth-child(3) {
  animation-delay: 200ms;
}
.hero__copy > *:nth-child(4) {
  animation-delay: 280ms;
}

@keyframes hero-rise {
  from {
    opacity: 0;
    transform: translateY(18px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.hero__title {
  font-size: clamp(38px, 3.05vw, 52px);
  font-weight: 700;
  line-height: 1.18;
  letter-spacing: -0.03em;
  color: var(--text);
  text-wrap: nowrap;
}
.hero__title-tone {
  color: color-mix(in srgb, var(--text) 82%, var(--text-2));
}
.hero__title-mark {
  position: relative;
  display: inline-block;
  color: var(--danger);
}
.hero__title-mark::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 1px;
  height: 3px;
  border-radius: 999px;
  background: var(--danger);
  opacity: 0.42;
  transform-origin: left center;
  animation: mark-sweep 840ms 380ms var(--ease) both;
}
@keyframes mark-sweep {
  from {
    transform: scaleX(0);
  }
  to {
    transform: scaleX(1);
  }
}

.hero__lede {
  margin-top: 20px;
  max-width: 34ch;
  font-size: 16.5px;
  line-height: 1.72;
  color: var(--text-2);
  text-wrap: pretty;
}

/* 3-Column Architectural Telemetry Strip */
.hero__telemetry {
  margin: 28px 0 0;
  padding: 18px 0;
  border-top: 1px solid var(--hairline-strong);
  border-bottom: 1px solid var(--hairline-strong);
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}
.hero__telemetry--skel {
  height: 78px;
}
.telemetry__cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.telemetry__cell + .telemetry__cell {
  padding-left: 16px;
  border-left: 1px solid var(--hairline);
}
.telemetry__val {
  margin: 0;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: clamp(24px, 1.9vw, 31px);
  font-weight: 700;
  line-height: 1.08;
  letter-spacing: -0.025em;
  color: var(--text);
}
.telemetry__val.is-danger {
  color: var(--danger);
}
.telemetry__pulse {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--danger);
  flex-shrink: 0;
  box-shadow: 0 0 0 0 var(--danger-soft);
  animation: danger-beacon 2.2s ease-out infinite;
}
@keyframes danger-beacon {
  0% {
    box-shadow: 0 0 0 0 var(--danger-soft);
  }
  70% {
    box-shadow: 0 0 0 8px transparent;
  }
  100% {
    box-shadow: 0 0 0 0 transparent;
  }
}
.telemetry__key {
  font-size: 13px;
  color: var(--text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.hero__error {
  margin-top: 22px;
  font-size: 15.5px;
  color: var(--danger);
}

.hero__actions {
  margin-top: 28px;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}
.hero__cta {
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.22);
}
.hero__cta-arrow {
  transition: transform var(--dur-1) var(--ease);
}
.hero__cta:hover .hero__cta-arrow {
  transform: translateX(4px);
}
.hero__empty {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  padding-top: var(--nav-h);
}
.hero__hint {
  position: absolute;
  left: 50%;
  bottom: 20px;
  transform: translateX(-50%);
  z-index: 2;
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border: 1px solid var(--hairline);
  border-radius: 50%;
  background: var(--nav-bg);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  color: var(--text-2);
  cursor: pointer;
  animation: hint-float 2.8s ease-in-out infinite;
  transition:
    color var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease),
    background-color var(--dur-1) var(--ease);
}
.hero__hint:hover {
  color: var(--text);
  border-color: var(--hairline-strong);
  background: var(--bg-raised-2);
}
@keyframes hint-float {
  0%,
  100% {
    transform: translateX(-50%) translateY(0);
  }
  50% {
    transform: translateX(-50%) translateY(5px);
  }
}

/* ---------- Story beats ---------- */
.beat {
  position: relative;
  padding: 104px 0;
  border-top: 1px solid var(--hairline);
}
.beat__inner {
  width: 100%;
  max-width: var(--content-max);
  margin: 0 auto;
  padding: 0 var(--page-pad);
}
.beat__head {
  text-align: center;
  margin-bottom: 54px;
  opacity: 0;
  transform: translateY(24px);
  transition:
    opacity 680ms var(--ease),
    transform 680ms var(--ease);
}
.beat__body {
  opacity: 0;
  transform: translateY(28px);
  transition:
    opacity 760ms 110ms var(--ease),
    transform 760ms 110ms var(--ease);
}
.beat.is-inview .beat__head,
.beat.is-inview .beat__body {
  opacity: 1;
  transform: translateY(0);
}
.beat__title {
  font-size: var(--fs-h1);
  font-weight: 700;
  line-height: 1.16;
  letter-spacing: var(--track-tight);
}
.beat__lede {
  margin: 14px auto 0;
  max-width: 50ch;
  font-size: 18px;
  color: var(--text-2);
}
.beat--last {
  padding-bottom: 92px;
}

.home__footer {
  max-width: var(--content-max);
  margin: 0 auto;
  padding: var(--s-6) var(--page-pad) var(--s-7);
  border-top: 1px solid var(--hairline);
  text-align: center;
  font-size: var(--fs-caption);
  color: var(--text-3);
}

@media (max-width: 1280px) {
  .hero__title {
    font-size: clamp(34px, 3vw, 44px);
    text-wrap: balance;
  }
  .hero__copy {
    width: min(440px, 36vw);
  }
}
@media (max-width: 880px) {
  .hero__copy {
    left: 24px;
    right: 24px;
    top: auto;
    bottom: 64px;
    transform: none;
    width: auto;
  }
  .hero__title {
    font-size: 36px;
    text-wrap: balance;
  }
  .beat {
    padding: 68px 0;
  }
  .beat__title {
    font-size: 32px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .hero__graph,
  .beat__head,
  .beat__body {
    transition: none;
    opacity: 1;
    transform: none;
  }
  .hero__hint,
  .telemetry__pulse {
    animation: none;
  }
}
</style>
