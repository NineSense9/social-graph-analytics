import { ref, shallowRef, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { datasetApi, graphApi, systemApi } from '@/api'
import type {
  DatasetPreset,
  DetectAnomalyResponse,
  GraphNode,
  SystemHealth,
  SystemStats,
} from '@/types/api'

export interface FocusNodeRequest {
  userId: string
  enableAnomalyHighlight: boolean
  timestamp: number
}

// Singleton reactive state shared across App shell and the 3 core views
const health = ref<SystemHealth | null>(null)
const stats = ref<SystemStats | null>(null)
const presets = ref<DatasetPreset[]>([])
const userOptions = shallowRef<GraphNode[]>([])
const lastDetectResult = shallowRef<DetectAnomalyResponse | null>(null)

const isCheckingHealth = ref(false)
const isLoadingPreset = ref(false)
const activePresetId = ref<string>('campus_social')

// Incremented whenever graph data is imported, cleared, injected, or mutated so views refresh smoothly
const graphVersion = ref(0)

// Cross-view node focus bridge (e.g. from AnomalyEvalView Leaderboard or DataManageView User Table -> WorkbenchView)
const pendingFocusNode = ref<FocusNodeRequest | null>(null)

export function useWorkbenchStore() {
  const isEmptyDatabase = computed(() => {
    if (!health.value && !stats.value) return false
    const count = stats.value?.node_count ?? health.value?.node_count ?? 0
    return count === 0
  })

  const departmentList = computed(() => {
    return stats.value?.departments ?? []
  })

  async function refreshSystemOverview(silent = true) {
    isCheckingHealth.value = true
    try {
      const [h, s] = await Promise.all([
        systemApi.getHealth(silent),
        systemApi.getStats(silent),
      ])
      health.value = h
      stats.value = s
    } catch {
      if (health.value) {
        health.value = { ...health.value, status: 'offline', neo4j_connected: false }
      }
    } finally {
      isCheckingHealth.value = false
    }
  }

  async function fetchPresets(silent = true) {
    try {
      const res = await datasetApi.getPresets(silent)
      presets.value = res.presets || []
      if (presets.value.length > 0 && !presets.value.some((p) => p.id === activePresetId.value)) {
        activePresetId.value = presets.value[0].id
      }
    } catch {
      // ignore on boot if backend not yet ready
    }
  }

  async function refreshUserOptions(keyword = '') {
    try {
      const res = await graphApi.getUsers({
        page: 1,
        page_size: 2000,
        keyword,
        anomaly_filter: 'all',
      })
      userOptions.value = res.items || []
    } catch {
      // handled by interceptor
    }
  }

  function notifyGraphMutated() {
    graphVersion.value += 1
  }

  async function loadPresetById(presetId: string, clearExisting = true) {
    if (isLoadingPreset.value) return null
    isLoadingPreset.value = true
    try {
      const res = await datasetApi.loadPreset({
        preset_id: presetId,
        clear_existing: clearExisting,
      })
      activePresetId.value = presetId
      ElMessage.success({
        message: `${res.message}：共加载 ${res.imported_nodes} 个节点、${res.imported_edges} 条关系（耗时 ${res.elapsed_ms.toFixed(1)} ms）`,
        duration: 3600,
      })
      await Promise.all([refreshSystemOverview(true), refreshUserOptions()])
      notifyGraphMutated()
      return res
    } finally {
      isLoadingPreset.value = false
    }
  }

  function requestFocusInGraph(userId: string, enableAnomalyHighlight = false) {
    pendingFocusNode.value = {
      userId,
      enableAnomalyHighlight,
      timestamp: Date.now(),
    }
  }

  function clearFocusRequest() {
    pendingFocusNode.value = null
  }

  function setLastDetectResult(result: DetectAnomalyResponse | null) {
    lastDetectResult.value = result
  }

  return {
    health,
    stats,
    presets,
    userOptions,
    lastDetectResult,
    isCheckingHealth,
    isLoadingPreset,
    activePresetId,
    graphVersion,
    pendingFocusNode,
    isEmptyDatabase,
    departmentList,
    refreshSystemOverview,
    fetchPresets,
    refreshUserOptions,
    notifyGraphMutated,
    loadPresetById,
    requestFocusInGraph,
    clearFocusRequest,
    setLastDetectResult,
  }
}
