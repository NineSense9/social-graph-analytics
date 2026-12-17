<script setup lang="ts">
import { onMounted } from 'vue'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import PresetTiles from '@/components/data/PresetTiles.vue'
import ImportTile from '@/components/data/ImportTile.vue'
import RecordsTile from '@/components/data/RecordsTile.vue'
import '@/components/data/data-page.css'

const store = useWorkbenchStore()

onMounted(() => {
  // The shell loads these on boot; fill in anything that was missed (e.g. backend came up late)
  if (!store.presets.value.length) store.fetchPresets(true)
  if (!store.stats.value) store.refreshSystemOverview(true)
  if (!store.userOptions.value.length) store.refreshUserOptions()
})
</script>

<template>
  <main class="page data-page">
    <header class="data-page__header">
      <h1 class="page-title">数据管理</h1>
      <p class="page-lede">导入社交网络数据，管理用户和他们之间的关注关系。</p>
    </header>

    <PresetTiles />
    <ImportTile />
    <RecordsTile />
  </main>
</template>

<style scoped>
.data-page {
  display: flex;
  flex-direction: column;
  gap: var(--s-8);
}
.data-page__header {
  margin-bottom: calc(var(--s-5) * -1);
}
</style>
