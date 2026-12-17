<script setup lang="ts">
/** N 跳邻居 panel: how far one person reaches in 1–4 steps (the “六度分隔” story). */
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { Waypoints } from 'lucide-vue-next'
import { queryApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { exportQueryReportPdf } from '@/utils/exporters'
import Segmented from '@/components/ui/Segmented.vue'
import UserPicker from '@/components/ui/UserPicker.vue'
import UiButton from '@/components/ui/UiButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ResultHeader from './ResultHeader.vue'
import ResultSkeleton from './ResultSkeleton.vue'
import PersonChip from './PersonChip.vue'
import HopWaterfall from './HopWaterfall.vue'
import {
  NHOP_LIMIT,
  cypherNHop,
  displayName,
  pickDefaultUser,
  type QueryParams,
  type QueryPreset,
} from './queryShared'
import type { GraphNode, NHopQueryResponse } from '@/types/api'

const props = defineProps<{ preset: QueryPreset }>()
const emit = defineEmits<{ sync: [params: QueryParams] }>()
const store = useWorkbenchStore()

const HOP_OPTIONS: Array<{ label: string; value: number }> = [
  { label: '1 跳', value: 1 },
  { label: '2 跳', value: 2 },
  { label: '3 跳', value: 3 },
  { label: '4 跳', value: 4 },
]
const PREVIEW = 24

const user = ref('')
const hops = ref(2)
const loading = ref(false)
const exporting = ref(false)
const failed = ref(false)

interface NHopResult {
  res: NHopQueryResponse
  uid: string
  hops: number
}
const result = shallowRef<NHopResult | null>(null)
let seq = 0

const centerName = computed(() => {
  const r = result.value
  if (!r) return ''
  const c = r.res.graph.nodes.find((n) => n.id === r.uid) ?? store.userOptions.value.find((u) => u.id === r.uid)
  return displayName(c, r.uid)
})

const population = computed(() => {
  const total = result.value?.res.graph.meta.total_nodes_in_db || store.stats.value?.node_count || 0
  return Math.max(0, total - 1)
})

const reached = computed(() =>
  Object.values(result.value?.res.hop_distribution ?? {}).reduce((s, v) => s + Number(v || 0), 0),
)
const reachPct = computed(() => (population.value ? (reached.value / population.value) * 100 : 0))
const reachPctText = computed(() => {
  const v = reachPct.value
  if (v > 0 && v < 1) return '不到 1'
  return String(Math.round(v))
})

/** Outermost hop that actually added people. */
const outerHop = computed(() => {
  const r = result.value
  if (!r) return 0
  for (let h = r.hops; h >= 1; h--) if (Number(r.res.hop_distribution[String(h)] ?? 0) > 0) return h
  return 0
})
const outerCount = computed(() => Number(result.value?.res.hop_distribution[String(outerHop.value)] ?? 0))
const outerPeople = computed<GraphNode[]>(() =>
  (result.value?.res.graph.nodes ?? []).filter((n) => n.hop_distance === outerHop.value).slice(0, PREVIEW),
)

const cypher = computed(() => (result.value ? cypherNHop(result.value.uid, result.value.hops) : ''))

const datasetName = computed(
  () => store.presets.value.find((p) => p.id === store.activePresetId.value)?.name ?? '当前数据集',
)

async function exportPdf() {
  const r = result.value
  if (!r || exporting.value) return
  exporting.value = true
  try {
    await exportQueryReportPdf({
      query_type: 'nhop',
      title: `${centerName.value} 的 ${r.hops} 跳邻居扩散报告`,
      subtitle: `${r.hops} 步之内累计触达 ${reached.value} 人，覆盖全网 ${reachPctText.value}% 的社交成员`,
      dataset_name: datasetName.value,
      query_time_ms: r.res.graph.meta.query_time_ms,
      cypher: cypher.value,
      data: {
        center_name: centerName.value,
        hops: r.hops,
        reached: reached.value,
        population: population.value,
        hop_distribution: r.res.hop_distribution,
        outer_people: outerPeople.value,
      },
    })
  } catch {
    /* toast handled by axios interceptor */
  } finally {
    exporting.value = false
  }
}

async function run() {
  if (!user.value) return
  const uid = user.value
  const h = hops.value
  emit('sync', { a: uid, hops: String(h) })
  loading.value = true
  failed.value = false
  const mySeq = ++seq
  try {
    const res = await queryApi.getNHop({ user_id: uid, hops: h, limit: NHOP_LIMIT })
    if (mySeq !== seq) return
    result.value = { res, uid, hops: h }
  } catch {
    if (mySeq === seq) failed.value = true
  } finally {
    if (mySeq === seq) loading.value = false
  }
}

watch(hops, () => {
  if (result.value && user.value) run()
})

function applyPreset(p: QueryPreset): boolean {
  if (p.mode !== 'nhop' || !p.a) return false
  user.value = p.a
  hops.value = p.hops ?? 2
  return true
}

function initDefault(): boolean {
  const id = pickDefaultUser(store.userOptions.value)
  if (!id) return false
  user.value = id
  return true
}

onMounted(() => {
  if (applyPreset(props.preset) || initDefault()) {
    run()
    return
  }
  const stop = watch(
    () => store.userOptions.value,
    () => {
      if (initDefault()) {
        stop()
        run()
      }
    },
  )
})

watch(
  () => props.preset.nonce,
  () => {
    if (applyPreset(props.preset)) run()
  },
)
</script>

<template>
  <section class="panel">
    <div class="tile controls">
      <label class="field">
        <span class="field__label">从谁出发</span>
        <UserPicker v-model="user" placeholder="搜索姓名或 ID" />
      </label>
      <div class="field">
        <span class="field__label">最多走几步</span>
        <div class="field__ctl"><Segmented v-model="hops" :options="HOP_OPTIONS" /></div>
      </div>
      <div class="field field--action">
        <UiButton variant="primary" :loading="loading" :disabled="!user" @click="run">查找邻居</UiButton>
      </div>
    </div>

    <div class="result" :class="{ 'is-stale': loading && result }" aria-live="polite">
      <ResultSkeleton v-if="loading && !result" variant="bars" />

      <template v-else-if="result">
        <ResultHeader
          :ms="result.res.graph.meta.query_time_ms"
          :cypher="cypher"
          exportable
          :exporting="exporting"
          @export="exportPdf"
        >
          <template v-if="reached">
            <span class="num">{{ result.hops }}</span> 步之内，{{ centerName }} 就能触达全网
            <span class="num">{{ reachPctText }}%</span> 的人。
          </template>
          <template v-else>{{ centerName }} 还没有和任何人建立关注关系。</template>
          <template v-if="reached" #sub>
            共触达 {{ reached }} 人（全网除本人外共 {{ population }} 人）· 每一步只算第一次认识的人，不重复计数
          </template>
        </ResultHeader>

        <div v-if="reached" class="tile reach result__body">
          <HopWaterfall
            :distribution="result.res.hop_distribution"
            :nodes="result.res.graph.nodes"
            :population="population"
            :hops="result.hops"
          />

          <div class="outer">
            <div class="outer__head">
              <h3 class="outer__title">第 {{ outerHop }} 步才认识的人</h3>
              <p class="outer__sub">
                <template v-if="outerHop < result.hops">
                  第 {{ outerHop + 1 }} 步起没有新的人了，{{ outerHop }} 步已经走遍了能连通的所有人。
                </template>
                <template v-if="outerCount > outerPeople.length">按度数显示前 {{ outerPeople.length }} 位，共 {{ outerCount }} 位 · </template>
                点击任意一人查看他的社交圈
              </p>
            </div>
            <div class="outer__chips">
              <PersonChip
                v-for="n in outerPeople"
                :id="n.id"
                :key="n.id"
                :name="n.nickname || n.id"
                :dept="n.department"
                :anomaly="n.is_anomaly === 1"
              />
            </div>
          </div>
        </div>

        <div v-else class="tile result__empty">
          <EmptyState title="这个人是一座孤岛" text="他既没有关注别人，也没有人关注他。换一个人再看看。">
            <template #icon><Waypoints :size="36" :stroke-width="1.6" /></template>
          </EmptyState>
        </div>
      </template>

      <div v-else class="tile result__empty">
        <EmptyState
          :title="failed ? '这次查询没有成功' : '选一个人，看看他几步之内能认识多少人'"
          :text="failed ? '确认后端服务正常后，再点一次「查找邻居」。' : '在上面选好人和步数，然后点「查找邻居」。'"
        >
          <template #icon><Waypoints :size="36" :stroke-width="1.6" /></template>
        </EmptyState>
      </div>
    </div>
  </section>
</template>

<style scoped src="./panel.css"></style>

<style scoped>
.controls {
  grid-template-columns: minmax(260px, 420px) auto 1fr;
}
.controls .field--action {
  align-items: flex-end;
}
.reach {
  padding: 28px 32px 32px;
}
.outer {
  margin-top: var(--s-6);
  padding-top: var(--s-5);
  border-top: 1px solid var(--hairline);
}
.outer__title {
  font-size: var(--fs-h3);
  font-weight: 600;
  letter-spacing: -0.01em;
}
.outer__sub {
  margin-top: 4px;
  font-size: var(--fs-small);
  color: var(--text-2);
}
.outer__chips {
  margin-top: var(--s-4);
  display: flex;
  flex-wrap: wrap;
  gap: var(--s-2);
}
@media (max-width: 1100px) {
  .controls {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .reach {
    padding: 24px;
  }
}
</style>
