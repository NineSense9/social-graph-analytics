<script setup lang="ts">
import {
  ref,
  shallowRef,
  computed,
  watch,
  onMounted,
  onActivated,
  onDeactivated,
  onBeforeUnmount,
  nextTick,
} from 'vue'
import cytoscape, { type Core, type ElementDefinition, type LayoutOptions } from 'cytoscape'
import { ElMessage } from 'element-plus'
import {
  ZoomIn,
  ZoomOut,
  Maximize2,
  Camera,
  Search,
  Sparkles,
  RotateCcw,
  Layers,
} from 'lucide-vue-next'
import type { GraphData, GraphNode } from '@/types/api'
import { getDepartmentColor, formatMs } from '@/utils/formatters'

export type GraphLayoutName = 'cose' | 'concentric' | 'circle' | 'breadthfirst'
export type NodeSizeBy = 'degree' | 'pagerank'

const props = defineProps<{
  graphData: GraphData | null
  loading?: boolean
  layoutName: GraphLayoutName
  highlightAnomalies: boolean
  selectedNodeId?: string | null
  isEmptyDb?: boolean
  loadingPreset?: boolean
  queryMode?: 'overview' | 'friends' | 'common' | 'path' | 'nhop'
}>()

const emit = defineEmits<{
  selectNode: [node: GraphNode | null]
  loadDefaultPreset: []
  reloadOverview: []
  'update:layoutName': [layout: GraphLayoutName]
}>()

const containerRef = ref<HTMLDivElement | null>(null)
const cyRef = shallowRef<Core | null>(null)
const canvasSearchKeyword = ref('')
const sizeBy = ref<NodeSizeBy>('degree')
let needsRenderOnActivate = false

let resizeObserver: ResizeObserver | null = null

const canvasNodeOptions = computed(() => {
  return props.graphData?.nodes ?? []
})

const hasNodes = computed(() => (props.graphData?.nodes?.length ?? 0) > 0)

function computeNodeSizes(nodes: GraphNode[], metric: NodeSizeBy): Map<string, number> {
  const sizeMap = new Map<string, number>()
  if (nodes.length === 0) return sizeMap

  const values = nodes.map((n) =>
    metric === 'pagerank' ? Number(n.pagerank || 0) : Number(n.degree || 1)
  )
  const minVal = Math.min(...values)
  const maxVal = Math.max(...values)
  const span = maxVal - minVal

  for (const n of nodes) {
    const v = metric === 'pagerank' ? Number(n.pagerank || 0) : Number(n.degree || 1)
    const norm = span > 1e-9 ? (v - minVal) / span : 0.35
    // Map cleanly to [22px, 48px] using square-root scaling so hubs don't swallow neighbors
    const px = Math.round(22 + Math.sqrt(Math.max(0, norm)) * 26)
    sizeMap.set(n.id, px)
  }
  return sizeMap
}

function getHopColor(hop?: number): string {
  switch (hop) {
    case 0:
      return '#1E40AF'
    case 1:
      return '#2563EB'
    case 2:
      return '#0D9488'
    case 3:
      return '#D97706'
    default:
      return '#64748B'
  }
}

function buildCytoscapeElements(data: GraphData): ElementDefinition[] {
  const elements: ElementDefinition[] = []
  const nodeIdSet = new Set<string>()
  const sizeMap = computeNodeSizes(data.nodes, sizeBy.value)

  const highlightSet = new Set(data.meta?.highlight_node_ids ?? [])
  const pathList = data.meta?.path_node_ids ?? []
  const pathEdgeSet = new Set<string>()
  for (let i = 0; i < pathList.length - 1; i++) {
    pathEdgeSet.add(`${pathList[i]}->${pathList[i + 1]}`)
    pathEdgeSet.add(`${pathList[i + 1]}->${pathList[i]}`)
  }

  const hasSpecialFocus =
    props.queryMode === 'common' || props.queryMode === 'path'

  for (const node of data.nodes) {
    nodeIdSet.add(node.id)
    const isAnom = node.predicted_anomaly === 1 || node.is_anomaly === 1
    const role = node.role || 'normal'

    let baseColor =
      props.queryMode === 'nhop' && node.hop_distance !== undefined
        ? getHopColor(node.hop_distance)
        : getDepartmentColor(node.department)

    const classes: string[] = []
    if (props.highlightAnomalies && isAnom) {
      classes.push('anomaly')
    }
    if (role === 'start' || role === 'center') {
      classes.push('role-anchor')
    } else if (role === 'end') {
      classes.push('role-target')
    } else if (
      role === 'common_friend' ||
      role === 'path_node' ||
      highlightSet.has(node.id)
    ) {
      classes.push('common-friend')
    } else if (hasSpecialFocus) {
      classes.push('dimmed-context')
    }

    elements.push({
      group: 'nodes',
      data: {
        id: node.id,
        label: node.nickname || node.id,
        color: baseColor,
        size: sizeMap.get(node.id) ?? 26,
        degree: node.degree ?? 0,
        rawNode: node,
      },
      classes: classes.join(' '),
    })
  }

  for (const edge of data.edges) {
    if (!nodeIdSet.has(edge.source) || !nodeIdSet.has(edge.target)) continue
    const edgeKey = `${edge.source}->${edge.target}`
    const isPathOrHighlight =
      Boolean(edge.is_highlighted) ||
      pathEdgeSet.has(edgeKey) ||
      (props.queryMode === 'common' &&
        (highlightSet.has(edge.source) || highlightSet.has(edge.target)))

    const edgeClasses: string[] = []
    if (isPathOrHighlight) {
      edgeClasses.push('shortest-path')
    } else if (hasSpecialFocus) {
      edgeClasses.push('dimmed-edge')
    }

    elements.push({
      group: 'edges',
      data: {
        id: edge.id || `${edge.source}->${edge.target}`,
        source: edge.source,
        target: edge.target,
        weight: edge.weight ?? 1,
      },
      classes: edgeClasses.join(' '),
    })
  }

  return elements
}

function getLayoutConfig(name: GraphLayoutName, nodeCount: number): LayoutOptions {
  if (name === 'concentric') {
    return {
      name: 'concentric',
      padding: 44,
      animate: false,
      minNodeSpacing: 24,
      concentric: (node: cytoscape.NodeSingular) => Number(node.data('degree') || 1),
      levelWidth: () => 2,
    }
  }
  if (name === 'circle') {
    return {
      name: 'circle',
      padding: 44,
      animate: false,
      avoidOverlap: true,
    }
  }
  if (name === 'breadthfirst') {
    const roots = props.graphData?.nodes
      .filter((n) => n.role === 'start' || n.role === 'center' || n.hop_distance === 0)
      .map((n) => `#${CSS.escape(n.id)}`)
      .join(', ')
    return {
      name: 'breadthfirst',
      directed: true,
      padding: 48,
      spacingFactor: 1.15,
      animate: false,
      ...(roots ? { roots } : {}),
    }
  }
  // Default 'cose' force-directed layout tuned for crisp 100-600 node social communities
  return {
    name: 'cose',
    padding: 44,
    animate: false,
    randomize: true,
    nodeDimensionsIncludeLabels: true,
    idealEdgeLength: () => (nodeCount > 250 ? 68 : 85),
    nodeRepulsion: () => (nodeCount > 250 ? 9500 : 12000),
    nodeOverlap: 16,
    numIter: nodeCount > 350 ? 450 : 700,
    gravity: 0.35,
    componentSpacing: 70,
  } as LayoutOptions
}

function initCytoscape() {
  if (!containerRef.value) return
  if (cyRef.value) {
    cyRef.value.destroy()
    cyRef.value = null
  }

  const cy = cytoscape({
    container: containerRef.value,
    elements: [],
    minZoom: 0.2,
    maxZoom: 3.5,
    wheelSensitivity: 0.22,
    style: [
      {
        selector: 'node',
        style: {
          width: 'data(size)',
          height: 'data(size)',
          'background-color': 'data(color)',
          label: 'data(label)',
          color: '#1E293B',
          'font-size': 11,
          'font-weight': 500,
          'font-family':
            '"Inter", "PingFang SC", "HarmonyOS Sans SC", "Microsoft YaHei UI", sans-serif',
          'text-valign': 'bottom',
          'text-halign': 'center',
          'text-margin-y': 5,
          'text-background-color': '#F8FAFC',
          'text-background-opacity': 0.86,
          'text-background-padding': '2px',
          'text-background-shape': 'roundrectangle',
          'border-width': 2,
          'border-color': '#FFFFFF',
          'overlay-padding': 4,
        },
      },
      {
        selector: 'node.dimmed-context',
        style: {
          opacity: 0.42,
        },
      },
      {
        selector: 'node.anomaly',
        style: {
          'background-color': '#DC2626',
          'border-width': 3,
          'border-color': '#FEE2E2',
          'underlay-color': '#DC2626',
          'underlay-padding': 6,
          'underlay-opacity': 0.22,
          'font-weight': 700,
          color: '#991B1B',
          'z-index': 15,
        },
      },
      {
        selector: 'node.common-friend',
        style: {
          'background-color': '#D97706',
          'border-width': 3,
          'border-color': '#FEF3C7',
          'underlay-color': '#D97706',
          'underlay-padding': 6,
          'underlay-opacity': 0.24,
          'font-weight': 700,
          color: '#92400E',
          opacity: 1,
          'z-index': 20,
        },
      },
      {
        selector: 'node.role-anchor',
        style: {
          'background-color': '#1E40AF',
          'border-width': 3.5,
          'border-color': '#DBEAFE',
          'underlay-color': '#1E40AF',
          'underlay-padding': 7,
          'underlay-opacity': 0.24,
          'font-weight': 700,
          'font-size': 12,
          opacity: 1,
          'z-index': 25,
        },
      },
      {
        selector: 'node.role-target',
        style: {
          'background-color': '#0F766E',
          'border-width': 3.5,
          'border-color': '#CCFBF1',
          'underlay-color': '#0F766E',
          'underlay-padding': 7,
          'underlay-opacity': 0.24,
          'font-weight': 700,
          'font-size': 12,
          opacity: 1,
          'z-index': 25,
        },
      },
      {
        selector: 'node:selected',
        style: {
          'border-width': 4,
          'border-color': '#1E40AF',
          'underlay-color': '#2563EB',
          'underlay-padding': 8,
          'underlay-opacity': 0.28,
          opacity: 1,
          'z-index': 30,
        },
      },
      {
        selector: 'edge',
        style: {
          width: 1.2,
          'line-color': '#CBD5E1',
          'target-arrow-color': '#CBD5E1',
          'target-arrow-shape': 'triangle',
          'arrow-scale': 0.72,
          'curve-style': 'bezier',
          opacity: 0.72,
        },
      },
      {
        selector: 'edge.dimmed-edge',
        style: {
          opacity: 0.22,
        },
      },
      {
        selector: 'edge.shortest-path',
        style: {
          width: 3.2,
          'line-color': '#D97706',
          'target-arrow-color': '#D97706',
          'arrow-scale': 0.95,
          opacity: 1,
          'z-index': 22,
        },
      },
    ],
  })

  cy.on('tap', 'node', (evt) => {
    const rawNode = evt.target.data('rawNode') as GraphNode | undefined
    if (rawNode) {
      emit('selectNode', rawNode)
    }
  })

  cy.on('tap', (evt) => {
    if (evt.target === cy) {
      emit('selectNode', null)
    }
  })

  cyRef.value = cy
}

function isContainerMeasurable(): boolean {
  const el = containerRef.value
  return Boolean(el && el.clientWidth > 0 && el.clientHeight > 0)
}

function renderGraph(runLayout = true) {
  const cy = cyRef.value
  if (!cy || cy.destroyed()) return
  if (!isContainerMeasurable()) {
    needsRenderOnActivate = true
    return
  }
  needsRenderOnActivate = false
  cy.stop()
  const data = props.graphData
  if (!data || data.nodes.length === 0) {
    cy.elements().remove()
    return
  }

  // Preserve current positions if we only toggled anomaly highlight or size metric
  const oldPositions = new Map<string, { x: number; y: number }>()
  if (!runLayout) {
    cy.nodes().forEach((n) => {
      oldPositions.set(n.id(), { ...n.position() })
    })
  }

  const elements = buildCytoscapeElements(data)
  cy.batch(() => {
    cy.elements().remove()
    cy.add(elements)
    if (!runLayout && oldPositions.size > 0) {
      cy.nodes().forEach((n) => {
        const pos = oldPositions.get(n.id())
        if (pos) n.position(pos)
      })
    }
  })

  if (runLayout || oldPositions.size === 0) {
    const effectiveLayout: GraphLayoutName =
      props.queryMode === 'path' && props.layoutName === 'cose'
        ? 'breadthfirst'
        : props.layoutName
    const layout = cy.layout(getLayoutConfig(effectiveLayout, data.nodes.length))
    layout.run()
    cy.fit(undefined, 42)
  }

  if (props.selectedNodeId) {
    const target = cy.getElementById(props.selectedNodeId)
    if (target && target.length > 0) {
      target.select()
    }
  }
}

function focusNode(userId: string, zoomLevel = 1.55): boolean {
  const cy = cyRef.value
  if (!cy || cy.destroyed() || !isContainerMeasurable()) return false
  const ele = cy.getElementById(userId)
  if (!ele || ele.length === 0) return false

  cy.nodes().unselect()
  ele.select()
  const rawNode = ele.data('rawNode') as GraphNode | undefined
  if (rawNode) {
    emit('selectNode', rawNode)
  }

  cy.stop()
  cy.resize()
  cy.animate(
    {
      center: { eles: ele },
      zoom: zoomLevel,
    },
    {
      duration: 420,
      easing: 'ease-out-cubic',
    }
  )
  return true
}

function handleCanvasSearchChange(userId: string) {
  if (!userId) return
  focusNode(userId, 1.6)
}

function handleZoomIn() {
  const cy = cyRef.value
  if (!cy) return
  cy.zoom({
    level: Math.min(cy.maxZoom(), cy.zoom() * 1.25),
    renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
  })
}

function handleZoomOut() {
  const cy = cyRef.value
  if (!cy) return
  cy.zoom({
    level: Math.max(cy.minZoom(), cy.zoom() / 1.25),
    renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
  })
}

function handleFitScreen() {
  if (!isContainerMeasurable() || !cyRef.value || cyRef.value.destroyed()) return
  cyRef.value.fit(undefined, 42)
}

function handleRerunLayout() {
  const cy = cyRef.value
  const count = props.graphData?.nodes.length ?? 0
  if (!cy || cy.destroyed() || !isContainerMeasurable() || count === 0) return
  cy.stop()
  cy.layout(getLayoutConfig(props.layoutName, count)).run()
  cy.fit(undefined, 42)
}

function toggleSizeBy() {
  sizeBy.value = sizeBy.value === 'degree' ? 'pagerank' : 'degree'
  renderGraph(false)
}

function handleExportPng() {
  const cy = cyRef.value
  if (!cy || !hasNodes.value) {
    ElMessage.warning('当前画布暂无图谱节点可导出')
    return
  }
  const dataUrl = cy.png({
    output: 'base64uri',
    bg: '#F8FAFC',
    full: false,
    scale: 2.5,
  })
  const link = document.createElement('a')
  const ts = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')
  link.download = `social-graph-snapshot-${ts}.png`
  link.href = dataUrl
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  ElMessage.success('已导出 2.5x 高清 PNG 图谱截图（可直接用于论文插图）')
}

watch(
  () => props.graphData,
  async () => {
    await nextTick()
    renderGraph(true)
  }
)

watch(
  () => props.layoutName,
  () => {
    handleRerunLayout()
  }
)

watch(
  () => props.highlightAnomalies,
  () => {
    renderGraph(false)
  }
)

watch(
  () => props.selectedNodeId,
  (newId) => {
    const cy = cyRef.value
    if (!cy) return
    if (!newId) {
      cy.nodes().unselect()
      return
    }
    const target = cy.getElementById(newId)
    if (target && target.length > 0 && !target.selected()) {
      cy.nodes().unselect()
      target.select()
    }
  }
)

onMounted(() => {
  initCytoscape()
  if (props.graphData && props.graphData.nodes.length > 0) {
    renderGraph(true)
  }
  if (containerRef.value) {
    resizeObserver = new ResizeObserver(() => {
      if (!isContainerMeasurable() || !cyRef.value || cyRef.value.destroyed()) return
      cyRef.value.resize()
    })
    resizeObserver.observe(containerRef.value)
  }
})

onActivated(() => {
  nextTick(() => {
    if (!isContainerMeasurable() || !cyRef.value || cyRef.value.destroyed()) return
    cyRef.value.resize()
    if (needsRenderOnActivate) {
      renderGraph(true)
    }
  })
})

onDeactivated(() => {
  if (cyRef.value && !cyRef.value.destroyed()) {
    cyRef.value.stop()
  }
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  if (cyRef.value && !cyRef.value.destroyed()) {
    cyRef.value.stop()
    cyRef.value.destroy()
  }
  cyRef.value = null
})

defineExpose({
  focusNode,
  fitScreen: handleFitScreen,
})
</script>

<template>
  <div class="canvas-wrapper">
    <!-- Cytoscape Mount Target -->
    <div ref="containerRef" class="cy-mount" />

    <!-- Top-Left Legend & Query Telemetry Overlay -->
    <div v-if="hasNodes" class="canvas-legend-card">
      <div class="legend-items">
        <span class="legend-chip">
          <i class="legend-dot legend-dot--normal" />
          <span>正常用户</span>
        </span>
        <span class="legend-chip">
          <i class="legend-dot legend-dot--anomaly" />
          <span>检出/已知异常</span>
        </span>
        <span class="legend-chip">
          <i class="legend-dot legend-dot--anchor" />
          <span>查询起点/中心</span>
        </span>
        <span class="legend-chip">
          <i class="legend-dot legend-dot--bridge" />
          <span>共同好友/最短路径</span>
        </span>
      </div>

      <div v-if="graphData?.meta" class="legend-telemetry tabular-nums">
        <span>当前渲染 {{ graphData.meta.returned_nodes }} 节点 / {{ graphData.meta.returned_edges }} 边</span>
        <span class="meta-sep">·</span>
        <span class="meta-latency">耗时 {{ formatMs(graphData.meta.query_time_ms) }}</span>
      </div>
    </div>

    <!-- Top-Right Quick Node Locator on Canvas -->
    <div v-if="hasNodes" class="canvas-search-bar">
      <el-select
        v-model="canvasSearchKeyword"
        filterable
        clearable
        placeholder="画布内搜索昵称 / ID…"
        size="small"
        style="width: 192px"
        @change="handleCanvasSearchChange"
      >
        <template #prefix>
          <Search :size="13" :stroke-width="1.9" />
        </template>
        <el-option
          v-for="n in canvasNodeOptions"
          :key="n.id"
          :label="`${n.nickname || n.id} (${n.id})`"
          :value="n.id"
        >
          <div class="search-opt-row">
            <span class="search-opt-name">{{ n.nickname || n.id }}</span>
            <span class="search-opt-meta mono-id">{{ n.id }} · {{ n.department }}</span>
          </div>
        </el-option>
      </el-select>
    </div>

    <!-- Bottom-Right Floating Canvas Controls -->
    <div v-if="hasNodes" class="canvas-toolbar" role="toolbar" aria-label="图谱画布操作工具栏">
      <button
        type="button"
        class="toolbar-pill-btn"
        title="切换节点尺寸映射依据"
        @click="toggleSizeBy"
      >
        <Layers :size="14" :stroke-width="1.8" />
        <span>尺寸: {{ sizeBy === 'degree' ? '度数' : 'PageRank' }}</span>
      </button>

      <div class="toolbar-group">
        <button
          type="button"
          class="toolbar-icon-btn"
          aria-label="放大图谱"
          title="放大"
          @click="handleZoomIn"
        >
          <ZoomIn :size="16" :stroke-width="1.8" />
        </button>
        <button
          type="button"
          class="toolbar-icon-btn"
          aria-label="缩小图谱"
          title="缩小"
          @click="handleZoomOut"
        >
          <ZoomOut :size="16" :stroke-width="1.8" />
        </button>
        <button
          type="button"
          class="toolbar-icon-btn"
          aria-label="自适应居中"
          title="自适应居中"
          @click="handleFitScreen"
        >
          <Maximize2 :size="15" :stroke-width="1.8" />
        </button>
        <button
          type="button"
          class="toolbar-icon-btn"
          aria-label="重新计算布局"
          title="重新排布节点"
          @click="handleRerunLayout"
        >
          <RotateCcw :size="15" :stroke-width="1.8" />
        </button>
      </div>

      <button
        type="button"
        class="toolbar-export-btn"
        title="导出 2.5x 高清 PNG 图谱截图"
        @click="handleExportPng"
      >
        <Camera :size="15" :stroke-width="1.85" />
        <span>导出高清 PNG</span>
      </button>
    </div>

    <!-- Loading Skeleton / State Overlay -->
    <div v-if="loading" class="canvas-overlay canvas-overlay--loading" aria-live="polite">
      <div class="loading-box">
        <span class="pulse-ring" />
        <span class="loading-text">正在计算并渲染社交拓扑子图…</span>
      </div>
    </div>

    <!-- Empty Database / Zero Nodes Onboarding Guidance -->
    <div v-else-if="!hasNodes" class="canvas-overlay">
      <div class="empty-guide-card">
        <div class="empty-icon-circle" aria-hidden="true">
          <Sparkles :size="24" :stroke-width="1.75" />
        </div>
        <h2 class="empty-title">
          {{ isEmptyDb ? '当前图数据库暂无社交网络数据' : '当前筛选或查询未匹配到图节点' }}
        </h2>
        <p class="empty-desc">
          {{
            isEmptyDb
              ? '可直接一键导入预置的“中文校园社交网络数据集”（含 300+ 校园用户、院系社群拓扑及 3 类典型异常账号），立即开始可视化查询与异常检测实验。'
              : '您可以重置筛选条件重新加载全图概览采样，或切换其他预置数据集。'
          }}
        </p>
        <div class="empty-actions">
          <el-button
            v-if="isEmptyDb"
            type="primary"
            size="large"
            :loading="loadingPreset"
            @click="emit('loadDefaultPreset')"
          >
            一键加载中文校园社交网络预置数据集
          </el-button>
          <el-button
            v-else
            type="primary"
            @click="emit('reloadOverview')"
          >
            恢复加载全图概览
          </el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.canvas-wrapper {
  position: relative;
  width: 100%;
  height: 100%;
  background-color: var(--bg-canvas);
  background-image: radial-gradient(#CBD5E1 0.85px, transparent 0.85px);
  background-size: 22px 22px;
  overflow: hidden;
}

.cy-mount {
  width: 100%;
  height: 100%;
}

/* Top-Left Legend Overlay */
.canvas-legend-card {
  position: absolute;
  top: 10px;
  left: 10px;
  max-width: calc(100% - 224px);
  z-index: 10;
  background-color: rgba(255, 255, 255, 0.94);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-float);
  padding: 7px 11px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  pointer-events: auto;
}

.legend-items {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  font-size: 11.5px;
  color: var(--text-secondary);
}

.legend-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.legend-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  display: inline-block;
}

.legend-dot--normal {
  background-color: #2563EB;
}

.legend-dot--anomaly {
  background-color: #DC2626;
  box-shadow: 0 0 0 3px rgba(220, 38, 38, 0.24);
}

.legend-dot--anchor {
  background-color: #1E40AF;
  box-shadow: 0 0 0 3px rgba(30, 64, 175, 0.22);
}

.legend-dot--bridge {
  background-color: #D97706;
  box-shadow: 0 0 0 3px rgba(217, 119, 6, 0.25);
}

.legend-telemetry {
  font-size: 11.5px;
  color: var(--text-muted);
  display: flex;
  align-items: center;
  gap: 6px;
  border-top: 1px solid var(--border-hairline);
  padding-top: 4px;
}

.meta-latency {
  color: var(--emerald-tp);
  font-weight: 600;
}

/* Top-Right Search Overlay */
.canvas-search-bar {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 10;
  background-color: rgba(255, 255, 255, 0.96);
  padding: 4px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  box-shadow: var(--shadow-float);
}

.search-opt-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.search-opt-name {
  font-weight: 500;
  color: var(--text-primary);
}

.search-opt-meta {
  color: var(--text-muted);
  font-size: 11px;
}

/* Bottom-Right Floating Toolbar */
.canvas-toolbar {
  position: absolute;
  right: 14px;
  bottom: 14px;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: 8px;
}

@media (max-width: 1220px) {
  .canvas-toolbar {
    left: 12px;
    right: auto;
  }
}

.toolbar-group {
  display: inline-flex;
  align-items: center;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-float);
  overflow: hidden;
}

.toolbar-icon-btn {
  width: 34px;
  height: 34px;
  border: none;
  border-right: 1px solid var(--border-hairline);
  background-color: transparent;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, color var(--duration-fast) ease;
}

.toolbar-icon-btn:last-child {
  border-right: none;
}

.toolbar-icon-btn:hover {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

.toolbar-pill-btn,
.toolbar-export-btn {
  height: 34px;
  padding: 0 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-surface);
  box-shadow: var(--shadow-float);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  transition:
    background-color var(--duration-fast) ease,
    color var(--duration-fast) ease,
    border-color var(--duration-fast) ease;
}

.toolbar-pill-btn:hover {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

.toolbar-export-btn {
  color: var(--brand-primary);
  border-color: var(--brand-border);
  background-color: #FFFFFF;
}

.toolbar-export-btn:hover {
  background-color: var(--brand-soft);
}

/* Loading & Empty Overlays */
.canvas-overlay {
  position: absolute;
  inset: 0;
  z-index: 12;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background-color: rgba(248, 250, 252, 0.82);
}

.canvas-overlay--loading {
  background-color: rgba(248, 250, 252, 0.65);
}

.loading-box {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 10px 18px;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  box-shadow: var(--shadow-float);
}

.pulse-ring {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background-color: var(--brand-interactive);
  animation: pulse 1.1s ease-in-out infinite;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.45;
    transform: scale(0.8);
  }
}

.loading-text {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
}

.empty-guide-card {
  max-width: 460px;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-float);
  padding: 28px 30px;
  text-align: center;
}

.empty-icon-circle {
  width: 48px;
  height: 48px;
  margin: 0 auto 14px;
  border-radius: 12px;
  background-color: var(--brand-soft);
  color: var(--brand-primary);
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-title {
  margin: 0 0 8px;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
  text-wrap: balance;
}

.empty-desc {
  margin: 0 0 20px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-secondary);
}

.empty-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
}
</style>
