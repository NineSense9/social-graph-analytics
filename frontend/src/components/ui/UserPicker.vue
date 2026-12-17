<script setup lang="ts">
/** Searchable person picker over all users (loaded once into the store). */
import { computed } from 'vue'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'

withDefaults(defineProps<{ placeholder?: string; size?: 'default' | 'large' }>(), {
  placeholder: '搜索姓名或 ID',
  size: 'large',
})
const model = defineModel<string>({ default: '' })
const store = useWorkbenchStore()
const users = computed(() => store.userOptions.value)
</script>

<template>
  <el-select
    v-model="model"
    filterable
    clearable
    :size="size"
    :placeholder="placeholder"
    :filter-method="undefined"
    class="user-picker"
    popper-class="user-picker-popper"
  >
    <el-option
      v-for="u in users"
      :key="u.id"
      :value="u.id"
      :label="`${u.nickname || u.id}（${u.id}）`"
    >
      <div class="up-row">
        <PersonAvatar :name="u.nickname || u.id" :dept="u.department" :size="26" :anomaly="u.is_anomaly === 1" />
        <span class="up-name">{{ u.nickname || u.id }}</span>
        <span class="up-meta num">{{ u.id }} · {{ u.department }}</span>
      </div>
    </el-option>
  </el-select>
</template>

<style scoped>
.user-picker {
  width: 100%;
}
.up-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.up-name {
  font-weight: 500;
  color: var(--text);
}
.up-meta {
  margin-left: auto;
  font-size: 13px;
  color: var(--text-3);
}
</style>
