<script setup lang="ts">
/** Users and relations, one tile, switched with a segmented control. */
import { computed, ref } from 'vue'
import { ChevronDown, Download } from 'lucide-vue-next'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { formatInt } from '@/utils/formatters'
import { downloadServerGraph } from '@/utils/exporters'
import Segmented from '@/components/ui/Segmented.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UsersTable from './UsersTable.vue'
import EdgesTable from './EdgesTable.vue'

type Tab = 'users' | 'edges'
const store = useWorkbenchStore()
const tab = ref<Tab>('users')
const tabs: Array<{ label: string; value: Tab; tourId: string }> = [
  { label: '用户', value: 'users', tourId: 'data-tab-users' },
  { label: '关系', value: 'edges', tourId: 'data-tab-edges' },
]
const seen = ref<Record<Tab, boolean>>({ users: true, edges: false })
const exporting = ref(false)
function onTab(v: Tab) {
  seen.value[v] = true
}
const currentDatasetName = computed(
  () => store.presets.value.find((p) => p.id === store.activePresetId.value)?.name ?? '当前社交网络图谱',
)
async function handleExport(fmt: 'pdf' | 'users_csv' | 'edges_csv') {
  exporting.value = true
  try {
    await downloadServerGraph(fmt, currentDatasetName.value)
  } catch {
    /* toast handled by axios interceptor */
  } finally {
    exporting.value = false
  }
}

const sub = computed(() => {
  const s = store.stats.value
  if (!s) return '浏览、搜索和修改图里的每一个人、每一段关系。'
  return `图里现在有 ${formatInt(s.node_count)} 位用户、${formatInt(s.edge_count)} 段关系。`
})
</script>

<template>
  <section class="tile records" data-tour="data-records" aria-labelledby="records-title">
    <div class="records__head">
      <div>
        <h2 id="records-title" class="section-title">用户和关系</h2>
        <p class="section-sub num">{{ sub }}</p>
      </div>
      <div class="records__tools">
        <el-dropdown trigger="click" @command="handleExport">
          <UiButton variant="secondary" size="sm" :loading="exporting">
            <Download v-if="!exporting" :size="14" :stroke-width="2" />
            <span>导出数据</span>
            <ChevronDown :size="13" :stroke-width="2" />
          </UiButton>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="pdf">导出图谱分析报告（PDF）</el-dropdown-item>
              <el-dropdown-item command="users_csv">导出全量用户表（users.csv）</el-dropdown-item>
              <el-dropdown-item command="edges_csv">导出全量关系表（edges.csv）</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <Segmented v-model="tab" :options="tabs" @update:model-value="onTab" />
      </div>
    </div>
    <!-- Keep each pane alive once opened so filters and page survive switching -->
    <UsersTable v-show="tab === 'users'" />
    <EdgesTable v-if="seen.edges" v-show="tab === 'edges'" />
  </section>
</template>

<style scoped>
.records {
  padding: var(--s-6);
}
.records__head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--s-4);
  flex-wrap: wrap;
  margin-bottom: var(--s-5);
}
.records__tools {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
</style>
