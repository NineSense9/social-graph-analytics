<script setup lang="ts">
/** Users and relations, one tile, switched with a segmented control. */
import { computed, ref } from 'vue'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { formatInt } from '@/utils/formatters'
import Segmented from '@/components/ui/Segmented.vue'
import UsersTable from './UsersTable.vue'
import EdgesTable from './EdgesTable.vue'

type Tab = 'users' | 'edges'
const store = useWorkbenchStore()
const tab = ref<Tab>('users')
const tabs: Array<{ label: string; value: Tab }> = [
  { label: '用户', value: 'users' },
  { label: '关系', value: 'edges' },
]
const seen = ref<Record<Tab, boolean>>({ users: true, edges: false })
function onTab(v: Tab) {
  seen.value[v] = true
}

const sub = computed(() => {
  const s = store.stats.value
  if (!s) return '浏览、搜索和修改图里的每一个人、每一段关系。'
  return `图里现在有 ${formatInt(s.node_count)} 位用户、${formatInt(s.edge_count)} 段关系。`
})
</script>

<template>
  <section class="tile records" aria-labelledby="records-title">
    <div class="records__head">
      <div>
        <h2 id="records-title" class="section-title">用户和关系</h2>
        <p class="section-sub num">{{ sub }}</p>
      </div>
      <Segmented v-model="tab" :options="tabs" @update:model-value="onTab" />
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
  margin-bottom: var(--s-5);
}
</style>
