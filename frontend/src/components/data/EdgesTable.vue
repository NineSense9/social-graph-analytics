<script setup lang="ts">
/** Paged relation list: who follows / befriends whom. */
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeftRight, ArrowRight, Plus, Trash2, Waypoints } from 'lucide-vue-next'
import { graphApi } from '@/api'
import type { GraphEdge, GraphNode } from '@/types/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { formatInt } from '@/utils/formatters'
import UiButton from '@/components/ui/UiButton.vue'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import UserPicker from '@/components/ui/UserPicker.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import EdgeFormDialog from './EdgeFormDialog.vue'
import { relationLabel } from './presetMeta'

const PAGE_SIZE = 12
const store = useWorkbenchStore()

const source = ref('')
const target = ref('')
const page = ref(1)

const rows = shallowRef<GraphEdge[]>([])
const total = ref(0)
const loading = ref(false)
const loaded = ref(false)
let seq = 0

const userMap = computed(() => {
  const m = new Map<string, GraphNode>()
  for (const u of store.userOptions.value) m.set(u.id, u)
  return m
})
function person(id: string, nickname?: string) {
  const u = userMap.value.get(id)
  return {
    id,
    name: nickname || u?.nickname || id,
    dept: u?.department ?? '',
    anomaly: u?.is_anomaly === 1,
  }
}

async function fetchRows() {
  const my = ++seq
  loading.value = true
  try {
    const res = await graphApi.getEdges({
      page: page.value,
      page_size: PAGE_SIZE,
      source: source.value || '',
      target: target.value || '',
    })
    if (my !== seq) return
    if (res.items.length === 0 && res.total > 0 && page.value > 1) {
      page.value = Math.ceil(res.total / PAGE_SIZE)
      return
    }
    rows.value = res.items || []
    total.value = res.total
  } catch {
    // toast handled by the interceptor
  } finally {
    if (my === seq) {
      loading.value = false
      loaded.value = true
    }
  }
}

function refilter() {
  if (page.value === 1) fetchRows()
  else page.value = 1
}
watch([source, target], refilter)
watch(page, fetchRows)
watch(store.graphVersion, fetchRows)
onMounted(fetchRows)

const hasFilters = computed(() => !!source.value || !!target.value)
function clearFilters() {
  source.value = ''
  target.value = ''
}

const rangeText = computed(() => {
  if (!total.value) return ''
  const from = (page.value - 1) * PAGE_SIZE + 1
  const to = Math.min(page.value * PAGE_SIZE, total.value)
  return `第 ${from}–${to} 段，共 ${formatInt(total.value)} 段`
})

function isFriend(e: GraphEdge) {
  return (e.relation_type || '').toUpperCase() === 'FRIEND'
}

// ---- mutations ----
const dialogOpen = ref(false)
const deletingId = ref('')

async function afterMutation() {
  store.notifyGraphMutated() // the graphVersion watcher refetches this table
  await Promise.all([store.refreshSystemOverview(), store.refreshUserOptions()])
}

async function removeEdge(e: GraphEdge) {
  const a = person(e.source, e.source_nickname).name
  const b = person(e.target, e.target_nickname).name
  const label = relationLabel(e.relation_type)
  try {
    await ElMessageBox.confirm(`删除后，「${a}」和「${b}」之间就不再有这段${label}关系。`, `删除这段${label}关系？`, {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
      confirmButtonClass: 'el-button--danger',
    })
  } catch {
    return
  }
  deletingId.value = e.id
  try {
    await graphApi.deleteEdge({ source: e.source, target: e.target })
    ElMessage.success('关系已删除')
    await afterMutation()
  } catch {
    // toast handled by the interceptor
  } finally {
    deletingId.value = ''
  }
}
</script>

<template>
  <div class="records-pane">
    <div class="records-toolbar">
      <div class="records-toolbar__picker">
        <UserPicker v-model="source" size="large" placeholder="起点：谁" />
      </div>
      <ArrowRight class="records-toolbar__arrow" :size="18" :stroke-width="2" aria-hidden="true" />
      <div class="records-toolbar__picker">
        <UserPicker v-model="target" size="large" placeholder="终点：关注了谁" />
      </div>
      <span class="records-toolbar__spacer" />
      <UiButton variant="accent" @click="dialogOpen = true">
        <Plus :size="16" :stroke-width="2.2" />
        新建关系
      </UiButton>
    </div>

    <div v-if="!loaded" class="sk-rows" aria-hidden="true">
      <div v-for="i in 6" :key="i" class="sk-row">
        <span class="sk-circle" />
        <span class="sk-bar" style="width: 12%" />
        <span class="sk-circle" />
        <span class="sk-bar" style="width: 12%" />
        <span class="sk-bar" style="width: 8%" />
      </div>
    </div>

    <el-table v-else v-loading="loading" :data="rows" row-key="id" class="records-table">
      <el-table-column label="关系" min-width="440">
        <template #default="{ row }">
          <div class="edge">
            <div class="person">
              <PersonAvatar
                :name="person(row.source, row.source_nickname).name"
                :dept="person(row.source, row.source_nickname).dept"
                :anomaly="person(row.source, row.source_nickname).anomaly"
                :size="34"
              />
              <div class="person__text">
                <span class="person__name">{{ person(row.source, row.source_nickname).name }}</span>
                <span class="person__id num">{{ row.source }}</span>
              </div>
            </div>
            <span class="edge__arrow" :class="{ 'is-friend': isFriend(row) }" aria-hidden="true">
              <ArrowLeftRight v-if="isFriend(row)" :size="16" :stroke-width="2" />
              <ArrowRight v-else :size="16" :stroke-width="2" />
            </span>
            <div class="person">
              <PersonAvatar
                :name="person(row.target, row.target_nickname).name"
                :dept="person(row.target, row.target_nickname).dept"
                :anomaly="person(row.target, row.target_nickname).anomaly"
                :size="34"
              />
              <div class="person__text">
                <span class="person__name">{{ person(row.target, row.target_nickname).name }}</span>
                <span class="person__id num">{{ row.target }}</span>
              </div>
            </div>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="类型" width="120">
        <template #default="{ row }">
          <span class="rel-pill" :class="{ 'is-friend': isFriend(row) }">{{ relationLabel(row.relation_type) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="互动权重" width="120" align="right">
        <template #default="{ row }">
          <span class="metric__main num">{{ Number(row.weight ?? 1).toFixed(2) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="建立日期" width="150" align="right">
        <template #default="{ row }">
          <span class="date-cell num">{{ row.created_at || '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column label="" width="84" align="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip content="删除" placement="top" :show-after="250">
              <button
                type="button"
                class="icon-btn icon-btn--danger"
                :disabled="deletingId === row.id"
                aria-label="删除这段关系"
                @click="removeEdge(row)"
              >
                <Trash2 :size="16" :stroke-width="1.9" />
              </button>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>

      <template #empty>
        <EmptyState v-if="hasFilters" :title="source && target ? '这两个人之间没有直接关系' : '没有找到符合条件的关系'" text="换一个起点或终点，或者清除筛选看全部关系。">
          <template #icon><Waypoints :size="32" :stroke-width="1.6" /></template>
          <UiButton variant="secondary" size="sm" @click="clearFilters">清除筛选</UiButton>
        </EmptyState>
        <EmptyState v-else title="图里还没有关系" text="在上面选一份现成的数据，或者导入关系表 edges.csv，也可以手动新建一段。">
          <template #icon><Waypoints :size="32" :stroke-width="1.6" /></template>
          <UiButton variant="accent" size="sm" @click="dialogOpen = true">新建关系</UiButton>
        </EmptyState>
      </template>
    </el-table>

    <div v-if="loaded && total > 0" class="records-pager">
      <span class="records-pager__text num">{{ rangeText }}</span>
      <el-pagination
        v-if="total > PAGE_SIZE"
        v-model:current-page="page"
        :page-size="PAGE_SIZE"
        :total="total"
        layout="prev, pager, next"
        background
      />
    </div>

    <EdgeFormDialog v-model="dialogOpen" :preset-source="source" @saved="afterMutation" />
  </div>
</template>
