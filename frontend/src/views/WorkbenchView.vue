<script setup lang="ts">
import {
  ref,
  shallowRef,
  computed,
  watch,
  onMounted,
  onActivated,
  nextTick,
} from 'vue'
import { ElMessage } from 'element-plus'
import {
  SlidersHorizontal,
  Users,
  GitFork,
  Route,
  Radar,
  ArrowRight,
  ArrowLeftRight,
  ChevronLeft,
  ChevronRight,
  X,
  Edit3,
  Crosshair,
  Flag,
  Share2,
  Clock,
  AlertTriangle,
  CheckCircle2,
} from 'lucide-vue-next'
import GraphCanvas, { type GraphLayoutName } from '@/components/GraphCanvas.vue'
import UserEditDialog from '@/components/UserEditDialog.vue'
import { graphApi, queryApi } from '@/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import type {
  CommonFriendItem,
  FriendDirection,
  FriendItem,
  GraphData,
  GraphNode,
  PathNodeBrief,
} from '@/types/api'
import {
  formatDecimal,
  formatInt,
  formatMs,
  formatPercent,
  getAnomalyTypeMeta,
  getAvatarInitial,
  getDepartmentColor,
} from '@/utils/formatters'

defineOptions({ name: 'WorkbenchView' })

const store = useWorkbenchStore()
const canvasRef = ref<InstanceType<typeof GraphCanvas> | null>(null)

// Layout & Left Panel Folding
const isLeftCollapsed = ref(false)
const activeTab = ref<'overview' | 'friends' | 'common' | 'path' | 'nhop'>('overview')

// Canvas & Global Sampling Controls
const graphData = shallowRef<GraphData | null>(null)
const isLoadingGraph = ref(false)
const layoutName = ref<GraphLayoutName>('cose')
const highlightAnomalies = ref(true)

const overviewDepartment = ref('')
const overviewLimit = ref(260)

// Query 1: Friends List
const friendsUserId = ref('')
const friendsDirection = ref<FriendDirection>('all')
const friendsList = shallowRef<FriendItem[]>([])
const friendsElapsedMs = ref<number | null>(null)

// Query 2: Common Friends
const commonUserA = ref('')
const commonUserB = ref('')
const commonFriendsList = shallowRef<CommonFriendItem[]>([])
const commonElapsedMs = ref<number | null>(null)

// Query 3: Shortest Path
const pathUserA = ref('')
const pathUserB = ref('')
const pathDirected = ref(false)
const pathMaxHops = ref(8)
const pathReachable = ref<boolean | null>(null)
const pathHopLength = ref<number | null>(null)
const pathNodesBreadcrumb = shallowRef<PathNodeBrief[]>([])
const pathElapsedMs = ref<number | null>(null)

// Query 4: N-Hop Exploration
const nhopUserId = ref('')
const nhopHops = ref(2)
const nhopLimit = ref(250)
const nhopDistribution = ref<Record<string, number>>({})
const nhopElapsedMs = ref<number | null>(null)

// Selected Node & Right Detail Drawer
const selectedNode = ref<GraphNode | null>(null)
const selectedMutualCount = ref<number | null>(null)
const showEditDialog = ref(false)

// Track last seen graphVersion so KeepAlive knows when to refresh after import/inject/detect
const seenGraphVersion = ref(-1)

const selectableUsers = computed(() => {
  if (store.userOptions.value.length > 0) {
    return store.userOptions.value
  }
  return graphData.value?.nodes ?? []
})

const departmentNames = computed(() =>
  store.departmentList.value.map((d) => d.name)
)

const directionLabelMap: Record<string, string> = {
  all: '全部关联',
  outgoing: '关注',
  incoming: '粉丝',
  mutual: '双向互关',
}

function seedDefaultQueryUsers(nodes: GraphNode[]) {
  if (nodes.length === 0) return
  if (!friendsUserId.value) friendsUserId.value = nodes[0].id
  if (!nhopUserId.value) nhopUserId.value = nodes[0].id
  if (!commonUserA.value) commonUserA.value = nodes[0].id
  if (!commonUserB.value && nodes.length > 1) {
    commonUserB.value = nodes[Math.min(4, nodes.length - 1)].id
  }
  if (!pathUserA.value) pathUserA.value = nodes[0].id
  if (!pathUserB.value && nodes.length > 1) {
    pathUserB.value = nodes[Math.min(8, nodes.length - 1)].id
  }
}

async function loadOverviewSubgraph() {
  isLoadingGraph.value = true
  activeTab.value = 'overview'
  try {
    const res = await graphApi.getSubgraph({
      limit: overviewLimit.value,
      department: overviewDepartment.value || '',
      prioritize_anomalies: true,
    })
    graphData.value = res
    seedDefaultQueryUsers(res.nodes)

    // Keep selectedNode attributes fresh if it remains in view
    if (selectedNode.value) {
      const updated = res.nodes.find((n) => n.id === selectedNode.value?.id)
      if (updated) selectedNode.value = updated
    }
  } catch {
    // Error handled by axios interceptor
  } finally {
    isLoadingGraph.value = false
  }
}

async function executeFriendsQuery() {
  if (!friendsUserId.value) {
    ElMessage.warning('请先选择目标查询用户')
    return
  }
  isLoadingGraph.value = true
  try {
    const res = await queryApi.getFriends({
      user_id: friendsUserId.value,
      direction: friendsDirection.value,
    })
    graphData.value = res.graph
    friendsList.value = res.friends || []
    friendsElapsedMs.value = res.graph.meta?.query_time_ms ?? 0
    const center = res.graph.nodes.find((n) => n.id === friendsUserId.value)
    if (center) handleSelectNode(center)
  } finally {
    isLoadingGraph.value = false
  }
}

function swapCommonUsers() {
  const tmp = commonUserA.value
  commonUserA.value = commonUserB.value
  commonUserB.value = tmp
}

async function executeCommonFriendsQuery() {
  if (!commonUserA.value || !commonUserB.value) {
    ElMessage.warning('请选择用户 A 与用户 B')
    return
  }
  if (commonUserA.value === commonUserB.value) {
    ElMessage.warning('请选择两个不同的用户以分析共同好友')
    return
  }
  isLoadingGraph.value = true
  try {
    const res = await queryApi.getCommonFriends({
      user_a: commonUserA.value,
      user_b: commonUserB.value,
    })
    graphData.value = res.graph
    commonFriendsList.value = res.common_friends || []
    commonElapsedMs.value = res.graph.meta?.query_time_ms ?? 0
  } finally {
    isLoadingGraph.value = false
  }
}

function swapPathUsers() {
  const tmp = pathUserA.value
  pathUserA.value = pathUserB.value
  pathUserB.value = tmp
}

async function executeShortestPathQuery() {
  if (!pathUserA.value || !pathUserB.value) {
    ElMessage.warning('请选择起点用户与终点用户')
    return
  }
  if (pathUserA.value === pathUserB.value) {
    ElMessage.warning('起点与终点不能为同一用户')
    return
  }
  isLoadingGraph.value = true
  try {
    const res = await queryApi.getShortestPath({
      user_a: pathUserA.value,
      user_b: pathUserB.value,
      max_hops: pathMaxHops.value,
      directed: pathDirected.value,
    })
    graphData.value = res.graph
    pathReachable.value = res.reachable
    pathHopLength.value = res.hop_length
    pathNodesBreadcrumb.value = res.path_nodes || []
    pathElapsedMs.value = res.graph.meta?.query_time_ms ?? 0
  } finally {
    isLoadingGraph.value = false
  }
}

async function executeNHopQuery() {
  if (!nhopUserId.value) {
    ElMessage.warning('请选择探索中心用户')
    return
  }
  isLoadingGraph.value = true
  try {
    const res = await queryApi.getNHop({
      user_id: nhopUserId.value,
      hops: nhopHops.value,
      limit: nhopLimit.value,
    })
    graphData.value = res.graph
    nhopDistribution.value = res.hop_distribution || {}
    nhopElapsedMs.value = res.graph.meta?.query_time_ms ?? 0
    const center = res.graph.nodes.find((n) => n.id === nhopUserId.value)
    if (center) handleSelectNode(center)
  } finally {
    isLoadingGraph.value = false
  }
}

async function handleSelectNode(node: GraphNode | null) {
  selectedNode.value = node
  selectedMutualCount.value = null
  if (!node) return
  try {
    const detail = await graphApi.getUserDetail(node.id)
    if (selectedNode.value?.id === node.id) {
      selectedNode.value = { ...node, ...detail.user }
      selectedMutualCount.value = detail.mutual_count
    }
  } catch {
    // Keep canvas node snapshot if detail endpoint fails
  }
}

function flyToCanvasNode(userId: string) {
  canvasRef.value?.focusNode(userId, 1.65)
}

// Right Panel Quick Actions
function setAsQueryStart(node: GraphNode) {
  commonUserA.value = node.id
  pathUserA.value = node.id
  if (activeTab.value !== 'common' && activeTab.value !== 'path') {
    activeTab.value = 'path'
  }
  isLeftCollapsed.value = false
  ElMessage.success(`已将 ${node.nickname || node.id} 设为查询起点`)
}

function setAsQueryEnd(node: GraphNode) {
  commonUserB.value = node.id
  pathUserB.value = node.id
  if (activeTab.value !== 'common' && activeTab.value !== 'path') {
    activeTab.value = 'path'
  }
  isLeftCollapsed.value = false
  ElMessage.success(`已将 ${node.nickname || node.id} 设为查询终点`)
}

function quickQuery1HopFriends(node: GraphNode) {
  activeTab.value = 'friends'
  friendsUserId.value = node.id
  friendsDirection.value = 'all'
  isLeftCollapsed.value = false
  executeFriendsQuery()
}

function quickQuery2HopNetwork(node: GraphNode) {
  activeTab.value = 'nhop'
  nhopUserId.value = node.id
  nhopHops.value = 2
  isLeftCollapsed.value = false
  executeNHopQuery()
}

async function handleUserEdited(updatedUser: GraphNode) {
  selectedNode.value = { ...selectedNode.value, ...updatedUser }
  await Promise.all([store.refreshSystemOverview(true), store.refreshUserOptions()])
  if (activeTab.value === 'overview') {
    await loadOverviewSubgraph()
  } else if (graphData.value) {
    const nextNodes = graphData.value.nodes.map((n) =>
      n.id === updatedUser.id ? { ...n, ...updatedUser } : n
    )
    graphData.value = { ...graphData.value, nodes: nextNodes }
  }
}

async function handleLoadDefaultPreset() {
  const defaultId = store.presets.value[0]?.id || 'campus_social'
  await store.loadPresetById(defaultId, true)
}

// Cross-View Focus Consumer (Anomaly Leaderboard / Data Table -> Graph Smooth Fly-To)
async function consumePendingFocus() {
  const req = store.pendingFocusNode.value
  if (!req) return
  store.clearFocusRequest()

  if (req.enableAnomalyHighlight) {
    highlightAnomalies.value = true
  }

  // Ensure the requested node is present on canvas
  const existsInCurrent = graphData.value?.nodes.some((n) => n.id === req.userId)
  if (!existsInCurrent) {
    isLoadingGraph.value = true
    try {
      const sub = await graphApi.getSubgraph({
        limit: Math.max(overviewLimit.value, 350),
        department: '',
        prioritize_anomalies: true,
      })
      if (sub.nodes.some((n) => n.id === req.userId)) {
        activeTab.value = 'overview'
        overviewDepartment.value = ''
        graphData.value = sub
      } else {
        // Fallback: load 1-hop ego subgraph around target node so 100% guaranteed visible
        const ego = await queryApi.getNHop({
          user_id: req.userId,
          hops: 1,
          limit: 180,
        })
        activeTab.value = 'nhop'
        nhopUserId.value = req.userId
        nhopHops.value = 1
        graphData.value = ego.graph
        nhopDistribution.value = ego.hop_distribution || {}
      }
    } finally {
      isLoadingGraph.value = false
    }
  }

  await nextTick()
  setTimeout(() => {
    const ok = canvasRef.value?.focusNode(req.userId, 1.7)
    if (ok) {
      ElMessage.success({
        message: `已在图谱定位并高亮目标节点 ${req.userId}`,
        duration: 2400,
      })
    }
  }, 80)
}

watch(
  () => store.graphVersion.value,
  async (ver) => {
    if (ver !== seenGraphVersion.value) {
      seenGraphVersion.value = ver
      if (!store.pendingFocusNode.value) {
        await loadOverviewSubgraph()
      }
    }
  }
)

watch(
  () => store.pendingFocusNode.value,
  (req) => {
    if (req) consumePendingFocus()
  }
)

onMounted(async () => {
  seenGraphVersion.value = store.graphVersion.value
  await loadOverviewSubgraph()
  if (store.pendingFocusNode.value) {
    await consumePendingFocus()
  }
})

onActivated(async () => {
  if (store.pendingFocusNode.value) {
    await consumePendingFocus()
  } else if (store.graphVersion.value !== seenGraphVersion.value) {
    seenGraphVersion.value = store.graphVersion.value
    await loadOverviewSubgraph()
  }
})

const selectedAnomalyScorePct = computed(() => {
  if (!selectedNode.value) return 0
  return Math.min(100, Math.max(0, Math.round((selectedNode.value.anomaly_score || 0) * 100)))
})
</script>

<template>
  <div class="workbench-layout">
    <!-- Left Folding Query & Visual Control Panel -->
    <aside
      class="query-sidebar"
      :class="{ 'query-sidebar--collapsed': isLeftCollapsed }"
      aria-label="图谱查询与渲染控制台"
    >
      <div v-show="!isLeftCollapsed" class="query-sidebar-inner">
        <!-- Mode Switcher Tabs -->
        <div class="query-mode-tabs" role="tablist" aria-label="图查询功能切换">
          <button
            type="button"
            role="tab"
            class="mode-tab-btn"
            :class="{ 'mode-tab-btn--active': activeTab === 'overview' }"
            :aria-selected="activeTab === 'overview'"
            @click="activeTab = 'overview'"
          >
            <SlidersHorizontal :size="14" :stroke-width="1.85" />
            <span>全图概览</span>
          </button>
          <button
            type="button"
            role="tab"
            class="mode-tab-btn"
            :class="{ 'mode-tab-btn--active': activeTab === 'friends' }"
            :aria-selected="activeTab === 'friends'"
            @click="activeTab = 'friends'"
          >
            <Users :size="14" :stroke-width="1.85" />
            <span>好友查询</span>
          </button>
          <button
            type="button"
            role="tab"
            class="mode-tab-btn"
            :class="{ 'mode-tab-btn--active': activeTab === 'common' }"
            :aria-selected="activeTab === 'common'"
            @click="activeTab = 'common'"
          >
            <GitFork :size="14" :stroke-width="1.85" />
            <span>共同好友</span>
          </button>
          <button
            type="button"
            role="tab"
            class="mode-tab-btn"
            :class="{ 'mode-tab-btn--active': activeTab === 'path' }"
            :aria-selected="activeTab === 'path'"
            @click="activeTab = 'path'"
          >
            <Route :size="14" :stroke-width="1.85" />
            <span>最短路径</span>
          </button>
          <button
            type="button"
            role="tab"
            class="mode-tab-btn"
            :class="{ 'mode-tab-btn--active': activeTab === 'nhop' }"
            :aria-selected="activeTab === 'nhop'"
            @click="activeTab = 'nhop'"
          >
            <Radar :size="14" :stroke-width="1.85" />
            <span>N 跳探索</span>
          </button>
        </div>

        <!-- Global Visual Display Controls (Always Accessible) -->
        <section class="control-block">
          <div class="control-row-between">
            <span class="control-label">拓扑布局算法</span>
            <el-select v-model="layoutName" size="small" style="width: 148px">
              <el-option label="力导向布局 (CoSE)" value="cose" />
              <el-option label="度数同心圆布局" value="concentric" />
              <el-option label="环形拓扑布局" value="circle" />
              <el-option label="广度层级布局" value="breadthfirst" />
            </el-select>
          </div>

          <div class="control-row-between">
            <span class="control-label">全局高亮异常节点</span>
            <el-switch
              v-model="highlightAnomalies"
              active-color="#DC2626"
              aria-label="高亮异常节点开关"
            />
          </div>
        </section>

        <!-- TAB 0: Global Subgraph Overview -->
        <section v-if="activeTab === 'overview'" class="query-pane">
          <h3 class="pane-heading">全图概览采样控制</h3>
          <p class="pane-hint">
            按社群筛选或调节采样规模，优先保留异常节点及关键枢纽边。
          </p>

          <div class="field-group">
            <label class="field-label">所属院系 / 社群筛选</label>
            <el-select
              v-model="overviewDepartment"
              clearable
              placeholder="全部院系与社群"
              style="width: 100%"
            >
              <el-option label="全部院系与社群" value="" />
              <el-option
                v-for="dept in store.departmentList.value"
                :key="dept.name"
                :label="`${dept.name} (${dept.count})`"
                :value="dept.name"
              />
            </el-select>
          </div>

          <div class="field-group">
            <div class="field-label-row">
              <label class="field-label">渲染节点上限</label>
              <span class="field-val tabular-nums">{{ overviewLimit }} 节点</span>
            </div>
            <el-slider
              v-model="overviewLimit"
              :min="100"
              :max="600"
              :step="20"
              :show-tooltip="false"
            />
          </div>

          <el-button
            type="primary"
            style="width: 100%"
            :loading="isLoadingGraph"
            @click="loadOverviewSubgraph"
          >
            加载全图采样视图
          </el-button>

          <!-- Community Distribution Summary List -->
          <div v-if="store.departmentList.value.length > 0" class="result-section">
            <div class="result-header">
              <span>院系社群节点分布</span>
              <span class="tabular-nums">{{ store.departmentList.value.length }} 个分组</span>
            </div>
            <div class="dept-bars">
              <button
                v-for="dept in store.departmentList.value"
                :key="dept.name"
                type="button"
                class="dept-bar-item"
                :class="{ 'dept-bar-item--active': overviewDepartment === dept.name }"
                @click="
                  overviewDepartment = overviewDepartment === dept.name ? '' : dept.name;
                  loadOverviewSubgraph();
                "
              >
                <span class="dept-bar-left">
                  <i
                    class="dept-color-swatch"
                    :style="{ backgroundColor: getDepartmentColor(dept.name) }"
                  />
                  <span class="dept-name">{{ dept.name }}</span>
                </span>
                <span class="dept-count tabular-nums">{{ dept.count }}</span>
              </button>
            </div>
          </div>
        </section>

        <!-- TAB 1: Friends List Query -->
        <section v-else-if="activeTab === 'friends'" class="query-pane">
          <h3 class="pane-heading">好友与关注关系查询</h3>
          <p class="pane-hint">检索目标用户的一度关注、粉丝或双向互关好友网络。</p>

          <div class="field-group">
            <label class="field-label">目标用户</label>
            <el-select
              v-model="friendsUserId"
              filterable
              placeholder="搜索用户昵称或 ID…"
              style="width: 100%"
            >
              <el-option
                v-for="u in selectableUsers"
                :key="u.id"
                :label="`${u.nickname || u.id} (${u.id})`"
                :value="u.id"
              />
            </el-select>
          </div>

          <div class="field-group">
            <label class="field-label">关系方向过滤</label>
            <div class="seg-grid-4">
              <button
                v-for="dir in (['all', 'outgoing', 'incoming', 'mutual'] as FriendDirection[])"
                :key="dir"
                type="button"
                class="seg-btn"
                :class="{ 'seg-btn--active': friendsDirection === dir }"
                @click="friendsDirection = dir"
              >
                {{ directionLabelMap[dir] }}
              </button>
            </div>
          </div>

          <el-button
            type="primary"
            style="width: 100%"
            :loading="isLoadingGraph"
            @click="executeFriendsQuery"
          >
            执行好友列表查询
          </el-button>

          <div v-if="friendsElapsedMs !== null" class="result-section">
            <div class="result-header">
              <span>共匹配 {{ friendsList.length }} 名关联用户</span>
              <span class="latency-pill tabular-nums">
                <Clock :size="12" />
                {{ formatMs(friendsElapsedMs) }}
              </span>
            </div>

            <div v-if="friendsList.length > 0" class="mini-result-list">
              <button
                v-for="f in friendsList"
                :key="f.id"
                type="button"
                class="mini-user-row"
                @click="flyToCanvasNode(f.id)"
              >
                <div class="mini-user-main">
                  <span class="mini-user-name">{{ f.nickname || f.id }}</span>
                  <span class="mini-user-sub mono-id">{{ f.id }} · {{ f.department }}</span>
                </div>
                <div class="mini-user-right">
                  <span
                    class="wb-badge"
                    :class="
                      f.direction === 'mutual' ? 'wb-badge--emerald' : 'wb-badge--slate'
                    "
                  >
                    {{ directionLabelMap[f.direction] || f.direction }}
                  </span>
                </div>
              </button>
            </div>
            <div v-else class="empty-inline">该方向下暂无关联好友记录</div>
          </div>
        </section>

        <!-- TAB 2: Common Friends Query -->
        <section v-else-if="activeTab === 'common'" class="query-pane">
          <h3 class="pane-heading">两用户共同好友查询</h3>
          <p class="pane-hint">提取并高亮连接用户 A 与用户 B 的全部中间桥梁好友。</p>

          <div class="field-group">
            <label class="field-label">用户 A</label>
            <el-select
              v-model="commonUserA"
              filterable
              placeholder="搜索选择用户 A…"
              style="width: 100%"
            >
              <el-option
                v-for="u in selectableUsers"
                :key="u.id"
                :label="`${u.nickname || u.id} (${u.id})`"
                :value="u.id"
              />
            </el-select>
          </div>

          <div class="swap-divider">
            <button
              type="button"
              class="swap-btn"
              title="交换用户 A 与用户 B"
              @click="swapCommonUsers"
            >
              <ArrowLeftRight :size="13" :stroke-width="1.9" />
              <span>交换 A / B</span>
            </button>
          </div>

          <div class="field-group">
            <label class="field-label">用户 B</label>
            <el-select
              v-model="commonUserB"
              filterable
              placeholder="搜索选择用户 B…"
              style="width: 100%"
            >
              <el-option
                v-for="u in selectableUsers"
                :key="u.id"
                :label="`${u.nickname || u.id} (${u.id})`"
                :value="u.id"
              />
            </el-select>
          </div>

          <el-button
            type="primary"
            style="width: 100%"
            :loading="isLoadingGraph"
            @click="executeCommonFriendsQuery"
          >
            检索共同好友桥梁
          </el-button>

          <div v-if="commonElapsedMs !== null" class="result-section">
            <div class="result-header">
              <span>共同好友 {{ commonFriendsList.length }} 人</span>
              <span class="latency-pill tabular-nums">
                <Clock :size="12" />
                {{ formatMs(commonElapsedMs) }}
              </span>
            </div>

            <div v-if="commonFriendsList.length > 0" class="mini-result-list">
              <button
                v-for="cf in commonFriendsList"
                :key="cf.id"
                type="button"
                class="mini-user-row"
                @click="flyToCanvasNode(cf.id)"
              >
                <div class="mini-user-main">
                  <span class="mini-user-name">{{ cf.nickname || cf.id }}</span>
                  <span class="mini-user-sub mono-id">{{ cf.id }} · {{ cf.department }}</span>
                </div>
                <span class="wb-badge wb-badge--amber tabular-nums">度 {{ cf.degree }}</span>
              </button>
            </div>
            <div v-else class="empty-inline">两人之间暂无直接共同好友</div>
          </div>
        </section>

        <!-- TAB 3: Shortest Path Query -->
        <section v-else-if="activeTab === 'path'" class="query-pane">
          <h3 class="pane-heading">两用户最短传导路径</h3>
          <p class="pane-hint">基于图广度优先搜索计算社交网络六度分隔最短链路。</p>

          <div class="field-group">
            <label class="field-label">起点用户 (Start)</label>
            <el-select
              v-model="pathUserA"
              filterable
              placeholder="搜索起点用户…"
              style="width: 100%"
            >
              <el-option
                v-for="u in selectableUsers"
                :key="u.id"
                :label="`${u.nickname || u.id} (${u.id})`"
                :value="u.id"
              />
            </el-select>
          </div>

          <div class="swap-divider">
            <button
              type="button"
              class="swap-btn"
              title="交换起点与终点"
              @click="swapPathUsers"
            >
              <ArrowLeftRight :size="13" :stroke-width="1.9" />
              <span>反转起止点</span>
            </button>
          </div>

          <div class="field-group">
            <label class="field-label">终点用户 (Target)</label>
            <el-select
              v-model="pathUserB"
              filterable
              placeholder="搜索终点用户…"
              style="width: 100%"
            >
              <el-option
                v-for="u in selectableUsers"
                :key="u.id"
                :label="`${u.nickname || u.id} (${u.id})`"
                :value="u.id"
              />
            </el-select>
          </div>

          <div class="control-row-between" style="margin-bottom: 12px">
            <span class="field-label" style="margin: 0">严格按有向关注方向</span>
            <el-switch v-model="pathDirected" />
          </div>

          <el-button
            type="primary"
            style="width: 100%"
            :loading="isLoadingGraph"
            @click="executeShortestPathQuery"
          >
            搜索最短社交路径
          </el-button>

          <div v-if="pathElapsedMs !== null" class="result-section">
            <div class="result-header">
              <span v-if="pathReachable" class="wb-badge wb-badge--amber tabular-nums">
                最短距离 {{ pathHopLength }} 跳可达
              </span>
              <span v-else class="wb-badge wb-badge--crimson">路径不可达</span>
              <span class="latency-pill tabular-nums">
                <Clock :size="12" />
                {{ formatMs(pathElapsedMs) }}
              </span>
            </div>

            <div
              v-if="pathReachable && pathNodesBreadcrumb.length > 0"
              class="path-breadcrumb-card"
            >
              <div class="breadcrumb-caption">最短传导链路（点击节点聚焦）：</div>
              <div class="breadcrumb-chain">
                <template v-for="(pn, idx) in pathNodesBreadcrumb" :key="pn.id">
                  <button
                    type="button"
                    class="path-step-chip"
                    :class="{
                      'path-step-chip--endpoint':
                        idx === 0 || idx === pathNodesBreadcrumb.length - 1,
                    }"
                    @click="flyToCanvasNode(pn.id)"
                  >
                    <span>{{ pn.nickname || pn.id }}</span>
                  </button>
                  <ArrowRight
                    v-if="idx < pathNodesBreadcrumb.length - 1"
                    :size="13"
                    class="path-arrow"
                  />
                </template>
              </div>
            </div>
            <div v-else class="empty-inline">
              在最大 {{ pathMaxHops }} 跳范围内未找到连通链路，可尝试切换为无向图搜索。
            </div>
          </div>
        </section>

        <!-- TAB 4: N-Hop Neighborhood Exploration -->
        <section v-else-if="activeTab === 'nhop'" class="query-pane">
          <h3 class="pane-heading">N 跳社交圈扩散探索</h3>
          <p class="pane-hint">以目标节点为圆心，按跳数层级着色展示多阶邻居传播范围。</p>

          <div class="field-group">
            <label class="field-label">中心种子用户</label>
            <el-select
              v-model="nhopUserId"
              filterable
              placeholder="搜索中心用户…"
              style="width: 100%"
            >
              <el-option
                v-for="u in selectableUsers"
                :key="u.id"
                :label="`${u.nickname || u.id} (${u.id})`"
                :value="u.id"
              />
            </el-select>
          </div>

          <div class="field-group">
            <div class="field-label-row">
              <label class="field-label">扩展跳数 (Hops)</label>
              <span class="field-val tabular-nums">{{ nhopHops }} 跳邻居</span>
            </div>
            <el-slider
              v-model="nhopHops"
              :min="1"
              :max="4"
              :step="1"
              show-stops
              :marks="{ 1: '1跳', 2: '2跳', 3: '3跳', 4: '4跳' }"
            />
          </div>

          <div class="field-group" style="margin-top: 22px">
            <div class="field-label-row">
              <label class="field-label">采样节点上限</label>
              <span class="field-val tabular-nums">{{ nhopLimit }}</span>
            </div>
            <el-slider
              v-model="nhopLimit"
              :min="80"
              :max="500"
              :step="20"
              :show-tooltip="false"
            />
          </div>

          <el-button
            type="primary"
            style="width: 100%"
            :loading="isLoadingGraph"
            @click="executeNHopQuery"
          >
            探索 {{ nhopHops }} 跳社交网络
          </el-button>

          <div v-if="nhopElapsedMs !== null" class="result-section">
            <div class="result-header">
              <span>分层节点统计</span>
              <span class="latency-pill tabular-nums">
                <Clock :size="12" />
                {{ formatMs(nhopElapsedMs) }}
              </span>
            </div>

            <div class="hop-dist-grid">
              <div
                v-for="(cnt, hopKey) in nhopDistribution"
                :key="hopKey"
                class="hop-dist-card"
              >
                <span class="hop-dist-label">第 {{ hopKey }} 跳圈层</span>
                <strong class="hop-dist-val tabular-nums">{{ cnt }} 人</strong>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- Fold/Expand Handle Button -->
      <button
        type="button"
        class="sidebar-fold-handle"
        :aria-label="isLeftCollapsed ? '展开查询控制面板' : '折叠查询控制面板'"
        @click="isLeftCollapsed = !isLeftCollapsed"
      >
        <ChevronRight v-if="isLeftCollapsed" :size="15" />
        <ChevronLeft v-else :size="15" />
      </button>
    </aside>

    <!-- Center Cytoscape Graph Canvas -->
    <section class="canvas-stage" aria-label="交互式社交网络图谱画布">
      <GraphCanvas
        ref="canvasRef"
        v-model:layout-name="layoutName"
        :graph-data="graphData"
        :loading="isLoadingGraph"
        :highlight-anomalies="highlightAnomalies"
        :selected-node-id="selectedNode?.id ?? null"
        :is-empty-db="store.isEmptyDatabase.value"
        :loading-preset="store.isLoadingPreset.value"
        :query-mode="activeTab"
        @select-node="handleSelectNode"
        @load-default-preset="handleLoadDefaultPreset"
        @reload-overview="
          overviewDepartment = '';
          loadOverviewSubgraph();
        "
      />
    </section>

    <!-- Right Node Attribute & 6D Structural Feature Inspector Panel -->
    <transition name="inspector-slide">
      <aside
        v-if="selectedNode"
        class="node-inspector"
        aria-label="选中节点属性与拓扑结构详情面板"
      >
        <div class="inspector-header">
          <div class="inspector-user-head">
            <div
              class="avatar-badge"
              :style="{
                backgroundColor:
                  selectedNode.predicted_anomaly === 1 || selectedNode.is_anomaly === 1
                    ? '#DC2626'
                    : getDepartmentColor(selectedNode.department),
              }"
            >
              {{ getAvatarInitial(selectedNode.nickname, selectedNode.id) }}
            </div>
            <div class="user-head-meta">
              <div class="user-head-name-row">
                <h3 class="user-head-name">{{ selectedNode.nickname || selectedNode.id }}</h3>
                <span class="mono-id user-id-chip">{{ selectedNode.id }}</span>
              </div>
              <div class="user-head-sub">
                <span>@{{ selectedNode.username || selectedNode.id }}</span>
                <span>·</span>
                <span>{{ selectedNode.department || '未分组' }}</span>
              </div>
            </div>
          </div>

          <button
            type="button"
            class="close-inspector-btn"
            aria-label="关闭节点详情面板"
            @click="selectedNode = null"
          >
            <X :size="16" :stroke-width="1.85" />
          </button>
        </div>

        <div class="inspector-scroll">
          <!-- Bio & Account Metadata -->
          <div class="inspector-block">
            <p class="user-bio">
              {{ selectedNode.bio || '该用户暂未填写个人简介。' }}
            </p>
            <div class="account-stats-strip tabular-nums">
              <div class="acc-stat">
                <span class="acc-stat-label">注册天数</span>
                <strong class="acc-stat-val">{{ formatInt(selectedNode.account_age_days) }} 天</strong>
              </div>
              <div class="acc-stat">
                <span class="acc-stat-label">发帖动态</span>
                <strong class="acc-stat-val">{{ formatInt(selectedNode.post_count) }} 条</strong>
              </div>
              <div class="acc-stat">
                <span class="acc-stat-label">双向互关</span>
                <strong class="acc-stat-val">
                  {{
                    selectedMutualCount !== null
                      ? `${selectedMutualCount} 人`
                      : formatPercent(selectedNode.reciprocity)
                  }}
                </strong>
              </div>
            </div>
          </div>

          <!-- Anomaly Status & Anomaly Score Progress Bar -->
          <div class="inspector-block">
            <div class="block-title-row">
              <span class="block-title">异常状态与风险评分</span>
              <div class="anomaly-badges">
                <span
                  v-if="selectedNode.predicted_anomaly === 1"
                  class="wb-badge wb-badge--crimson"
                >
                  <AlertTriangle :size="12" />
                  算法检出异常
                </span>
                <span
                  class="wb-badge"
                  :class="getAnomalyTypeMeta(selectedNode.anomaly_type).badgeClass"
                >
                  <CheckCircle2 v-if="selectedNode.is_anomaly === 0" :size="12" />
                  {{
                    selectedNode.is_anomaly === 1
                      ? `真实: ${getAnomalyTypeMeta(selectedNode.anomaly_type).label}`
                      : '真实标签: 正常'
                  }}
                </span>
              </div>
            </div>

            <div class="score-meter-card">
              <div class="score-meter-top tabular-nums">
                <span class="score-meter-label">归一化异常得分 (Anomaly Score)</span>
                <strong
                  class="score-meter-num"
                  :class="{
                    'score-meter-num--high': (selectedNode.anomaly_score || 0) >= 0.6,
                  }"
                >
                  {{ formatDecimal(selectedNode.anomaly_score, 4) }}
                </strong>
              </div>
              <div class="score-track">
                <div
                  class="score-fill"
                  :class="{
                    'score-fill--danger': (selectedNode.anomaly_score || 0) >= 0.6,
                    'score-fill--warn':
                      (selectedNode.anomaly_score || 0) >= 0.35 &&
                      (selectedNode.anomaly_score || 0) < 0.6,
                  }"
                  :style="{ width: `${selectedAnomalyScorePct}%` }"
                />
              </div>
            </div>
          </div>

          <!-- 6-Dimensional Graph Topological Structural Features Grid -->
          <div class="inspector-block">
            <div class="block-title-row">
              <span class="block-title">6 维图拓扑结构特征</span>
              <span class="block-sub">Graph Structural Features</span>
            </div>

            <div class="feature-grid-6d tabular-nums">
              <div class="feat-cell">
                <span class="feat-name">节点总度数</span>
                <strong class="feat-val">{{ formatInt(selectedNode.degree) }}</strong>
                <span class="feat-hint">关联边总数</span>
              </div>

              <div class="feat-cell">
                <span class="feat-name">入度 / 出度</span>
                <strong class="feat-val">
                  {{ formatInt(selectedNode.in_degree) }} / {{ formatInt(selectedNode.out_degree) }}
                </strong>
                <span class="feat-hint">
                  出/入比 {{ formatDecimal(selectedNode.in_out_ratio, 2) }}
                </span>
              </div>

              <div class="feat-cell">
                <span class="feat-name">局部聚类系数</span>
                <strong class="feat-val">
                  {{ formatDecimal(selectedNode.clustering_coef, 4) }}
                </strong>
                <span class="feat-hint">邻居闭环紧密度</span>
              </div>

              <div class="feat-cell">
                <span class="feat-name">PageRank</span>
                <strong class="feat-val">
                  {{ formatDecimal(selectedNode.pagerank, 5) }}
                </strong>
                <span class="feat-hint">全局拓扑权威度</span>
              </div>

              <div class="feat-cell">
                <span class="feat-name">邻居平均度</span>
                <strong class="feat-val">
                  {{ formatDecimal(selectedNode.avg_neighbor_degree, 2) }}
                </strong>
                <span class="feat-hint">一阶邻域活跃度</span>
              </div>

              <div class="feat-cell">
                <span class="feat-name">双向互关率</span>
                <strong class="feat-val">
                  {{ formatPercent(selectedNode.reciprocity, 1) }}
                </strong>
                <span class="feat-hint">
                  原始值 {{ formatDecimal(selectedNode.reciprocity, 3) }}
                </span>
              </div>
            </div>
          </div>

          <!-- Quick Graph Exploration & Edit Actions -->
          <div class="inspector-block">
            <div class="block-title-row">
              <span class="block-title">图查询与管理快捷操作</span>
            </div>

            <div class="quick-actions-grid">
              <button
                type="button"
                class="quick-act-btn"
                @click="setAsQueryStart(selectedNode)"
              >
                <Crosshair :size="14" :stroke-width="1.85" />
                <span>设查询起点</span>
              </button>

              <button
                type="button"
                class="quick-act-btn"
                @click="setAsQueryEnd(selectedNode)"
              >
                <Flag :size="14" :stroke-width="1.85" />
                <span>设查询终点</span>
              </button>

              <button
                type="button"
                class="quick-act-btn"
                @click="quickQuery1HopFriends(selectedNode)"
              >
                <Users :size="14" :stroke-width="1.85" />
                <span>查一度好友</span>
              </button>

              <button
                type="button"
                class="quick-act-btn"
                @click="quickQuery2HopNetwork(selectedNode)"
              >
                <Share2 :size="14" :stroke-width="1.85" />
                <span>查 2 跳网络</span>
              </button>

              <button
                type="button"
                class="quick-act-btn quick-act-btn--full"
                @click="showEditDialog = true"
              >
                <Edit3 :size="14" :stroke-width="1.85" />
                <span>编辑节点属性</span>
              </button>
            </div>
          </div>
        </div>
      </aside>
    </transition>

    <!-- Reusable Node Edit Dialog -->
    <UserEditDialog
      v-model="showEditDialog"
      mode="edit"
      :initial-user="selectedNode"
      :departments="departmentNames"
      @saved="handleUserEdited"
    />
  </div>
</template>

<style scoped>
.workbench-layout {
  display: flex;
  width: 100%;
  height: 100%;
  overflow: hidden;
  position: relative;
}

/* Left Query Control Panel */
.query-sidebar {
  position: relative;
  width: 292px;
  flex-shrink: 0;
  height: 100%;
  background-color: var(--bg-surface);
  border-right: 1px solid var(--border-hairline);
  transition: width 180ms var(--ease-out-expo);
  z-index: 14;
}

.query-sidebar--collapsed {
  width: 0;
  border-right: none;
}

.query-sidebar-inner {
  width: 292px;
  height: 100%;
  overflow-y: auto;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sidebar-fold-handle {
  position: absolute;
  top: 50%;
  right: -18px;
  transform: translateY(-50%);
  width: 18px;
  height: 48px;
  border-radius: 0 6px 6px 0;
  border: 1px solid var(--border-hairline);
  border-left: none;
  background-color: var(--bg-surface);
  color: var(--text-muted);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 16;
  transition: background-color var(--duration-fast) ease, color var(--duration-fast) ease;
}

.sidebar-fold-handle:hover {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

/* Mode Switcher */
.query-mode-tabs {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 4px;
  background-color: var(--bg-subtle);
  padding: 4px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
}

.mode-tab-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  padding: 6px 2px;
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--duration-fast) ease,
    color var(--duration-fast) ease,
    border-color var(--duration-fast) ease;
}

.mode-tab-btn:hover {
  color: var(--text-primary);
}

.mode-tab-btn--active {
  background-color: var(--bg-surface);
  color: var(--brand-primary);
  border-color: var(--border-hairline);
  font-weight: 600;
}

.control-block {
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.control-row-between {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.control-label {
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-secondary);
}

.query-pane {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.pane-heading {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
}

.pane-hint {
  margin: -6px 0 0;
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.45;
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.field-label {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-secondary);
}

.field-val {
  font-size: 12px;
  font-weight: 600;
  color: var(--brand-primary);
}

.seg-grid-4 {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 6px;
}

.seg-btn {
  height: 30px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-surface);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--duration-fast) ease,
    color var(--duration-fast) ease,
    border-color var(--duration-fast) ease;
}

.seg-btn:hover {
  background-color: var(--bg-subtle);
}

.seg-btn--active {
  background-color: var(--brand-soft);
  color: var(--brand-primary);
  border-color: var(--brand-border);
  font-weight: 600;
}

.swap-divider {
  display: flex;
  justify-content: center;
  margin: -4px 0;
}

.swap-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-canvas);
  color: var(--text-secondary);
  font-size: 11.5px;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, color var(--duration-fast) ease;
}

.swap-btn:hover {
  background-color: var(--bg-subtle);
  color: var(--brand-primary);
}

/* Query Result Summary Section */
.result-section {
  margin-top: 4px;
  border-top: 1px solid var(--border-hairline);
  padding-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.result-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.latency-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 7px;
  border-radius: var(--radius-pill);
  background-color: var(--emerald-soft);
  color: var(--emerald-tp);
  border: 1px solid var(--emerald-border);
  font-size: 11.5px;
  font-weight: 600;
}

.mini-result-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
  max-height: 290px;
  overflow-y: auto;
}

.mini-user-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-canvas);
  text-align: left;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, border-color var(--duration-fast) ease;
}

.mini-user-row:hover {
  background-color: var(--brand-soft);
  border-color: var(--brand-border);
}

.mini-user-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.mini-user-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
}

.mini-user-sub {
  font-size: 11px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.dept-bars {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.dept-bar-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-canvas);
  font-size: 12.5px;
  color: var(--text-primary);
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, border-color var(--duration-fast) ease;
}

.dept-bar-item:hover {
  background-color: var(--bg-subtle);
}

.dept-bar-item--active {
  background-color: var(--brand-soft);
  border-color: var(--brand-border);
  color: var(--brand-primary);
  font-weight: 600;
}

.dept-bar-left {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.dept-color-swatch {
  width: 9px;
  height: 9px;
  border-radius: 50%;
}

.dept-count {
  font-weight: 600;
  color: var(--text-secondary);
}

.path-breadcrumb-card {
  background-color: var(--amber-soft);
  border: 1px solid var(--amber-border);
  border-radius: var(--radius-md);
  padding: 10px;
}

.breadcrumb-caption {
  font-size: 11.5px;
  color: #92400E;
  font-weight: 600;
  margin-bottom: 8px;
}

.breadcrumb-chain {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.path-step-chip {
  padding: 4px 9px;
  border-radius: var(--radius-sm);
  border: 1px solid #F59E0B;
  background-color: #FFFFFF;
  color: #92400E;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease;
}

.path-step-chip:hover {
  background-color: #FEF3C7;
}

.path-step-chip--endpoint {
  background-color: var(--brand-primary);
  border-color: var(--brand-primary);
  color: #FFFFFF;
}

.path-step-chip--endpoint:hover {
  background-color: var(--brand-hover);
}

.path-arrow {
  color: #D97706;
  flex-shrink: 0;
}

.hop-dist-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.hop-dist-card {
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.hop-dist-label {
  font-size: 11.5px;
  color: var(--text-muted);
}

.hop-dist-val {
  font-size: 15px;
  color: var(--brand-primary);
}

.empty-inline {
  padding: 14px 12px;
  border-radius: var(--radius-sm);
  background-color: var(--bg-canvas);
  border: 1px dashed var(--border-strong);
  font-size: 12px;
  color: var(--text-muted);
  text-align: center;
}

/* Center Stage */
.canvas-stage {
  flex: 1;
  min-width: 0;
  height: 100%;
  position: relative;
}

/* Right Node Inspector Drawer */
.node-inspector {
  width: 316px;
  flex-shrink: 0;
  height: 100%;
  background-color: var(--bg-surface);
  border-left: 1px solid var(--border-hairline);
  display: flex;
  flex-direction: column;
  z-index: 15;
}

@media (max-width: 1220px) {
  .node-inspector {
    position: absolute;
    top: 0;
    right: 0;
    bottom: 0;
    box-shadow: -8px 0 24px rgba(15, 23, 42, 0.08);
  }
}

.inspector-slide-enter-active,
.inspector-slide-leave-active {
  transition: transform 180ms var(--ease-out-expo), opacity 180ms ease;
}

.inspector-slide-enter-from,
.inspector-slide-leave-to {
  transform: translateX(24px);
  opacity: 0;
}

.inspector-header {
  padding: 14px 16px;
  border-bottom: 1px solid var(--border-hairline);
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.inspector-user-head {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.avatar-badge {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  color: #FFFFFF;
  font-size: 16px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.user-head-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.user-head-name-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.user-head-name {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
}

.user-id-chip {
  padding: 1px 6px;
  border-radius: 4px;
  background-color: var(--bg-subtle);
  color: var(--text-secondary);
  border: 1px solid var(--border-hairline);
}

.user-head-sub {
  font-size: 12px;
  color: var(--text-muted);
  display: flex;
  align-items: center;
  gap: 5px;
}

.close-inspector-btn {
  width: 28px;
  height: 28px;
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.close-inspector-btn:hover {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

.inspector-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.inspector-block {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.user-bio {
  margin: 0;
  font-size: 12.5px;
  color: var(--text-secondary);
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  line-height: 1.5;
}

.account-stats-strip {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.acc-stat {
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  padding: 7px 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.acc-stat-label {
  font-size: 11px;
  color: var(--text-muted);
}

.acc-stat-val {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-primary);
}

.block-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.block-title {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--text-primary);
}

.block-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.anomaly-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.score-meter-card {
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.score-meter-top {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
}

.score-meter-label {
  font-size: 12px;
  color: var(--text-secondary);
}

.score-meter-num {
  font-size: 14px;
  font-weight: 700;
  color: var(--brand-primary);
}

.score-meter-num--high {
  color: var(--crimson-anomaly);
}

.score-track {
  width: 100%;
  height: 7px;
  border-radius: 999px;
  background-color: #E2E8F0;
  overflow: hidden;
}

.score-fill {
  height: 100%;
  border-radius: 999px;
  background-color: var(--brand-interactive);
  transition: width 240ms var(--ease-out-expo);
}

.score-fill--warn {
  background-color: var(--amber-highlight);
}

.score-fill--danger {
  background-color: var(--crimson-anomaly);
}

/* 6D Feature Grid */
.feature-grid-6d {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.feat-cell {
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  padding: 9px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.feat-name {
  font-size: 11.5px;
  color: var(--text-secondary);
  font-weight: 500;
}

.feat-val {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
}

.feat-hint {
  font-size: 10.5px;
  color: var(--text-muted);
}

/* Quick Actions */
.quick-actions-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.quick-act-btn {
  height: 34px;
  padding: 0 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background-color: var(--bg-surface);
  color: var(--text-primary);
  font-size: 12.5px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
  transition:
    background-color var(--duration-fast) ease,
    border-color var(--duration-fast) ease,
    color var(--duration-fast) ease;
}

.quick-act-btn:hover {
  background-color: var(--brand-soft);
  border-color: var(--brand-border);
  color: var(--brand-primary);
}

.quick-act-btn--full {
  grid-column: span 2;
  background-color: var(--bg-canvas);
}
</style>
