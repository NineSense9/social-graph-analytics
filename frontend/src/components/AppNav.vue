<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { ChevronDown, Compass, Moon, Sun, Check } from 'lucide-vue-next'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { useTourStore } from '@/stores/tourStore'
import { theme, toggleTheme } from '@/stores/theme'

const route = useRoute()
const store = useWorkbenchStore()
const tour = useTourStore()

const tabs = [
  { to: '/', label: '总览' },
  { to: '/circle', label: '社交圈' },
  { to: '/query', label: '关系查询' },
  { to: '/anomaly', label: '异常检测' },
  { to: '/data', label: '数据管理' },
]

const activePreset = computed(() =>
  store.presets.value.find((p) => p.id === store.activePresetId.value),
)
const datasetLabel = computed(() => {
  if (store.isLoadingPreset.value) return '正在加载…'
  const short = activePreset.value?.name?.replace(/（.*?）/g, '') || '选择数据集'
  return short
})

const conn = computed(() => {
  const h = store.health.value
  if (!h || h.status === 'offline') return { cls: 'off', text: '后端未连接' }
  if (h.neo4j_connected) return { cls: 'on', text: 'Neo4j 已连接' }
  return { cls: 'warn', text: '内存引擎（Neo4j 离线）' }
})

function isActive(to: string) {
  return to === '/' ? route.path === '/' : route.path.startsWith(to)
}
</script>

<template>
  <header class="nav-shell">
    <div class="nav-capsule">
      <router-link to="/" class="brand" aria-label="社交图谱分析 首页">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="5" cy="12" r="2.6" fill="currentColor" />
          <circle cx="18" cy="5.5" r="2.6" fill="currentColor" />
          <circle cx="18" cy="18.5" r="2.6" fill="currentColor" />
          <circle cx="12.5" cy="12" r="2" fill="var(--danger)" />
          <path d="M5 12L18 5.5M5 12L18 18.5M18 5.5V18.5" stroke="currentColor" stroke-width="1.45" stroke-opacity=".72" />
        </svg>
        <span>社交图谱分析</span>
      </router-link>

      <nav class="tabs" aria-label="主导航">
        <router-link
          v-for="t in tabs"
          :key="t.to"
          :to="t.to"
          class="tab"
          :class="{ 'is-active': isActive(t.to) }"
        >
          {{ t.label }}
        </router-link>
      </nav>

      <div class="tools">
        <button
          type="button"
          class="tour-trigger"
          :class="{ 'is-active': tour.isOpen.value }"
          aria-label="开启交互式功能导览"
          @click="tour.openTour(route.path)"
        >
          <Compass :size="15" :stroke-width="2" />
          <span>功能导览</span>
        </button>

        <el-dropdown trigger="click" :disabled="store.isLoadingPreset.value" @command="(id: string) => store.loadPresetById(id, true)">
          <button type="button" class="pill" data-tour="nav-dataset" :title="conn.text">
            <span class="dot" :class="`dot--${conn.cls}`" aria-hidden="true" />
            <span class="pill__text">{{ datasetLabel }}</span>
            <ChevronDown :size="14" :stroke-width="2" />
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-for="p in store.presets.value" :key="p.id" :command="p.id">
                <div class="ds">
                  <div class="ds__name">{{ p.name }}</div>
                  <div class="ds__meta num">{{ p.node_count }} 人 · {{ p.edge_count }} 段关系 · {{ p.anomaly_count }} 个异常</div>
                </div>
                <Check v-if="p.id === store.activePresetId.value" :size="16" class="ds__check" />
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>

        <button
          type="button"
          class="icon-btn"
          :aria-label="theme === 'dark' ? '切换到浅色模式' : '切换到深色模式'"
          :title="theme === 'dark' ? '切换到浅色模式' : '切换到深色模式'"
          @click="toggleTheme"
        >
          <Sun v-if="theme === 'dark'" :size="16" :stroke-width="2" />
          <Moon v-else :size="16" :stroke-width="2" />
        </button>
      </div>
    </div>
  </header>
</template>

<style scoped>
.nav-shell {
  position: fixed;
  top: 14px;
  left: 0;
  right: 0;
  z-index: 100;
  padding: 0 24px;
  pointer-events: none;
}

.nav-capsule {
  pointer-events: auto;
  height: var(--nav-h);
  max-width: 1460px;
  margin: 0 auto;
  padding: 0 22px;
  border-radius: 16px;
  background: var(--nav-bg);
  backdrop-filter: saturate(190%) blur(24px);
  -webkit-backdrop-filter: saturate(190%) blur(24px);
  border: 1px solid var(--nav-border);
  box-shadow: var(--nav-shadow);
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  transition:
    background-color var(--dur-2) var(--ease),
    border-color var(--dur-2) var(--ease),
    box-shadow var(--dur-2) var(--ease);
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: var(--text);
  font-weight: 600;
  font-size: 16px;
  letter-spacing: -0.01em;
  justify-self: start;
  white-space: nowrap;
  flex-shrink: 0;
}

.tabs {
  display: flex;
  align-items: center;
  gap: 6px;
}

.tab {
  position: relative;
  padding: 8px 16px;
  font-size: 15px;
  color: var(--text-2);
  border-radius: var(--r-pill);
  white-space: nowrap;
  flex-shrink: 0;
  transition:
    color var(--dur-1) var(--ease),
    background-color var(--dur-1) var(--ease);
}

.tab:hover {
  color: var(--text);
  background: var(--bg-hover);
}

.tab.is-active {
  color: var(--text);
  font-weight: 600;
  background: var(--bg-hover);
}

.tab.is-active::after {
  content: '';
  position: absolute;
  left: 50%;
  bottom: 2px;
  width: 20px;
  height: 2px;
  border-radius: 2px;
  background: var(--accent);
  transform: translateX(-50%);
}

.tools {
  justify-self: end;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.tour-trigger {
  height: 34px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 0 13px;
  border-radius: var(--r-pill);
  border: 1px solid color-mix(in srgb, var(--accent) 32%, var(--hairline-strong));
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 13.5px;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.tour-trigger:hover,
.tour-trigger.is-active {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--on-accent);
}
.tour-trigger:active {
  transform: scale(0.97);
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}
.dot--on {
  background: var(--success);
  box-shadow: 0 0 0 3px var(--success-soft);
  animation: nav-dot-pulse 2.6s ease-in-out infinite;
}
@keyframes nav-dot-pulse {
  0%,
  100% {
    box-shadow: 0 0 0 3px var(--success-soft);
  }
  50% {
    box-shadow: 0 0 0 6px transparent;
  }
}
.dot--warn {
  background: var(--warning);
  box-shadow: 0 0 0 3px var(--warning-soft);
}
.dot--off {
  background: var(--danger);
  box-shadow: 0 0 0 3px var(--danger-soft);
}

.pill {
  height: 34px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 0 14px;
  border-radius: var(--r-pill);
  border: 1px solid var(--hairline-strong);
  background: var(--bg-raised-2);
  color: var(--text);
  font-size: 13.5px;
  font-weight: 500;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease);
}
.pill:hover {
  background: var(--bg-active);
}
.pill__text {
  max-width: 170px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.icon-btn {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 1px solid var(--hairline-strong);
  background: var(--bg-raised-2);
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease);
}
.icon-btn:hover {
  background: var(--bg-active);
}

.ds {
  display: flex;
  flex-direction: column;
  padding: 4px 0;
  min-width: 260px;
}
.ds__name {
  font-weight: 600;
  font-size: 14px;
}
.ds__meta {
  font-size: 12.5px;
  color: var(--text-2);
}
.ds__check {
  margin-left: 12px;
  color: var(--accent);
}

@media (max-width: 960px) {
  .nav-shell {
    padding: 0 12px;
    top: 10px;
  }
  .nav-capsule {
    padding: 0 14px;
  }
  .tab {
    padding: 6px 10px;
    font-size: 14px;
  }
  .pill__text {
    max-width: 110px;
  }
}
</style>
