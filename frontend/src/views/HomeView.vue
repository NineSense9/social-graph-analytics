<script setup lang="ts">
/**
 * 总览 — a scroll story in five beats:
 * hero constellation → anomaly fingerprints → department chord → degree scatter → algorithm results.
 */
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, ChevronDown, Database } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import NetworkConstellation from '@/components/home/NetworkConstellation.vue'
import FingerprintTiles from '@/components/home/FingerprintTiles.vue'
import DepartmentChord from '@/components/home/DepartmentChord.vue'
import DegreeScatter from '@/components/home/DegreeScatter.vue'
import AlgorithmResult from '@/components/home/AlgorithmResult.vue'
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
const fmtInt = (v: number) => v.toLocaleString('zh-CN')

const scores = computed(() => {
  const m = new Map<string, number>()
  lastDetectResult.value?.rankings?.forEach((r) => m.set(r.id, r.anomaly_score))
  return m
})

const storySection = ref<HTMLElement | null>(null)
function scrollToStory() {
  storySection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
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
        <h1 class="hero__title">这是一所大学的<br />社交网络。</h1>
        <p class="hero__stats num">
          <template v-if="nodeCount">
            {{ fmtInt(nodeCount) }} 位同学 · {{ fmtInt(edgeCount) }} 段关注关系 · {{ deptCount }} 个院系
          </template>
          <template v-else-if="loadFailed">没能读到图数据，请确认后端服务已启动。</template>
          <template v-else>&nbsp;</template>
        </p>
        <p v-if="nodeCount" class="hero__alert">
          <template v-if="anomalyCount > 0">其中 <span class="num">{{ anomalyCount }}</span> 个账号，不是真人。</template>
          <template v-else>目前没有标注的异常账号。</template>
        </p>
        <div class="hero__actions">
          <UiButton variant="primary" size="lg" class="hero__cta" @click="router.push('/anomaly')">
            <span>开始检测</span>
            <ArrowRight :size="18" :stroke-width="2.1" class="hero__cta-arrow" />
          </UiButton>
          <UiButton variant="secondary" size="lg" @click="router.push('/circle')">看看某个人的社交圈</UiButton>
          <UiButton v-if="loadFailed" variant="secondary" size="lg" @click="load">重新读取</UiButton>
        </div>
      </div>

      <button v-if="hasData" type="button" class="hero__hint" aria-label="向下滚动查看结构指纹" @click="scrollToStory">
        <ChevronDown :size="24" :stroke-width="1.9" />
      </button>
    </section>

    <template v-if="hasData">
      <section ref="storySection" class="beat">
        <div class="beat__inner">
          <header class="beat__head">
            <h2 class="beat__title">三种不是真人的账号，留下了三种形状。</h2>
            <p class="beat__lede">它们的行为藏不住：图结构会把它们暴露出来。</p>
          </header>
          <FingerprintTiles :nodes="nodes" :edges="edges" :scores="scores" />
        </div>
      </section>

      <section class="beat">
        <div class="beat__inner">
          <header class="beat__head">
            <h2 class="beat__title">{{ deptCount }} 个院系之间，谁和谁走得最近。</h2>
            <p class="beat__lede">每条色带是两个院系之间的关注往来，越粗关系越多。把鼠标移到院系上，看它和谁相连。</p>
          </header>
          <DepartmentChord :nodes="nodes" :edges="edges" />
        </div>
      </section>

      <section class="beat">
        <div class="beat__inner">
          <header class="beat__head">
            <h2 class="beat__title">把每个人放到两个数字上，异常账号自己跑到了角落。</h2>
            <p class="beat__lede">横轴是连接数，纵轴是聚类系数，也就是一个人的朋友之间彼此认识的程度。</p>
          </header>
          <DegreeScatter :nodes="nodes" />
        </div>
      </section>

      <section class="beat beat--last">
        <div class="beat__inner">
          <header class="beat__head">
            <h2 class="beat__title">四种算法，同一份答卷。</h2>
            <p class="beat__lede">同样的六个图特征，交给四种算法各自判断哪些账号不是真人。</p>
          </header>
          <AlgorithmResult />
        </div>
      </section>
    </template>

    <footer class="home__footer">面向社交网络的图数据管理与分析系统 · Neo4j + FastAPI + Vue 3</footer>
  </div>
</template>

<style scoped>
.home {
  min-height: 100vh;
}

/* ---------- Hero ---------- */
.hero {
  position: relative;
  height: 100vh;
  min-height: 680px;
  overflow: hidden;
  background: var(--hero-bg);
}
.hero__graph {
  opacity: 0;
  transition: opacity var(--dur-3) var(--ease);
}
.hero__graph.is-ready {
  opacity: 1;
}
.hero__copy {
  position: absolute;
  left: clamp(40px, 5vw, 96px);
  bottom: clamp(64px, 9.5vh, 112px);
  z-index: 2;
  max-width: min(460px, 32vw);
  pointer-events: none;
}
.hero__copy > * {
  pointer-events: auto;
}
.hero__title {
  font-size: var(--fs-display);
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: var(--track-tight);
  color: var(--text);
}
.hero__stats {
  margin-top: var(--s-5);
  font-size: 19px;
  color: var(--text-2);
  min-height: 1.5em;
}
.hero__alert {
  margin-top: 6px;
  font-size: 19px;
  font-weight: 600;
  color: var(--danger);
}
.hero__actions {
  margin-top: var(--s-6);
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}
.hero__cta-arrow {
  transition: transform var(--dur-1) var(--ease);
}
.hero__cta:hover .hero__cta-arrow {
  transform: translateX(3px);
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
  bottom: 18px;
  transform: translateX(-50%);
  z-index: 2;
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--text-3);
  cursor: pointer;
  transition:
    color var(--dur-1) var(--ease),
    background-color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.hero__hint:hover {
  color: var(--text);
  background: var(--bg-hover);
  transform: translateX(-50%) translateY(2px);
}

/* ---------- Story beats ---------- */
.beat {
  padding: 96px 0;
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
  margin-bottom: 52px;
}
.beat__title {
  font-size: var(--fs-h1);
  font-weight: 700;
  line-height: 1.16;
  letter-spacing: var(--track-tight);
}
.beat__lede {
  margin: 14px auto 0;
  max-width: 48ch;
  font-size: 18px;
  color: var(--text-2);
}
.beat--last {
  padding-bottom: 88px;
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

@media (max-width: 1200px) {
  .hero__title {
    font-size: 52px;
  }
  .hero__copy {
    max-width: min(420px, 36vw);
  }
}
@media (max-width: 880px) {
  .hero__copy {
    left: 24px;
    right: 24px;
    bottom: 56px;
    max-width: none;
  }
  .hero__title {
    font-size: 42px;
  }
  .beat {
    padding: 64px 0;
  }
  .beat__title {
    font-size: 32px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .hero__graph {
    transition: none;
  }
}
</style>
