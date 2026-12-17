<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Network,
  Database,
  ShieldAlert,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Layers,
  ChevronDown,
  Activity,
} from 'lucide-vue-next'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { formatInt, formatDecimal } from '@/utils/formatters'

const route = useRoute()
const router = useRouter()
const store = useWorkbenchStore()

const isSidebarCollapsed = ref(
  typeof window !== 'undefined' ? window.innerWidth < 1600 : false
)
let healthTimer: ReturnType<typeof setInterval> | null = null

const navItems = [
  {
    path: '/workbench',
    label: '图谱查询工作台',
    sub: '拓扑可视与四类专项查询',
    icon: Network,
  },
  {
    path: '/data',
    label: '图数据管理中心',
    sub: '数据导入与节点关系 CRUD',
    icon: Database,
  },
  {
    path: '/anomaly',
    label: '异常检测与评估',
    sub: '多算法对比与 Top-K 定位',
    icon: ShieldAlert,
  },
]

const connectionMeta = computed(() => {
  const h = store.health.value
  if (!h || h.status === 'offline') {
    return {
      label: '服务未连接',
      detail: '等待后端 127.0.0.1:8000 响应',
      dotClass: 'status-dot--crimson',
      badgeClass: 'wb-badge--crimson',
    }
  }
  if (h.neo4j_connected) {
    return {
      label: 'Neo4j 已连接',
      detail: h.neo4j_uri || 'bolt://127.0.0.1:7687',
      dotClass: 'status-dot--emerald',
      badgeClass: 'wb-badge--emerald',
    }
  }
  return {
    label: `内存引擎 (${h.storage_mode || 'memory'})`,
    detail: 'Neo4j 离线回退就绪',
    dotClass: 'status-dot--amber',
    badgeClass: 'wb-badge--amber',
  }
})

const totalNodes = computed(
  () => store.stats.value?.node_count ?? store.health.value?.node_count ?? 0
)
const totalEdges = computed(
  () => store.stats.value?.edge_count ?? store.health.value?.edge_count ?? 0
)
const gtAnomalies = computed(
  () => store.stats.value?.anomaly_count ?? store.health.value?.anomaly_count ?? 0
)
const predAnomalies = computed(
  () => store.stats.value?.predicted_anomaly_count ?? 0
)
const avgDegree = computed(() => store.stats.value?.avg_degree ?? 0)

function handleSwitchPreset(presetId: string) {
  store.loadPresetById(presetId, true)
}

async function handleManualRefresh() {
  await Promise.all([
    store.refreshSystemOverview(false),
    store.fetchPresets(true),
    store.refreshUserOptions(),
  ])
  store.notifyGraphMutated()
}

onMounted(async () => {
  await Promise.all([
    store.refreshSystemOverview(true),
    store.fetchPresets(true),
    store.refreshUserOptions(),
  ])
  healthTimer = setInterval(() => {
    store.refreshSystemOverview(true)
  }, 20000)
})

onUnmounted(() => {
  if (healthTimer) clearInterval(healthTimer)
})
</script>

<template>
  <div class="app-shell">
    <!-- Left Analytical Navigation Rail -->
    <aside
      class="side-rail"
      :class="{ 'side-rail--collapsed': isSidebarCollapsed }"
      aria-label="主导航栏"
    >
      <div class="brand-header">
        <div class="brand-logo" aria-hidden="true">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
            <circle cx="6" cy="12" r="3" stroke="currentColor" stroke-width="2" />
            <circle cx="18" cy="6" r="3" stroke="currentColor" stroke-width="2" />
            <circle cx="18" cy="18" r="3" stroke="currentColor" stroke-width="2" />
            <line x1="8.7" y1="10.6" x2="15.3" y2="7.4" stroke="currentColor" stroke-width="1.8" />
            <line x1="8.7" y1="13.4" x2="15.3" y2="16.6" stroke="currentColor" stroke-width="1.8" />
            <line
              x1="18"
              y1="9"
              x2="18"
              y2="15"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-dasharray="2 2"
            />
          </svg>
        </div>
        <div v-if="!isSidebarCollapsed" class="brand-text">
          <span class="brand-title">社交图谱分析台</span>
          <span class="brand-sub">Social Graph Workbench</span>
        </div>
      </div>

      <nav class="nav-menu">
        <router-link
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ 'nav-item--active': route.path === item.path }"
          :title="isSidebarCollapsed ? item.label : undefined"
        >
          <component :is="item.icon" :size="18" :stroke-width="1.85" class="nav-icon" />
          <div v-if="!isSidebarCollapsed" class="nav-copy">
            <span class="nav-label">{{ item.label }}</span>
            <span class="nav-desc">{{ item.sub }}</span>
          </div>
        </router-link>
      </nav>

      <div class="rail-footer">
        <div v-if="!isSidebarCollapsed" class="rail-meta">
          <div class="rail-meta-row">
            <span class="rail-meta-key">平均节点度</span>
            <span class="rail-meta-val tabular-nums">{{ formatDecimal(avgDegree, 2) }}</span>
          </div>
          <div class="rail-meta-row">
            <span class="rail-meta-key">网络密度</span>
            <span class="rail-meta-val tabular-nums">
              {{ formatDecimal(store.stats.value?.density ?? 0, 4) }}
            </span>
          </div>
        </div>

        <button
          type="button"
          class="collapse-btn"
          :aria-label="isSidebarCollapsed ? '展开导航栏' : '折叠导航栏'"
          @click="isSidebarCollapsed = !isSidebarCollapsed"
        >
          <PanelLeftOpen v-if="isSidebarCollapsed" :size="17" :stroke-width="1.75" />
          <PanelLeftClose v-else :size="17" :stroke-width="1.75" />
          <span v-if="!isSidebarCollapsed">收起侧栏</span>
        </button>
      </div>
    </aside>

    <!-- Main Right Area: Top Telemetry Header + Active View -->
    <div class="main-column">
      <header class="top-statusbar">
        <div class="statusbar-left">
          <el-tooltip :content="connectionMeta.detail" placement="bottom">
            <div class="wb-badge" :class="connectionMeta.badgeClass">
              <span class="status-dot" :class="connectionMeta.dotClass" />
              <span>{{ connectionMeta.label }}</span>
            </div>
          </el-tooltip>

          <div class="telemetry-strip" aria-label="实时图数据库统计指标">
            <div class="telemetry-item">
              <span class="telemetry-label">总节点</span>
              <strong class="telemetry-value tabular-nums">{{ formatInt(totalNodes) }}</strong>
            </div>
            <span class="telemetry-divider" aria-hidden="true" />
            <div class="telemetry-item">
              <span class="telemetry-label">总关系</span>
              <strong class="telemetry-value tabular-nums">{{ formatInt(totalEdges) }}</strong>
            </div>
            <span class="telemetry-divider" aria-hidden="true" />
            <div class="telemetry-item">
              <span class="telemetry-label">已知异常</span>
              <strong class="telemetry-value telemetry-value--crimson tabular-nums">
                {{ formatInt(gtAnomalies) }}
              </strong>
            </div>
            <span class="telemetry-divider" aria-hidden="true" />
            <div class="telemetry-item">
              <span class="telemetry-label">检出异常</span>
              <strong class="telemetry-value telemetry-value--brand tabular-nums">
                {{ formatInt(predAnomalies) }}
              </strong>
            </div>
          </div>
        </div>

        <div class="statusbar-right">
          <el-dropdown
            trigger="click"
            :disabled="store.isLoadingPreset.value"
            @command="handleSwitchPreset"
          >
            <button
              type="button"
              class="preset-trigger-btn"
              :disabled="store.isLoadingPreset.value"
            >
              <Layers :size="15" :stroke-width="1.8" />
              <span>
                {{
                  store.isLoadingPreset.value
                    ? '加载预置数据集中…'
                    : '快捷切换预置数据集'
                }}
              </span>
              <ChevronDown :size="14" :stroke-width="1.8" />
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-if="store.presets.value.length === 0"
                  command="campus_social"
                >
                  加载中文校园社交网络预置数据集
                </el-dropdown-item>
                <el-dropdown-item
                  v-for="preset in store.presets.value"
                  :key="preset.id"
                  :command="preset.id"
                >
                  <div class="preset-menu-item">
                    <div class="preset-menu-title">{{ preset.name }}</div>
                    <div class="preset-menu-meta tabular-nums">
                      {{ preset.node_count }} 节点 · {{ preset.edge_count }} 关系 ·
                      {{ preset.anomaly_count }} 异常
                    </div>
                  </div>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>

          <button
            type="button"
            class="icon-action-btn"
            aria-label="刷新全图统计状态"
            title="刷新连接与统计"
            :disabled="store.isCheckingHealth.value"
            @click="handleManualRefresh"
          >
            <RefreshCw
              :size="15"
              :stroke-width="1.8"
              :class="{ 'spin-anim': store.isCheckingHealth.value }"
            />
          </button>

          <button
            v-if="route.path !== '/anomaly'"
            type="button"
            class="quick-eval-btn"
            @click="router.push('/anomaly')"
          >
            <Activity :size="15" :stroke-width="1.85" />
            <span>异常评估实验</span>
          </button>
        </div>
      </header>

      <main class="view-viewport">
        <router-view v-slot="{ Component }">
          <keep-alive>
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </main>
    </div>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  width: 100vw;
  height: 100vh;
  overflow: hidden;
  background-color: var(--bg-canvas);
}

/* Left Navigation Rail */
.side-rail {
  width: 224px;
  flex-shrink: 0;
  background-color: var(--bg-surface);
  border-right: 1px solid var(--border-hairline);
  display: flex;
  flex-direction: column;
  transition: width 180ms var(--ease-out-expo);
  z-index: 20;
}

.side-rail--collapsed {
  width: 64px;
}

.brand-header {
  height: 54px;
  padding: 0 14px;
  border-bottom: 1px solid var(--border-hairline);
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-logo {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background-color: var(--brand-primary);
  color: #FFFFFF;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.brand-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.brand-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.01em;
  line-height: 1.25;
  white-space: nowrap;
}

.brand-sub {
  font-size: 11px;
  color: var(--text-muted);
  white-space: nowrap;
}

.nav-menu {
  flex: 1;
  padding: 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 10px;
  border-radius: var(--radius-md);
  text-decoration: none;
  color: var(--text-secondary);
  border: 1px solid transparent;
  transition:
    background-color var(--duration-fast) ease,
    color var(--duration-fast) ease,
    border-color var(--duration-fast) ease;
}

.side-rail--collapsed .nav-item {
  justify-content: center;
  padding: 11px 0;
}

.nav-item:hover {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

.nav-item--active {
  background-color: var(--brand-soft);
  color: var(--brand-primary);
  border-color: var(--brand-border);
}

.nav-icon {
  flex-shrink: 0;
}

.nav-copy {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.nav-label {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.3;
  white-space: nowrap;
}

.nav-desc {
  font-size: 11px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.nav-item--active .nav-desc {
  color: #2563EB;
}

.rail-footer {
  padding: 10px;
  border-top: 1px solid var(--border-hairline);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.rail-meta {
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.rail-meta-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
}

.rail-meta-key {
  color: var(--text-muted);
}

.rail-meta-val {
  font-weight: 600;
  color: var(--text-primary);
}

.collapse-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  height: 32px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-surface);
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, color var(--duration-fast) ease;
}

.collapse-btn:hover {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

/* Main Area */
.main-column {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  height: 100vh;
}

.top-statusbar {
  height: 54px;
  flex-shrink: 0;
  padding: 0 14px;
  background-color: var(--bg-surface);
  border-bottom: 1px solid var(--border-hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.statusbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}

.status-dot--emerald {
  background-color: var(--emerald-tp);
}

.status-dot--amber {
  background-color: var(--amber-highlight);
}

.status-dot--crimson {
  background-color: var(--crimson-anomaly);
}

.telemetry-strip {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 10px;
  background-color: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  flex-shrink: 0;
}

.telemetry-item {
  display: flex;
  align-items: baseline;
  gap: 6px;
  white-space: nowrap;
}

.telemetry-label {
  font-size: 12px;
  color: var(--text-muted);
}

.telemetry-value {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
}

.telemetry-value--crimson {
  color: var(--crimson-anomaly);
}

.telemetry-value--brand {
  color: var(--brand-interactive);
}

.telemetry-divider {
  width: 1px;
  height: 14px;
  background-color: var(--border-hairline);
}

.statusbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.preset-trigger-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background-color: var(--bg-surface);
  color: var(--text-primary);
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, border-color var(--duration-fast) ease;
}

.preset-trigger-btn:hover:not(:disabled) {
  background-color: var(--bg-subtle);
  border-color: #94A3B8;
}

.preset-trigger-btn:disabled {
  opacity: 0.65;
  cursor: not-allowed;
}

.preset-menu-item {
  padding: 2px 0;
}

.preset-menu-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.preset-menu-meta {
  font-size: 11.5px;
  color: var(--text-muted);
}

.icon-action-btn {
  width: 32px;
  height: 32px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background-color: var(--bg-surface);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease, color var(--duration-fast) ease;
}

.icon-action-btn:hover:not(:disabled) {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

.quick-eval-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--brand-primary);
  background-color: var(--brand-primary);
  color: #FFFFFF;
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease;
}

.quick-eval-btn:hover {
  background-color: var(--brand-hover);
}

.spin-anim {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.view-viewport {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  position: relative;
}
</style>
