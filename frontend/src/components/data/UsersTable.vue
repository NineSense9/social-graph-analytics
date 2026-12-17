<script setup lang="ts">
/** Paged user list with search / department / status filters and row actions. */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Network, Pencil, Plus, ScanSearch, Search, Trash2, UserRound } from 'lucide-vue-next'
import { graphApi } from '@/api'
import type { AnomalyFilterType, GraphNode } from '@/types/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { ANOMALY_TYPES, deptColorVar, type AnomalyTypeKey } from '@/utils/palette'
import { formatInt } from '@/utils/formatters'
import UiButton from '@/components/ui/UiButton.vue'
import Segmented from '@/components/ui/Segmented.vue'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import AnomalyGlyph from '@/components/ui/AnomalyGlyph.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UserFormDialog from './UserFormDialog.vue'

const PAGE_SIZE = 12
const store = useWorkbenchStore()
const router = useRouter()

const keyword = ref('')
const dept = ref('')
const filter = ref<AnomalyFilterType>('all')
const page = ref(1)
const filterOptions: Array<{ label: string; value: AnomalyFilterType }> = [
  { label: '全部', value: 'all' },
  { label: '已标注异常', value: 'gt_anomaly' },
  { label: '检出异常', value: 'pred_anomaly' },
  { label: '正常', value: 'normal' },
]
const departments = computed(() => store.stats.value?.departments ?? [])

const rows = shallowRef<GraphNode[]>([])
const total = ref(0)
const loading = ref(false)
const loaded = ref(false)
let seq = 0

async function fetchRows() {
  const my = ++seq
  loading.value = true
  try {
    const res = await graphApi.getUsers({
      page: page.value,
      page_size: PAGE_SIZE,
      keyword: keyword.value.trim(),
      department: dept.value || '',
      anomaly_filter: filter.value,
    })
    if (my !== seq) return
    // Deleting the last row of the last page: step back one page
    if (res.items.length === 0 && res.total > 0 && page.value > 1) {
      page.value = Math.ceil(res.total / PAGE_SIZE)
      return
    }
    rows.value = res.items || []
    total.value = res.total
  } catch {
    // toast handled by the interceptor; keep the previous rows visible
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

let debounce: ReturnType<typeof setTimeout> | null = null
watch(keyword, () => {
  if (debounce) clearTimeout(debounce)
  debounce = setTimeout(refilter, 300)
})
watch([dept, filter], refilter)
watch(page, fetchRows)
watch(store.graphVersion, fetchRows)
onMounted(fetchRows)
onBeforeUnmount(() => {
  if (debounce) clearTimeout(debounce)
})

const hasFilters = computed(() => !!keyword.value.trim() || !!dept.value || filter.value !== 'all')
function clearFilters() {
  keyword.value = ''
  dept.value = ''
  filter.value = 'all'
}

const rangeText = computed(() => {
  if (!total.value) return ''
  const from = (page.value - 1) * PAGE_SIZE + 1
  const to = Math.min(page.value * PAGE_SIZE, total.value)
  return `第 ${from}–${to} 位，共 ${formatInt(total.value)} 位`
})

function anomalyMeta(row: GraphNode): { key: AnomalyTypeKey | null; label: string } {
  const key = row.anomaly_type as AnomalyTypeKey
  return key in ANOMALY_TYPES ? { key, label: ANOMALY_TYPES[key].label } : { key: null, label: '异常账号' }
}
function rowClass({ row }: { row: GraphNode }) {
  return row.is_anomaly === 1 ? 'is-anomaly' : ''
}

// ---- mutations ----
const dialogOpen = ref(false)
const editing = shallowRef<GraphNode | null>(null)
const deletingId = ref('')

function openCreate() {
  editing.value = null
  dialogOpen.value = true
}
function openEdit(row: GraphNode) {
  editing.value = row
  dialogOpen.value = true
}
function openCircle(row: GraphNode) {
  router.push({ path: '/circle', query: { user: row.id } })
}

async function afterMutation() {
  store.notifyGraphMutated() // the graphVersion watcher refetches this table
  await Promise.all([store.refreshSystemOverview(), store.refreshUserOptions()])
}

async function removeUser(row: GraphNode) {
  const name = row.nickname || row.id
  try {
    await ElMessageBox.confirm(
      `「${name}」和与 TA 有关的全部关注关系会一起删除，这一步无法撤销。`,
      `删除用户「${name}」？`,
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }
  deletingId.value = row.id
  try {
    await graphApi.deleteUser(row.id)
    ElMessage.success(`已删除「${name}」`)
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
      <el-input v-model="keyword" clearable placeholder="搜索昵称、用户名或 ID" class="records-toolbar__search">
        <template #prefix><Search :size="16" :stroke-width="2" /></template>
      </el-input>
      <el-select v-model="dept" clearable size="large" placeholder="全部院系" class="records-toolbar__dept">
        <el-option v-for="d in departments" :key="d.name" :value="d.name" :label="d.name">
          <span class="dm-dept-option">
            <i class="dm-dept-dot" :style="{ background: deptColorVar(d.name) }" />
            <span>{{ d.name }}</span>
            <span class="dm-dept-option__count num">{{ d.count }}</span>
          </span>
        </el-option>
      </el-select>
      <Segmented v-model="filter" :options="filterOptions" size="sm" />
      <span class="records-toolbar__spacer" />
      <UiButton variant="accent" @click="openCreate">
        <Plus :size="16" :stroke-width="2.2" />
        新建用户
      </UiButton>
    </div>

    <div v-if="!loaded" class="sk-rows" aria-hidden="true">
      <div v-for="i in 6" :key="i" class="sk-row">
        <span class="sk-circle" />
        <span class="sk-bar" style="width: 18%" />
        <span class="sk-bar" style="width: 14%" />
        <span class="sk-bar" style="width: 8%" />
        <span class="sk-bar" style="width: 12%" />
      </div>
    </div>

    <el-table
      v-else
      v-loading="loading"
      :data="rows"
      row-key="id"
      class="records-table"
      :row-class-name="rowClass"
    >
      <el-table-column label="用户" min-width="240">
        <template #default="{ row }">
          <div class="person">
            <PersonAvatar :name="row.nickname || row.id" :dept="row.department" :size="38" :anomaly="row.is_anomaly === 1" />
            <div class="person__text">
              <span class="person__name">{{ row.nickname || row.id }}</span>
              <span class="person__id num">{{ row.id }}<template v-if="row.username && row.username !== row.id"> · {{ row.username }}</template></span>
            </div>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="院系" min-width="170">
        <template #default="{ row }">
          <span class="dept-cell">
            <i class="dm-dept-dot" :style="{ background: deptColorVar(row.department) }" />
            {{ row.department || '未分组' }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="度数" width="150" align="right">
        <template #default="{ row }">
          <div class="metric">
            <span class="metric__main num">{{ formatInt(row.degree) }}</span>
            <span class="metric__sub num">关注 {{ formatInt(row.out_degree) }} · 粉丝 {{ formatInt(row.in_degree) }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="聚类系数" width="110" align="right">
        <template #default="{ row }">
          <span class="metric__main num">{{ Number(row.clustering_coef ?? 0).toFixed(2) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" min-width="210">
        <template #default="{ row }">
          <div class="status">
            <span v-if="row.is_anomaly === 1" class="status__pill is-danger">
              <AnomalyGlyph v-if="anomalyMeta(row).key" :type="anomalyMeta(row).key as AnomalyTypeKey" :size="14" detail="icon" :play="false" />
              {{ anomalyMeta(row).label }}
            </span>
            <span v-else class="status__plain">正常</span>
            <el-tooltip v-if="row.predicted_anomaly === 1" content="最近一次检测把 TA 判为异常" placement="top" :show-after="250">
              <span class="status__detect">
                <ScanSearch :size="13" :stroke-width="2" />
                检出
              </span>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="" width="148" align="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip content="查看社交圈" placement="top" :show-after="250">
              <button type="button" class="icon-btn" :aria-label="`查看 ${row.nickname || row.id} 的社交圈`" @click="openCircle(row)">
                <Network :size="17" :stroke-width="1.9" />
              </button>
            </el-tooltip>
            <el-tooltip content="编辑" placement="top" :show-after="250">
              <button type="button" class="icon-btn" :aria-label="`编辑 ${row.nickname || row.id}`" @click="openEdit(row)">
                <Pencil :size="16" :stroke-width="1.9" />
              </button>
            </el-tooltip>
            <el-tooltip content="删除" placement="top" :show-after="250">
              <button
                type="button"
                class="icon-btn icon-btn--danger"
                :disabled="deletingId === row.id"
                :aria-label="`删除 ${row.nickname || row.id}`"
                @click="removeUser(row)"
              >
                <Trash2 :size="16" :stroke-width="1.9" />
              </button>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>

      <template #empty>
        <EmptyState
          v-if="hasFilters"
          title="没有符合条件的用户"
          text="换个关键词或院系试试，或者清除筛选看全部用户。"
        >
          <template #icon><Search :size="32" :stroke-width="1.6" /></template>
          <UiButton variant="secondary" size="sm" @click="clearFilters">清除筛选</UiButton>
        </EmptyState>
        <EmptyState v-else title="图里还没有用户" text="在上面选一份现成的数据，或者导入自己的 CSV，也可以手动新建一位。">
          <template #icon><UserRound :size="32" :stroke-width="1.6" /></template>
          <UiButton variant="accent" size="sm" @click="openCreate">新建用户</UiButton>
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

    <UserFormDialog v-model="dialogOpen" :user="editing" @saved="afterMutation" />
  </div>
</template>
