<script setup lang="ts">
import { ref, shallowRef, computed, watch, onMounted, onActivated } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import {
  Database,
  Upload,
  FileSpreadsheet,
  Download,
  Trash2,
  Plus,
  Search,
  Edit3,
  Crosshair,
  Link2,
  Users,
  CheckCircle2,
  RotateCcw,
} from 'lucide-vue-next'
import UserEditDialog from '@/components/UserEditDialog.vue'
import { datasetApi, graphApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import type { AnomalyFilterType, GraphEdge, GraphNode } from '@/types/api'
import {
  downloadTextFile,
  formatDecimal,
  formatInt,
  getAnomalyTypeMeta,
} from '@/utils/formatters'

defineOptions({ name: 'DataManageView' })

const router = useRouter()
const store = useWorkbenchStore()

// CSV Upload State
const edgesFile = ref<File | null>(null)
const usersFile = ref<File | null>(null)
const clearBeforeImport = ref(true)
const isImportingCsv = ref(false)
const isClearingDb = ref(false)
const edgesInputRef = ref<HTMLInputElement | null>(null)
const usersInputRef = ref<HTMLInputElement | null>(null)

// CRUD Tabs
const activeCrudTab = ref<'users' | 'edges'>('users')

// Users Table State
const usersList = shallowRef<GraphNode[]>([])
const usersTotal = ref(0)
const usersPage = ref(1)
const usersPageSize = ref(15)
const usersKeyword = ref('')
const usersDepartment = ref('')
const usersAnomalyFilter = ref<AnomalyFilterType>('all')
const isLoadingUsers = ref(false)

// User Create/Edit Modal
const showUserModal = ref(false)
const userModalMode = ref<'create' | 'edit'>('create')
const editingUser = ref<GraphNode | null>(null)

// Edges Table State
const edgesList = shallowRef<GraphEdge[]>([])
const edgesTotal = ref(0)
const edgesPage = ref(1)
const edgesPageSize = ref(15)
const edgesSourceFilter = ref('')
const edgesTargetFilter = ref('')
const edgesKeyword = ref('')
const isLoadingEdges = ref(false)

// Create Edge Modal
const showEdgeModal = ref(false)
const edgeFormRef = ref<FormInstance>()
const isSavingEdge = ref(false)
const edgeForm = ref({
  source: '',
  target: '',
  relation_type: 'FOLLOWS',
  weight: 1.0,
})

const edgeRules: FormRules = {
  source: [{ required: true, message: '请选择或输入起始用户 ID', trigger: 'change' }],
  target: [{ required: true, message: '请选择或输入目标用户 ID', trigger: 'change' }],
}

const seenGraphVersion = ref(-1)

const departmentNames = computed(() =>
  store.departmentList.value.map((d) => d.name)
)

const displayPresets = computed(() => {
  if (store.presets.value.length > 0) return store.presets.value
  return [
    {
      id: 'campus_social',
      name: '中文校园社交网络（含预注入异常）',
      description: '300 名校园用户与 18 个三类典型异常账号，含院系社群结构，适合开箱演示',
      node_count: 318,
      edge_count: 1680,
      anomaly_count: 18,
    },
  ]
})

function handleSelectEdgesFile(e: Event) {
  const input = e.target as HTMLInputElement
  edgesFile.value = input.files?.[0] ?? null
}

function handleSelectUsersFile(e: Event) {
  const input = e.target as HTMLInputElement
  usersFile.value = input.files?.[0] ?? null
}

function resetSelectedFiles() {
  edgesFile.value = null
  usersFile.value = null
  if (edgesInputRef.value) edgesInputRef.value.value = ''
  if (usersInputRef.value) usersInputRef.value.value = ''
}

async function handleCsvImport() {
  if (!edgesFile.value) {
    ElMessage.warning('请先选择必传的关系边文件 edges.csv')
    return
  }
  isImportingCsv.value = true
  try {
    const fd = new FormData()
    fd.append('edges_file', edgesFile.value)
    if (usersFile.value) {
      fd.append('users_file', usersFile.value)
    }
    fd.append('clear_existing', String(clearBeforeImport.value))

    const res = await datasetApi.importCsv(fd)
    ElMessage.success(
      `${res.message}：导入 ${res.imported_nodes} 节点、${res.imported_edges} 关系（耗时 ${res.elapsed_ms.toFixed(1)} ms）`
    )
    resetSelectedFiles()
    await Promise.all([
      store.refreshSystemOverview(true),
      store.refreshUserOptions(),
      fetchUsers(),
      fetchEdges(),
    ])
    store.notifyGraphMutated()
  } finally {
    isImportingCsv.value = false
  }
}

function downloadUsersTemplate() {
  const sample = [
    'id,username,nickname,department,bio,account_age_days,post_count,is_anomaly,anomaly_type',
    'U0001,lin_yu,林宇,计算机学院,图计算与复杂网络研究,620,85,0,normal',
    'U0002,chen_chen,陈晨,计算机学院,后端系统开发爱好者,540,62,0,normal',
    'U0003,zhao_min,赵敏,数学学院,统计建模与数据分析,480,41,0,normal',
    'U_SPAM_01,spam_01,推广营销号01,异常注入组,低质批量营销关注账号,12,240,1,spammer',
  ].join('\n')
  downloadTextFile('users_template.csv', sample)
}

function downloadEdgesTemplate() {
  const sample = [
    'source,target,relation_type,weight,created_at',
    'U0001,U0002,FOLLOWS,1.5,2026-01-15',
    'U0002,U0001,FOLLOWS,1.5,2026-01-16',
    'U0001,U0003,FOLLOWS,1.0,2026-02-03',
    'U_SPAM_01,U0001,FOLLOWS,0.5,2026-03-01',
    'U_SPAM_01,U0002,FOLLOWS,0.5,2026-03-01',
  ].join('\n')
  downloadTextFile('edges_template.csv', sample)
}

async function handleClearDatabase() {
  try {
    await ElMessageBox.confirm(
      '此操作将永久删除当前图数据库中的全部用户节点与社交关系边。确认继续清空吗？',
      '清空图数据库二次确认',
      {
        confirmButtonText: '确认清空全部数据',
        cancelButtonText: '取消',
        type: 'warning',
        confirmButtonClass: 'el-button--danger',
      }
    )
  } catch {
    return
  }

  isClearingDb.value = true
  try {
    const res = await datasetApi.clearDatabase()
    ElMessage.success(res.message || '图数据库已清空')
    usersPage.value = 1
    edgesPage.value = 1
    await Promise.all([
      store.refreshSystemOverview(true),
      store.refreshUserOptions(),
      fetchUsers(),
      fetchEdges(),
    ])
    store.notifyGraphMutated()
  } finally {
    isClearingDb.value = false
  }
}

async function handleLoadPresetCard(presetId: string) {
  const res = await store.loadPresetById(presetId, true)
  if (res) {
    usersPage.value = 1
    edgesPage.value = 1
    await Promise.all([fetchUsers(), fetchEdges()])
  }
}

// Users CRUD Operations
async function fetchUsers() {
  isLoadingUsers.value = true
  try {
    const res = await graphApi.getUsers({
      page: usersPage.value,
      page_size: usersPageSize.value,
      keyword: usersKeyword.value.trim(),
      department: usersDepartment.value,
      anomaly_filter: usersAnomalyFilter.value,
    })
    usersList.value = res.items || []
    usersTotal.value = res.total || 0
  } finally {
    isLoadingUsers.value = false
  }
}

function handleSearchUsers() {
  usersPage.value = 1
  fetchUsers()
}

function handleResetUserFilters() {
  usersKeyword.value = ''
  usersDepartment.value = ''
  usersAnomalyFilter.value = 'all'
  usersPage.value = 1
  fetchUsers()
}

function openCreateUserModal() {
  userModalMode.value = 'create'
  editingUser.value = null
  showUserModal.value = true
}

function openEditUserModal(row: GraphNode) {
  userModalMode.value = 'edit'
  editingUser.value = row
  showUserModal.value = true
}

async function handleUserSaved() {
  await Promise.all([
    fetchUsers(),
    store.refreshSystemOverview(true),
    store.refreshUserOptions(),
  ])
  store.notifyGraphMutated()
}

async function handleDeleteUser(row: GraphNode) {
  await graphApi.deleteUser(row.id)
  ElMessage.success(`已删除用户节点 ${row.nickname || row.id} 及其关联关系边`)
  await Promise.all([
    fetchUsers(),
    fetchEdges(),
    store.refreshSystemOverview(true),
    store.refreshUserOptions(),
  ])
  store.notifyGraphMutated()
}

function locateNodeInWorkbench(userId: string, highlightAnomaly = false) {
  store.requestFocusInGraph(userId, highlightAnomaly)
  router.push('/workbench')
}

// Edges CRUD Operations
async function fetchEdges() {
  isLoadingEdges.value = true
  try {
    const res = await graphApi.getEdges({
      page: edgesPage.value,
      page_size: edgesPageSize.value,
      source: edgesSourceFilter.value.trim(),
      target: edgesTargetFilter.value.trim(),
      keyword: edgesKeyword.value.trim(),
    })
    edgesList.value = res.items || []
    edgesTotal.value = res.total || 0
  } finally {
    isLoadingEdges.value = false
  }
}

function handleSearchEdges() {
  edgesPage.value = 1
  fetchEdges()
}

function handleResetEdgeFilters() {
  edgesSourceFilter.value = ''
  edgesTargetFilter.value = ''
  edgesKeyword.value = ''
  edgesPage.value = 1
  fetchEdges()
}

function openCreateEdgeModal() {
  const opts = store.userOptions.value
  edgeForm.value = {
    source: opts[0]?.id || '',
    target: opts[1]?.id || '',
    relation_type: 'FOLLOWS',
    weight: 1.0,
  }
  showEdgeModal.value = true
}

async function handleSubmitEdge() {
  if (!edgeFormRef.value) return
  const valid = await edgeFormRef.value.validate().catch(() => false)
  if (!valid) return

  if (edgeForm.value.source.trim() === edgeForm.value.target.trim()) {
    ElMessage.warning('起始用户与目标用户不能相同（禁止自环关注）')
    return
  }

  isSavingEdge.value = true
  try {
    await graphApi.createEdge({
      source: edgeForm.value.source.trim(),
      target: edgeForm.value.target.trim(),
      relation_type: edgeForm.value.relation_type,
      weight: edgeForm.value.weight,
    })
    ElMessage.success(
      `已建立关系边 ${edgeForm.value.source} → ${edgeForm.value.target}`
    )
    showEdgeModal.value = false
    await Promise.all([fetchEdges(), fetchUsers(), store.refreshSystemOverview(true)])
    store.notifyGraphMutated()
  } finally {
    isSavingEdge.value = false
  }
}

async function handleDeleteEdge(row: GraphEdge) {
  await graphApi.deleteEdge({ source: row.source, target: row.target })
  ElMessage.success(`已解除关系边 ${row.source} → ${row.target}`)
  await Promise.all([fetchEdges(), fetchUsers(), store.refreshSystemOverview(true)])
  store.notifyGraphMutated()
}

watch(
  () => store.graphVersion.value,
  (ver) => {
    if (ver !== seenGraphVersion.value) {
      seenGraphVersion.value = ver
      fetchUsers()
      fetchEdges()
    }
  }
)

onMounted(() => {
  seenGraphVersion.value = store.graphVersion.value
  fetchUsers()
  fetchEdges()
})

onActivated(() => {
  if (store.graphVersion.value !== seenGraphVersion.value) {
    seenGraphVersion.value = store.graphVersion.value
    fetchUsers()
    fetchEdges()
  }
})
</script>

<template>
  <div class="data-manage-page">
    <!-- Top Section: Preset Loader + CSV Batch Import -->
    <div class="import-grid">
      <!-- Left: Preset Datasets Quick Load -->
      <section class="wb-panel import-panel">
        <div class="panel-head">
          <h2 class="wb-section-title">
            <Database :size="17" :stroke-width="1.85" class="title-icon" />
            <span>预置标准图数据集一键加载</span>
          </h2>
          <span class="wb-badge wb-badge--brand">开箱即用</span>
        </div>

        <div class="preset-cards-list">
          <div
            v-for="preset in displayPresets"
            :key="preset.id"
            class="preset-row-card"
            :class="{ 'preset-row-card--active': store.activePresetId.value === preset.id }"
          >
            <div class="preset-info">
              <div class="preset-name-line">
                <strong class="preset-name">{{ preset.name }}</strong>
                <span class="mono-id preset-id-tag">{{ preset.id }}</span>
              </div>
              <p class="preset-desc">{{ preset.description }}</p>
              <div class="preset-metrics tabular-nums">
                <span>节点 <strong>{{ formatInt(preset.node_count) }}</strong></span>
                <span>·</span>
                <span>关系 <strong>{{ formatInt(preset.edge_count) }}</strong></span>
                <span>·</span>
                <span class="metric-anom">
                  异常样本 <strong>{{ formatInt(preset.anomaly_count) }}</strong>
                </span>
              </div>
            </div>

            <el-button
              type="primary"
              :loading="store.isLoadingPreset.value"
              @click="handleLoadPresetCard(preset.id)"
            >
              一键导入 Neo4j
            </el-button>
          </div>
        </div>
      </section>

      <!-- Right: CSV Upload & Database Reset -->
      <section class="wb-panel import-panel">
        <div class="panel-head">
          <h2 class="wb-section-title">
            <Upload :size="17" :stroke-width="1.85" class="title-icon" />
            <span>CSV 批量导入与数据库维护</span>
          </h2>
          <div class="head-template-links">
            <button type="button" class="text-link-btn" @click="downloadUsersTemplate">
              <Download :size="13" />
              <span>下载 users.csv 模板</span>
            </button>
            <button type="button" class="text-link-btn" @click="downloadEdgesTemplate">
              <Download :size="13" />
              <span>下载 edges.csv 模板</span>
            </button>
          </div>
        </div>

        <div class="csv-pickers">
          <label class="file-picker-box" :class="{ 'file-picker-box--picked': edgesFile }">
            <input
              ref="edgesInputRef"
              type="file"
              accept=".csv,text/csv"
              class="sr-only-input"
              @change="handleSelectEdgesFile"
            />
            <FileSpreadsheet :size="18" :stroke-width="1.8" class="picker-icon" />
            <div class="picker-copy">
              <span class="picker-title">
                {{ edgesFile ? edgesFile.name : '选择社交关系表 edges.csv（必传）' }}
              </span>
              <span class="picker-sub">
                必含列: source, target；可选列: relation_type, weight, created_at
              </span>
            </div>
            <CheckCircle2 v-if="edgesFile" :size="16" class="picked-check" />
          </label>

          <label class="file-picker-box" :class="{ 'file-picker-box--picked': usersFile }">
            <input
              ref="usersInputRef"
              type="file"
              accept=".csv,text/csv"
              class="sr-only-input"
              @change="handleSelectUsersFile"
            />
            <FileSpreadsheet :size="18" :stroke-width="1.8" class="picker-icon" />
            <div class="picker-copy">
              <span class="picker-title">
                {{ usersFile ? usersFile.name : '选择用户属性表 users.csv（选传）' }}
              </span>
              <span class="picker-sub">
                列: id, nickname, department, bio, account_age_days, post_count, is_anomaly
              </span>
            </div>
            <CheckCircle2 v-if="usersFile" :size="16" class="picked-check" />
          </label>
        </div>

        <div class="csv-actions-bar">
          <el-checkbox v-model="clearBeforeImport">
            导入前清空现有图数据
          </el-checkbox>

          <div class="csv-buttons">
            <el-button
              type="danger"
              plain
              :loading="isClearingDb"
              @click="handleClearDatabase"
            >
              <Trash2 :size="14" style="margin-right: 4px" />
              清空数据库
            </el-button>
            <el-button
              type="primary"
              :loading="isImportingCsv"
              :disabled="!edgesFile"
              @click="handleCsvImport"
            >
              <Upload :size="14" style="margin-right: 5px" />
              执行 CSV 批量导入
            </el-button>
          </div>
        </div>
      </section>
    </div>

    <!-- Bottom Section: Dual-Tab Node & Edge CRUD Management -->
    <section class="wb-panel crud-panel">
      <div class="crud-tabs-header">
        <div class="crud-tab-group" role="tablist">
          <button
            type="button"
            role="tab"
            class="crud-tab"
            :class="{ 'crud-tab--active': activeCrudTab === 'users' }"
            :aria-selected="activeCrudTab === 'users'"
            @click="activeCrudTab = 'users'"
          >
            <Users :size="15" :stroke-width="1.85" />
            <span>用户节点管理</span>
            <span class="tab-count tabular-nums">{{ formatInt(usersTotal) }}</span>
          </button>

          <button
            type="button"
            role="tab"
            class="crud-tab"
            :class="{ 'crud-tab--active': activeCrudTab === 'edges' }"
            :aria-selected="activeCrudTab === 'edges'"
            @click="activeCrudTab = 'edges'"
          >
            <Link2 :size="15" :stroke-width="1.85" />
            <span>社交关系边管理</span>
            <span class="tab-count tabular-nums">{{ formatInt(edgesTotal) }}</span>
          </button>
        </div>

        <div class="crud-primary-cta">
          <el-button
            v-if="activeCrudTab === 'users'"
            type="primary"
            @click="openCreateUserModal"
          >
            <Plus :size="15" style="margin-right: 4px" />
            新增用户节点
          </el-button>
          <el-button
            v-else
            type="primary"
            @click="openCreateEdgeModal"
          >
            <Plus :size="15" style="margin-right: 4px" />
            新增关注 / 好友关系
          </el-button>
        </div>
      </div>

      <!-- TAB 1: Users CRUD -->
      <div v-if="activeCrudTab === 'users'" class="crud-body">
        <div class="filter-toolbar">
          <el-input
            v-model="usersKeyword"
            placeholder="搜索用户 ID、账号或昵称…"
            clearable
            style="width: 240px"
            @keyup.enter="handleSearchUsers"
            @clear="handleSearchUsers"
          >
            <template #prefix>
              <Search :size="14" />
            </template>
          </el-input>

          <el-select
            v-model="usersDepartment"
            clearable
            placeholder="筛选院系 / 社群"
            style="width: 175px"
            @change="handleSearchUsers"
          >
            <el-option
              v-for="d in store.departmentList.value"
              :key="d.name"
              :label="`${d.name} (${d.count})`"
              :value="d.name"
            />
          </el-select>

          <el-select
            v-model="usersAnomalyFilter"
            style="width: 175px"
            @change="handleSearchUsers"
          >
            <el-option label="全部节点状态" value="all" />
            <el-option label="真实异常节点 (GT=1)" value="gt_anomaly" />
            <el-option label="算法检出异常 (Pred=1)" value="pred_anomaly" />
            <el-option label="正常用户节点" value="normal" />
          </el-select>

          <el-button type="primary" plain @click="handleSearchUsers">查询</el-button>
          <el-button @click="handleResetUserFilters">
            <RotateCcw :size="13" style="margin-right: 4px" />
            重置
          </el-button>
        </div>

        <el-table
          v-loading="isLoadingUsers"
          :data="usersList"
          stripe
          border
          style="width: 100%"
          empty-text="当前无匹配的用户节点，可先导入预置数据集或新增节点"
        >
          <el-table-column prop="id" label="用户 ID" width="115" fixed="left">
            <template #default="{ row }">
              <span class="mono-id id-cell">{{ row.id }}</span>
            </template>
          </el-table-column>

          <el-table-column prop="nickname" label="昵称 / 账号" min-width="150">
            <template #default="{ row }">
              <div class="user-cell">
                <span class="user-cell-name">{{ row.nickname || row.id }}</span>
                <span class="user-cell-handle">@{{ row.username || row.id }}</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column prop="department" label="所属院系 / 社群" width="135" />

          <el-table-column label="度数 (入 / 出)" width="130" align="right">
            <template #default="{ row }">
              <span class="tabular-nums">
                <strong>{{ row.degree ?? 0 }}</strong>
                <span class="muted-inline"> ({{ row.in_degree ?? 0 }}/{{ row.out_degree ?? 0 }})</span>
              </span>
            </template>
          </el-table-column>

          <el-table-column label="聚类系数" width="100" align="right">
            <template #default="{ row }">
              <span class="tabular-nums">{{ formatDecimal(row.clustering_coef, 4) }}</span>
            </template>
          </el-table-column>

          <el-table-column label="PageRank" width="108" align="right">
            <template #default="{ row }">
              <span class="tabular-nums">{{ formatDecimal(row.pagerank, 5) }}</span>
            </template>
          </el-table-column>

          <el-table-column label="异常标签与得分" width="205">
            <template #default="{ row }">
              <div class="tag-score-cell">
                <span
                  class="wb-badge"
                  :class="
                    row.is_anomaly === 1
                      ? getAnomalyTypeMeta(row.anomaly_type).badgeClass
                      : 'wb-badge--slate'
                  "
                >
                  {{
                    row.is_anomaly === 1
                      ? getAnomalyTypeMeta(row.anomaly_type).label
                      : '正常'
                  }}
                </span>
                <span
                  v-if="row.predicted_anomaly === 1"
                  class="wb-badge wb-badge--crimson"
                >
                  检出 {{ formatDecimal(row.anomaly_score, 3) }}
                </span>
                <span v-else-if="row.anomaly_score" class="muted-inline tabular-nums">
                  {{ formatDecimal(row.anomaly_score, 3) }}
                </span>
              </div>
            </template>
          </el-table-column>

          <el-table-column prop="bio" label="个人简介" min-width="160" show-overflow-tooltip />

          <el-table-column label="操作" width="205" fixed="right" align="center">
            <template #default="{ row }">
              <div class="row-actions">
                <button
                  type="button"
                  class="table-act-btn table-act-btn--brand"
                  title="跳转至图谱画布定位该节点"
                  @click="
                    locateNodeInWorkbench(
                      row.id,
                      row.is_anomaly === 1 || row.predicted_anomaly === 1
                    )
                  "
                >
                  <Crosshair :size="13" />
                  <span>定位</span>
                </button>

                <button
                  type="button"
                  class="table-act-btn"
                  @click="openEditUserModal(row)"
                >
                  <Edit3 :size="13" />
                  <span>编辑</span>
                </button>

                <el-popconfirm
                  :title="`确认删除节点 ${row.nickname || row.id} 及其所有关联边吗？`"
                  confirm-button-text="删除"
                  cancel-button-text="取消"
                  confirm-button-type="danger"
                  width="250"
                  @confirm="handleDeleteUser(row)"
                >
                  <template #reference>
                    <button type="button" class="table-act-btn table-act-btn--danger">
                      <Trash2 :size="13" />
                      <span>删除</span>
                    </button>
                  </template>
                </el-popconfirm>
              </div>
            </template>
          </el-table-column>
        </el-table>

        <div class="pagination-bar">
          <el-pagination
            v-model:current-page="usersPage"
            v-model:page-size="usersPageSize"
            :page-sizes="[10, 15, 25, 50]"
            :total="usersTotal"
            layout="total, sizes, prev, pager, next, jumper"
            @current-change="fetchUsers"
            @size-change="
              usersPage = 1;
              fetchUsers();
            "
          />
        </div>
      </div>

      <!-- TAB 2: Edges CRUD -->
      <div v-else class="crud-body">
        <div class="filter-toolbar">
          <el-input
            v-model="edgesSourceFilter"
            placeholder="按起始用户 ID 筛选 (如 U0001)…"
            clearable
            style="width: 210px"
            @keyup.enter="handleSearchEdges"
            @clear="handleSearchEdges"
          />
          <el-input
            v-model="edgesTargetFilter"
            placeholder="按目标用户 ID 筛选 (如 U0002)…"
            clearable
            style="width: 210px"
            @keyup.enter="handleSearchEdges"
            @clear="handleSearchEdges"
          />
          <el-input
            v-model="edgesKeyword"
            placeholder="关键词模糊检索…"
            clearable
            style="width: 200px"
            @keyup.enter="handleSearchEdges"
            @clear="handleSearchEdges"
          >
            <template #prefix>
              <Search :size="14" />
            </template>
          </el-input>

          <el-button type="primary" plain @click="handleSearchEdges">查询</el-button>
          <el-button @click="handleResetEdgeFilters">
            <RotateCcw :size="13" style="margin-right: 4px" />
            重置
          </el-button>
        </div>

        <el-table
          v-loading="isLoadingEdges"
          :data="edgesList"
          stripe
          border
          style="width: 100%"
          empty-text="暂无匹配的社交关系边记录"
        >
          <el-table-column label="关系标识" min-width="155">
            <template #default="{ row }">
              <span class="mono-id">{{ row.id || `${row.source}->${row.target}` }}</span>
            </template>
          </el-table-column>

          <el-table-column label="起始用户 (Source)" min-width="170">
            <template #default="{ row }">
              <button
                type="button"
                class="node-jump-link"
                @click="locateNodeInWorkbench(row.source)"
              >
                <strong>{{ row.source_nickname || row.source }}</strong>
                <span class="mono-id muted-inline">({{ row.source }})</span>
              </button>
            </template>
          </el-table-column>

          <el-table-column prop="relation_type" label="关系类型" width="130" align="center">
            <template #default="{ row }">
              <span
                class="wb-badge"
                :class="
                  row.relation_type === 'FRIEND' ? 'wb-badge--emerald' : 'wb-badge--brand'
                "
              >
                {{ row.relation_type || 'FOLLOWS' }}
              </span>
            </template>
          </el-table-column>

          <el-table-column label="目标用户 (Target)" min-width="170">
            <template #default="{ row }">
              <button
                type="button"
                class="node-jump-link"
                @click="locateNodeInWorkbench(row.target)"
              >
                <strong>{{ row.target_nickname || row.target }}</strong>
                <span class="mono-id muted-inline">({{ row.target }})</span>
              </button>
            </template>
          </el-table-column>

          <el-table-column prop="weight" label="互动权重" width="110" align="right">
            <template #default="{ row }">
              <span class="tabular-nums">{{ formatDecimal(row.weight ?? 1.0, 2) }}</span>
            </template>
          </el-table-column>

          <el-table-column prop="created_at" label="建立日期" width="135" align="center" />

          <el-table-column label="操作" width="115" fixed="right" align="center">
            <template #default="{ row }">
              <el-popconfirm
                :title="`确认解除 ${row.source} → ${row.target} 的关系吗？`"
                confirm-button-text="删除"
                cancel-button-text="取消"
                confirm-button-type="danger"
                width="230"
                @confirm="handleDeleteEdge(row)"
              >
                <template #reference>
                  <button type="button" class="table-act-btn table-act-btn--danger">
                    <Trash2 :size="13" />
                    <span>解除关系</span>
                  </button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
        </el-table>

        <div class="pagination-bar">
          <el-pagination
            v-model:current-page="edgesPage"
            v-model:page-size="edgesPageSize"
            :page-sizes="[10, 15, 25, 50]"
            :total="edgesTotal"
            layout="total, sizes, prev, pager, next, jumper"
            @current-change="fetchEdges"
            @size-change="
              edgesPage = 1;
              fetchEdges();
            "
          />
        </div>
      </div>
    </section>

    <!-- User Create/Edit Dialog -->
    <UserEditDialog
      v-model="showUserModal"
      :mode="userModalMode"
      :initial-user="editingUser"
      :departments="departmentNames"
      @saved="handleUserSaved"
    />

    <!-- Create Edge Dialog -->
    <el-dialog
      v-model="showEdgeModal"
      title="新增关注 / 好友社交关系"
      width="460px"
      destroy-on-close
    >
      <el-form
        ref="edgeFormRef"
        :model="edgeForm"
        :rules="edgeRules"
        label-width="96px"
        label-position="left"
      >
        <el-form-item label="起始用户" prop="source">
          <el-select
            v-model="edgeForm.source"
            filterable
            allow-create
            default-first-option
            placeholder="搜索或输入起始用户 ID…"
            style="width: 100%"
          >
            <el-option
              v-for="u in store.userOptions.value"
              :key="u.id"
              :label="`${u.nickname || u.id} (${u.id})`"
              :value="u.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="目标用户" prop="target">
          <el-select
            v-model="edgeForm.target"
            filterable
            allow-create
            default-first-option
            placeholder="搜索或输入目标用户 ID…"
            style="width: 100%"
          >
            <el-option
              v-for="u in store.userOptions.value"
              :key="u.id"
              :label="`${u.nickname || u.id} (${u.id})`"
              :value="u.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="关系类型" prop="relation_type">
          <el-radio-group v-model="edgeForm.relation_type">
            <el-radio value="FOLLOWS">单向关注 (FOLLOWS)</el-radio>
            <el-radio value="FRIEND">好友关联 (FRIEND)</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="互动权重" prop="weight">
          <el-input-number
            v-model="edgeForm.weight"
            :min="0.1"
            :max="20"
            :step="0.5"
            :precision="2"
            style="width: 100%"
          />
        </el-form-item>
      </el-form>

      <template #footer>
        <div class="dialog-footer-btns">
          <el-button @click="showEdgeModal = false">取消</el-button>
          <el-button type="primary" :loading="isSavingEdge" @click="handleSubmitEdge">
            建立社交关系
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.data-manage-page {
  width: 100%;
  height: 100%;
  overflow-y: auto;
  padding: 16px 20px 28px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.import-grid {
  display: grid;
  grid-template-columns: 1.05fr 1fr;
  gap: 16px;
}

@media (max-width: 1120px) {
  .import-grid {
    grid-template-columns: 1fr;
  }
}

.import-panel {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.title-icon {
  color: var(--brand-primary);
}

.head-template-links {
  display: flex;
  align-items: center;
  gap: 12px;
}

.text-link-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: transparent;
  color: var(--brand-interactive);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  padding: 2px 4px;
  border-radius: 4px;
}

.text-link-btn:hover {
  background-color: var(--brand-soft);
}

.preset-cards-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.preset-row-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-canvas);
  transition: border-color var(--duration-fast) ease, background-color var(--duration-fast) ease;
}

.preset-row-card--active {
  border-color: var(--brand-border);
  background-color: #F8FBFF;
}

.preset-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.preset-name-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.preset-name {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--text-primary);
}

.preset-id-tag {
  padding: 1px 6px;
  border-radius: 4px;
  background-color: var(--bg-subtle);
  color: var(--text-secondary);
}

.preset-desc {
  margin: 0;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.45;
}

.preset-metrics {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-muted);
}

.preset-metrics strong {
  color: var(--text-primary);
}

.metric-anom strong {
  color: var(--crimson-anomaly);
}

/* CSV File Pickers */
.csv-pickers {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.file-picker-box {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  border: 1px dashed var(--border-strong);
  background-color: var(--bg-canvas);
  cursor: pointer;
  transition: border-color var(--duration-fast) ease, background-color var(--duration-fast) ease;
}

.file-picker-box:hover {
  border-color: var(--brand-interactive);
  background-color: var(--brand-soft);
}

.file-picker-box--picked {
  border-style: solid;
  border-color: var(--emerald-border);
  background-color: var(--emerald-soft);
}

.sr-only-input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.picker-icon {
  color: var(--brand-primary);
  flex-shrink: 0;
}

.picker-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.picker-title {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.picker-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.picked-check {
  color: var(--emerald-tp);
  flex-shrink: 0;
}

.csv-actions-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: auto;
}

.csv-buttons {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* CRUD Panel */
.crud-panel {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.crud-tabs-header {
  padding: 12px 18px;
  border-bottom: 1px solid var(--border-hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.crud-tab-group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background-color: var(--bg-subtle);
  padding: 4px;
  border-radius: var(--radius-md);
}

.crud-tab {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 32px;
  padding: 0 14px;
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, color var(--duration-fast) ease;
}

.crud-tab--active {
  background-color: var(--bg-surface);
  color: var(--brand-primary);
  border-color: var(--border-hairline);
  font-weight: 600;
}

.tab-count {
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  background-color: var(--bg-canvas);
  font-size: 11.5px;
  color: var(--text-secondary);
}

.crud-tab--active .tab-count {
  background-color: var(--brand-soft);
  color: var(--brand-primary);
}

.crud-body {
  padding: 14px 18px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.filter-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.id-cell {
  font-weight: 600;
  color: var(--text-primary);
}

.user-cell {
  display: flex;
  flex-direction: column;
  line-height: 1.3;
}

.user-cell-name {
  font-weight: 600;
  color: var(--text-primary);
}

.user-cell-handle {
  font-size: 11.5px;
  color: var(--text-muted);
}

.muted-inline {
  color: var(--text-muted);
  font-size: 11.5px;
}

.tag-score-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.row-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.table-act-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  height: 26px;
  padding: 0 8px;
  border-radius: 5px;
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-surface);
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition:
    background-color var(--duration-fast) ease,
    color var(--duration-fast) ease,
    border-color var(--duration-fast) ease;
}

.table-act-btn:hover {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

.table-act-btn--brand {
  color: var(--brand-primary);
  border-color: var(--brand-border);
  background-color: var(--brand-soft);
}

.table-act-btn--brand:hover {
  background-color: #DBEAFE;
}

.table-act-btn--danger {
  color: var(--crimson-anomaly);
  border-color: var(--crimson-border);
  background-color: var(--crimson-soft);
}

.table-act-btn--danger:hover {
  background-color: #FEE2E2;
}

.node-jump-link {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  border: none;
  background: transparent;
  color: var(--brand-primary);
  cursor: pointer;
  padding: 0;
  font-size: 13px;
}

.node-jump-link:hover {
  text-decoration: underline;
}

.pagination-bar {
  display: flex;
  justify-content: flex-end;
  padding-top: 4px;
}

.dialog-footer-btns {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
