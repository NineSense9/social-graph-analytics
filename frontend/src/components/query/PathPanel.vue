<script setup lang="ts">
/** 最短路径 panel: A ⇄ B, direction flag, shortestPath result as a person chain. */
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { ArrowLeftRight, Route } from 'lucide-vue-next'
import { queryApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { exportQueryReportPdf } from '@/utils/exporters'
import Segmented from '@/components/ui/Segmented.vue'
import UserPicker from '@/components/ui/UserPicker.vue'
import UiButton from '@/components/ui/UiButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ResultHeader from './ResultHeader.vue'
import ResultSkeleton from './ResultSkeleton.vue'
import PathChain from './PathChain.vue'
import {
  MAX_PATH_HOPS,
  cypherShortestPath,
  displayName,
  pickDefaultPair,
  type QueryParams,
  type QueryPreset,
} from './queryShared'
import type { GraphNode, ShortestPathQueryResponse } from '@/types/api'

const props = defineProps<{ preset: QueryPreset }>()
const emit = defineEmits<{ sync: [params: QueryParams] }>()

const store = useWorkbenchStore()

type DirMode = 'any' | 'follow'
const DIR_OPTIONS: Array<{ label: string; value: DirMode }> = [
  { label: '不看方向', value: 'any' },
  { label: '按关注方向', value: 'follow' },
]

const userA = ref('')
const userB = ref('')
const dirMode = ref<DirMode>('any')
const loading = ref(false)
const exporting = ref(false)
const failed = ref(false)
const swapTurns = ref(0)

interface PathResult {
  res: ShortestPathQueryResponse
  a: string
  b: string
  directed: boolean
  seq: number
}
const result = shallowRef<PathResult | null>(null)
let seq = 0

const sameUser = computed(() => !!userA.value && userA.value === userB.value)
const canRun = computed(() => !!userA.value && !!userB.value && !sameUser.value)

const pathNodes = computed<GraphNode[]>(() => {
  const r = result.value?.res
  if (!r || !r.reachable) return []
  const byId = new Map(r.graph.nodes.map((n) => [n.id, n]))
  const order = r.graph.meta.path_node_ids?.length ? r.graph.meta.path_node_ids : r.path_nodes.map((p) => p.id)
  return order.map((id) => byId.get(id)).filter((n): n is GraphNode => !!n)
})

function nodeFor(id: string): GraphNode | undefined {
  return (
    result.value?.res.graph.nodes.find((n) => n.id === id) ?? store.userOptions.value.find((u) => u.id === id)
  )
}

const nameA = computed(() => displayName(result.value ? nodeFor(result.value.a) : null, result.value?.a))
const nameB = computed(() => displayName(result.value ? nodeFor(result.value.b) : null, result.value?.b))
const hops = computed(() => result.value?.res.hop_length ?? null)

const cypher = computed(() =>
  result.value ? cypherShortestPath(result.value.a, result.value.b, result.value.directed) : '',
)

const datasetName = computed(
  () => store.presets.value.find((p) => p.id === store.activePresetId.value)?.name ?? '当前数据集',
)

async function exportPdf() {
  const r = result.value
  if (!r || exporting.value) return
  exporting.value = true
  try {
    const title = r.res.reachable
      ? `${nameA.value} 到 ${nameB.value} 最短路径报告`
      : `${nameA.value} 与 ${nameB.value} 路径不可达报告`
    await exportQueryReportPdf({
      query_type: 'path',
      title,
      subtitle: r.res.reachable
        ? `共 ${r.res.hop_length ?? 0} 跳，途经 ${Math.max(0, pathNodes.value.length - 2)} 位中间人（${r.directed ? '按关注方向' : '不看关注方向'}）`
        : `在 ${MAX_PATH_HOPS} 步以内未检索到连通路径`,
      dataset_name: datasetName.value,
      query_time_ms: r.res.graph.meta.query_time_ms,
      cypher: cypher.value,
      data: {
        reachable: r.res.reachable,
        hop_length: r.res.hop_length,
        directed: r.directed,
        nodes: pathNodes.value,
      },
    })
  } catch {
    /* toast handled by axios interceptor */
  } finally {
    exporting.value = false
  }
}

async function run() {
  if (!canRun.value) return
  const a = userA.value
  const b = userB.value
  const directed = dirMode.value === 'follow'
  emit('sync', { a, b, ...(directed ? { dir: '1' } : {}) })
  loading.value = true
  failed.value = false
  const mySeq = ++seq
  try {
    const res = await queryApi.getShortestPath({ user_a: a, user_b: b, directed, max_hops: MAX_PATH_HOPS })
    if (mySeq !== seq) return
    result.value = { res, a, b, directed, seq: mySeq }
  } catch {
    if (mySeq === seq) failed.value = true
  } finally {
    if (mySeq === seq) loading.value = false
  }
}

function swap() {
  ;[userA.value, userB.value] = [userB.value, userA.value]
  swapTurns.value++
  if (result.value) run()
}

function switchToUndirected() {
  dirMode.value = 'any'
}

watch(dirMode, () => {
  if (result.value && canRun.value) run()
})

function applyPreset(p: QueryPreset): boolean {
  if (p.mode !== 'path' || !p.a) return false
  userA.value = p.a
  if (p.b) userB.value = p.b
  dirMode.value = p.directed ? 'follow' : 'any'
  if (!p.b) fillDefaultsB()
  return true
}

function fillDefaultsB() {
  if (userB.value) return
  const pair = pickDefaultPair(store.userOptions.value)
  if (!pair) return
  userB.value = pair[0] !== userA.value ? pair[0] : pair[1]
}

function initDefaults(): boolean {
  const pair = pickDefaultPair(store.userOptions.value)
  if (!pair) return false
  userA.value = pair[0]
  userB.value = pair[1]
  return true
}

onMounted(() => {
  if (applyPreset(props.preset)) {
    if (canRun.value) run()
    else {
      const stop = watch(
        () => store.userOptions.value,
        () => {
          fillDefaultsB()
          if (canRun.value) {
            stop()
            run()
          }
        },
      )
    }
    return
  }
  if (initDefaults()) {
    run()
    return
  }
  const stop = watch(
    () => store.userOptions.value,
    () => {
      if (initDefaults()) {
        stop()
        run()
      }
    },
  )
})

watch(
  () => props.preset.nonce,
  () => {
    if (applyPreset(props.preset) && canRun.value) run()
  },
)
</script>

<template>
  <section class="panel">
    <div class="tile controls">
      <label class="field field--user">
        <span class="field__label">起点</span>
        <UserPicker v-model="userA" placeholder="搜索起点的姓名或 ID" />
      </label>
      <button
        type="button"
        class="swap"
        :style="{ '--turns': swapTurns }"
        aria-label="交换起点和终点"
        title="交换起点和终点"
        @click="swap"
      >
        <ArrowLeftRight :size="18" :stroke-width="2" />
      </button>
      <label class="field field--user">
        <span class="field__label">终点</span>
        <UserPicker v-model="userB" placeholder="搜索终点的姓名或 ID" />
      </label>
      <div class="field">
        <span class="field__label">关系方向</span>
        <div class="field__ctl"><Segmented v-model="dirMode" :options="DIR_OPTIONS" /></div>
      </div>
      <div class="field field--action">
        <UiButton variant="primary" :loading="loading" :disabled="!canRun" @click="run">查找最短路径</UiButton>
      </div>
      <p v-if="sameUser" class="controls__hint">起点和终点是同一个人，换一个终点再查。</p>
    </div>

    <div class="result" :class="{ 'is-stale': loading && result }" aria-live="polite">
      <ResultSkeleton v-if="loading && !result" variant="chain" />

      <template v-else-if="result">
        <template v-if="result.res.reachable && pathNodes.length > 1">
          <ResultHeader
            :ms="result.res.graph.meta.query_time_ms"
            :cypher="cypher"
            exportable
            :exporting="exporting"
            @export="exportPdf"
          >
            <template v-if="hops === 1">{{ nameA }} 和 {{ nameB }} 直接相连。</template>
            <template v-else>
              {{ nameA }} 到 {{ nameB }}，中间隔了 <span class="num">{{ hops }}</span> 步。
            </template>
            <template #sub>
              {{ hops === 1 ? '不需要任何中间人' : `途经 ${pathNodes.length - 2} 位中间人` }} ·
              {{ result.directed ? '顺着关注方向走' : '不看关注方向' }} · 最多查找 {{ MAX_PATH_HOPS }} 步 ·
              点击任意一人查看他的社交圈
            </template>
          </ResultHeader>
          <PathChain :key="result.seq" class="result__body" :nodes="pathNodes" :edges="result.res.graph.edges" />
        </template>

        <template v-else>
          <ResultHeader
            :ms="result.res.graph.meta.query_time_ms"
            :cypher="cypher"
            exportable
            :exporting="exporting"
            @export="exportPdf"
          >
            {{ nameA }} 和 {{ nameB }} 之间没有找到路径。
          </ResultHeader>
          <div class="tile result__empty">
            <EmptyState
              :title="`在 ${MAX_PATH_HOPS} 步以内找不到连接他们的路径`"
              :text="
                result.directed
                  ? '「按关注方向」要求每一步都顺着关注走。改成「不看方向」，只要两人之间有关注关系就算相连。'
                  : '他们可能处在两个互不相连的圈子里，换一个人再试试。'
              "
            >
              <template #icon><Route :size="36" :stroke-width="1.6" /></template>
              <UiButton v-if="result.directed" variant="primary" @click="switchToUndirected">改成不看方向再查</UiButton>
            </EmptyState>
          </div>
        </template>
      </template>

      <div v-else class="tile result__empty">
        <EmptyState
          :title="failed ? '这次查询没有成功' : '选两个人，看看他们之间隔了几步'"
          :text="failed ? '确认后端服务正常后，再点一次「查找最短路径」。' : '在上面选好起点和终点，然后点「查找最短路径」。'"
        >
          <template #icon><Route :size="36" :stroke-width="1.6" /></template>
        </EmptyState>
      </div>
    </div>
  </section>
</template>

<style scoped src="./panel.css"></style>

<style scoped>
.controls {
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr) auto auto;
}
.swap {
  align-self: end;
  width: 44px;
  height: 44px;
  margin-bottom: -2px;
  border-radius: 50%;
  border: 1px solid var(--hairline-strong);
  background: var(--bg-raised-2);
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease);
}
.swap:hover {
  background: var(--bg-active);
}
.swap svg {
  transform: rotate(calc(var(--turns) * 180deg));
  transition: transform var(--dur-2) var(--ease);
}
@media (max-width: 1100px) {
  .controls {
    grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  }
}
</style>
