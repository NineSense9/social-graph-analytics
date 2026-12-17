<script setup lang="ts">
defineProps<{ title: string; text?: string }>()
</script>

<template>
  <div class="empty">
    <div class="empty__icon"><slot name="icon" /></div>
    <p class="empty__title">{{ title }}</p>
    <p v-if="text" class="empty__text">{{ text }}</p>
    <div class="empty__actions"><slot /></div>
  </div>
</template>

<style scoped>
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 8px;
  padding: var(--s-7) var(--s-5);
}
.empty__icon {
  color: var(--text-3);
  margin-bottom: 4px;
}
.empty__title {
  font-size: 19px;
  font-weight: 600;
}
.empty__text {
  max-width: 44ch;
  color: var(--text-2);
  font-size: var(--fs-small);
}
.empty__actions {
  margin-top: 12px;
  display: flex;
  gap: 10px;
}
</style>
