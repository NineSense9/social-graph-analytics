<script setup lang="ts">
/** 好友列表 panel: one user, a direction filter, friends grouped by department. */
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { Users } from 'lucide-vue-next'
import { queryApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { exportQueryReportPdf } from '@/utils/exporters'
import Segmented from '@/components/ui/Segmented.vue'
import UserPicker from '@/components/ui/UserPicker.vue'
import UiButton from '@/components/ui/UiButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { deptColorVar } from '@/utils/palette'
import ResultHeader from './ResultHeader.vue'
import ResultSkeleton from './ResultSkeleton.vue'
import PersonChip from './PersonChip.vue'
import { cypherFriends, displayName, pickDefaultUser, type QueryParams, type QueryPreset } from './queryShared'
import type { FriendDirection, FriendItem, FriendsQueryResponse } from '@/types/api'

const props = defineProps<{ preset: QueryPreset }>()
const emit = defineEmits<{ sync: [params: QueryParams] }>()
const store = useWorkbenchStore()

const DIR_OPTIONS: Array<{ label: string; value: FriendDirection }> = [
  { label: '全部', value: 'all' },
  { label: '他关注的', value: 'outgoing' },
  { label: '关注他的', value: 'incoming' },
  { label: '互相关注', value: 'mutual' },
]

const user = ref('')
const direction = ref<FriendDirection>('all')
const loading = ref(false)
const exporting = ref(false)
const failed = ref(false)

interface FriendsResult {
  res: FriendsQueryResponse
  uid: string
  direction: FriendDirection
}
const result = shallowRef<FriendsResult | null>(null)
let seq = 0

const centerName = computed(() => {
  const r = result.value
  if (!r) return ''
  const c = r.res.graph.nodes.find((n) => n.id === r.uid) ?? store.userOptions.value.find((u) => u.id === r.uid)
  return displayName(c, r.uid)
})

const anomalyIds = computed(() => {
  const s = new Set<string>()
  result.value?.res.graph.nodes.forEach((n) => n.is_anomaly === 1 && s.add(n.id))
  return s
})

const friends = computed<FriendItem[]>(() => result.value?.res.friends ?? [])
const mutualCount = computed(() => friends.value.filter((f) => f.direction === 'mutual').length)
const outCount = computed(() => friends.value.filter((f) => f.direction !== 'incoming').length)
const inCount = computed(() => friends.value.filter((f) => f.direction !== 'outgoing').length)

const groups = computed(() => {
  const map = new Map<string, FriendItem[]>()
  for (const f of friends.value) {
    const k = f.department || '未分组'
    if (!map.has(k)) map.set(k, [])
    map.get(k)!.push(f)
  }
  return [...map.entries()]
    .map(([dept, items]) => ({ dept, items }))
    .sort((x, y) => y.items.length - x.items.length || x.dept.localeCompare(y.dept, 'zh-CN'))
})

const DIR_HINT: Record<string, string> = { outgoing: '他关注的', incoming: '关注他的', mutual: '互相关注' }

const cypher = computed(() => (result.value ? cypherFriends(result.value.uid, result.value.direction) : ''))

const datasetName = computed(
  () => store.presets.value.find((p) => p.id === store.activePresetId.value)?.name ?? '当前数据集',
)

async function exportPdf() {
  const r = result.value
  if (!r || exporting.value) return
  exporting.value = true
  try {
    const dirLabel = DIR_OPTIONS.find((d) => d.value === r.direction)?.label ?? '全部'
    await exportQueryReportPdf({
      query_type: 'friends',
      title: `${centerName.value} 的直接好友关系报告`,
      subtitle: `筛选条件：${dirLabel} · 共命中 ${friends.value.length} 位好友（互关 ${mutualCount.value} 人，覆盖 ${groups.value.length} 个院系）`,
      dataset_name: datasetName.value,
      query_time_ms: r.res.graph.meta.query_time_ms,
      cypher: cypher.value,
      data: {
        center_name: centerName.value,
        direction_label: dirLabel,
        friends: friends.value.map((f) => ({
          ...f,
          is_anomaly: anomalyIds.value.has(f.id),
        })),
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
  const dir = direction.value
  emit('sync', { a: uid, ...(dir !== 'all' ? { direction: dir } : {}) })
  loading.value = true
  failed.value = false
  const mySeq = ++seq
  try {
    const res = await queryApi.getFriends({ user_id: uid, direction: dir })
    if (mySeq !== seq) return
    result.value = { res, uid, direction: dir }
  } catch {
    if (mySeq === seq) failed.value = true
  } finally {
    if (mySeq === seq) loading.value = false
  }
}

watch(direction, () => {
  if (result.value && user.value) run()
})

function applyPreset(p: QueryPreset): boolean {
  if (p.mode !== 'friends' || !p.a) return false
  user.value = p.a
  direction.value = p.direction ?? 'all'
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
        <span class="field__label">查谁的好友</span>
        <UserPicker v-model="user" placeholder="搜索姓名或 ID" />
      </label>
      <div class="field">
        <span class="field__label">关注关系</span>
        <div class="field__ctl"><Segmented v-model="direction" :options="DIR_OPTIONS" /></div>
      </div>
      <div class="field field--action">
        <UiButton variant="primary" :loading="loading" :disabled="!user" @click="run">查看好友</UiButton>
      </div>
    </div>

    <div class="result" :class="{ 'is-stale': loading && result }" aria-live="polite">
      <ResultSkeleton v-if="loading && !result" variant="rows" />

      <template v-else-if="result">
        <ResultHeader
          :ms="result.res.graph.meta.query_time_ms"
          :cypher="cypher"
          exportable
          :exporting="exporting"
          @export="exportPdf"
        >
          <template v-if="result.direction === 'all'">
            {{ centerName }} 有 <span class="num">{{ friends.length }}</span> 位好友，其中
            <span class="num">{{ mutualCount }}</span> 位互相关注。
          </template>
          <template v-else-if="result.direction === 'outgoing'">
            {{ centerName }} 关注了 <span class="num">{{ friends.length }}</span> 人，其中
            <span class="num">{{ mutualCount }}</span> 人回关了。
          </template>
          <template v-else-if="result.direction === 'incoming'">
            <span class="num">{{ friends.length }}</span> 人关注了 {{ centerName }}，{{ centerName }} 回关了其中
            <span class="num">{{ mutualCount }}</span> 人。
          </template>
          <template v-else>
            {{ centerName }} 和 <span class="num">{{ friends.length }}</span> 人互相关注。
          </template>
          <template v-if="friends.length" #sub>
            <template v-if="result.direction === 'all'">他关注了 {{ outCount }} 人 · {{ inCount }} 人关注了他 · </template>
            来自 {{ groups.length }} 个院系 · 点击任意一人查看他的社交圈
          </template>
        </ResultHeader>

        <div v-if="friends.length" class="tile groups result__body">
          <div v-for="g in groups" :key="g.dept" class="group">
            <div class="group__head">
              <span class="group__dot" :style="{ background: deptColorVar(g.dept) }" />
              <span class="group__name">{{ g.dept }}</span>
              <span class="group__count num">{{ g.items.length }} 人</span>
            </div>
            <div class="group__chips">
              <PersonChip
                v-for="f in g.items"
                :id="f.id"
                :key="f.id"
                :name="f.nickname || f.id"
                :dept="f.department"
                :anomaly="anomalyIds.has(f.id)"
                :mutual="f.direction === 'mutual'"
                :hint="DIR_HINT[f.direction] ?? ''"
              />
            </div>
          </div>
        </div>

        <div v-else class="tile result__empty">
          <EmptyState
            title="没有符合条件的好友"
            :text="result.direction === 'all' ? '这个人还没有任何关注关系。' : '换成「全部」看看他所有的关注关系。'"
          >
            <template #icon><Users :size="36" :stroke-width="1.6" /></template>
            <UiButton v-if="result.direction !== 'all'" variant="secondary" @click="direction = 'all'">
              看全部好友
            </UiButton>
          </EmptyState>
        </div>
      </template>

      <div v-else class="tile result__empty">
        <EmptyState
          :title="failed ? '这次查询没有成功' : '选一个人，看看他的好友都在哪些院系'"
          :text="failed ? '确认后端服务正常后，再点一次「查看好友」。' : '在上面选好人，然后点「查看好友」。'"
        >
          <template #icon><Users :size="36" :stroke-width="1.6" /></template>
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
.groups {
  padding: var(--s-2) 0;
}
.group {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: var(--s-5);
  align-items: start;
  padding: var(--s-5) 28px;
}
.group + .group {
  border-top: 1px solid var(--hairline);
}
.group__head {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 38px;
}
.group__dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}
.group__name {
  font-size: var(--fs-body);
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.group__count {
  font-size: var(--fs-small);
  color: var(--text-2);
  margin-left: auto;
  flex-shrink: 0;
}
.group__chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s-2);
}
@media (max-width: 1100px) {
  .controls {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .group {
    grid-template-columns: 1fr;
    gap: var(--s-3);
  }
  .group__count {
    margin-left: 0;
  }
}
</style>
