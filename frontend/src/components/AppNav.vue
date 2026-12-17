<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ChevronDown, Moon, Sun, Check } from 'lucide-vue-next'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { theme, toggleTheme } from '@/stores/theme'

const route = useRoute()
const store = useWorkbenchStore()

const tabs = [
  { to: '/', label: '总览' },
  { to: '/circle', label: '社交圈' },
  { to: '/query', label: '关系查询' },
  { to: '/anomaly', label: '异常检测' },
  { to: '/data', label: '数据管理' },
]

const scrolled = ref(false)
function onScroll() {
  scrolled.value = window.scrollY > 24
}
onMounted(() => {
  onScroll()
  window.addEventListener('scroll', onScroll, { passive: true })
})
onBeforeUnmount(() => window.removeEventListener('scroll', onScroll))

const immersive = computed(() => Boolean(route.meta.immersive) && !scrolled.value)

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
  <header class="nav" :class="{ 'nav--immersive': immersive }">
    <div class="nav__inner">
      <router-link to="/" class="brand" aria-label="社交图谱分析 首页">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="5" cy="12" r="2.6" fill="currentColor" />
          <circle cx="18" cy="5.5" r="2.6" fill="currentColor" />
          <circle cx="18" cy="18.5" r="2.6" fill="currentColor" />
          <circle cx="12.5" cy="12" r="1.8" fill="var(--danger)" />
          <path d="M5 12L18 5.5M5 12L18 18.5M18 5.5V18.5" stroke="currentColor" stroke-width="1.4" stroke-opacity=".7" />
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
        <el-tooltip :content="conn.text" placement="bottom">
          <span class="dot" :class="`dot--${conn.cls}`" :aria-label="conn.text" />
        </el-tooltip>

        <el-dropdown trigger="click" :disabled="store.isLoadingPreset.value" @command="(id: string) => store.loadPresetById(id, true)">
          <button type="button" class="pill">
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
          :aria-label="theme === 'dark' ? '切换到浅色' : '切换到深色'"
          :title="theme === 'dark' ? '切换到浅色' : '切换到深色'"
          @click="toggleTheme"
        >
          <Sun v-if="theme === 'dark'" :size="17" :stroke-width="1.9" />
          <Moon v-else :size="17" :stroke-width="1.9" />
        </button>
      </div>
    </div>
  </header>
</template>

<style scoped>
.nav {
  position: fixed;
  inset: 0 0 auto 0;
  height: var(--nav-h);
  z-index: 100;
  background: var(--nav-bg);
  backdrop-filter: saturate(180%) blur(20px);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
  border-bottom: 1px solid var(--hairline);
  transition:
    background-color var(--dur-2) var(--ease),
    border-color var(--dur-2) var(--ease);
}
.nav--immersive {
  background: transparent;
  border-bottom-color: transparent;
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
}
.nav__inner {
  height: 100%;
  max-width: 1440px;
  margin: 0 auto;
  padding: 0 28px;
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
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
}
.tabs {
  display: flex;
  gap: 4px;
}
.tab {
  position: relative;
  padding: 8px 16px;
  font-size: 15px;
  color: var(--text-2);
  border-radius: var(--r-pill);
  transition: color var(--dur-1) var(--ease);
}
.tab:hover {
  color: var(--text);
}
.tab.is-active {
  color: var(--text);
  font-weight: 600;
}
.tab.is-active::after {
  content: '';
  position: absolute;
  left: 50%;
  bottom: -9px;
  width: 18px;
  height: 2px;
  border-radius: 2px;
  background: var(--text);
  transform: translateX(-50%);
}
.tools {
  justify-self: end;
  display: flex;
  align-items: center;
  gap: 10px;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
}
.dot--on {
  background: var(--success);
  box-shadow: 0 0 0 3px var(--success-soft);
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
  height: 32px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 0 14px;
  border-radius: var(--r-pill);
  border: 1px solid var(--hairline-strong);
  background: transparent;
  color: var(--text);
  font-size: 14px;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease);
}
.pill:hover {
  background: var(--bg-hover);
}
.pill__text {
  max-width: 180px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.icon-btn {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid var(--hairline-strong);
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease);
}
.icon-btn:hover {
  background: var(--bg-hover);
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
</style>
