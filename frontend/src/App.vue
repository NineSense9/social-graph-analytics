<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import AppNav from '@/components/AppNav.vue'
import SpotlightTour from '@/components/SpotlightTour.vue'
import { useWorkbenchStore } from '@/stores/workbenchStore'

const store = useWorkbenchStore()
let timer: ReturnType<typeof setInterval> | null = null

onMounted(async () => {
  await Promise.all([store.refreshSystemOverview(true), store.fetchPresets(true), store.refreshUserOptions()])
  timer = setInterval(() => store.refreshSystemOverview(true), 20000)
})
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <AppNav />
  <SpotlightTour />
  <router-view v-slot="{ Component, route }">
    <transition name="page" mode="out-in">
      <component :is="Component" :key="route.path" />
    </transition>
  </router-view>
</template>

<style>
.page-enter-active,
.page-leave-active {
  transition:
    opacity var(--dur-2) var(--ease),
    transform var(--dur-2) var(--ease);
}
.page-enter-from {
  opacity: 0;
  transform: translateY(8px);
}
.page-leave-to {
  opacity: 0;
}
</style>
