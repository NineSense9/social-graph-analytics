<script setup lang="ts">
/** Create one relation between two existing users. */
import { reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { ArrowDown, ArrowUpDown } from 'lucide-vue-next'
import { graphApi } from '@/api'
import type { GraphEdge } from '@/types/api'
import UiButton from '@/components/ui/UiButton.vue'
import Segmented from '@/components/ui/Segmented.vue'
import UserPicker from '@/components/ui/UserPicker.vue'

const props = defineProps<{ presetSource?: string }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ saved: [edge: GraphEdge] }>()

type RelType = 'FOLLOWS' | 'FRIEND'
const form = reactive({
  source: '',
  target: '',
  relation_type: 'FOLLOWS' as RelType,
  weight: 1 as number | undefined,
})
const typeOptions: Array<{ label: string; value: RelType }> = [
  { label: '关注', value: 'FOLLOWS' },
  { label: '好友', value: 'FRIEND' },
]
const saving = ref(false)
const error = ref('')

watch(open, (v) => {
  if (!v) return
  form.source = props.presetSource ?? ''
  form.target = ''
  form.relation_type = 'FOLLOWS'
  form.weight = 1
  error.value = ''
})
watch(
  () => [form.source, form.target],
  () => {
    error.value = ''
  },
)

function swap() {
  const s = form.source
  form.source = form.target
  form.target = s
}

async function submit() {
  if (!form.source || !form.target) {
    error.value = '请选好起点和终点两个人'
    return
  }
  if (form.source === form.target) {
    error.value = '起点和终点不能是同一个人'
    return
  }
  saving.value = true
  try {
    const res = await graphApi.createEdge({
      source: form.source,
      target: form.target,
      relation_type: form.relation_type,
      weight: form.weight ?? 1,
    })
    ElMessage.success('关系已建立')
    emit('saved', res)
    open.value = false
  } catch {
    // toast handled by the interceptor
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog v-model="open" title="新建关系" width="520px" align-center class="data-form-dialog">
    <div class="ef">
      <div class="ef__pair">
        <label class="ef__label">起点</label>
        <UserPicker v-model="form.source" size="large" placeholder="搜索姓名或 ID" />
        <div class="ef__between">
          <span class="ef__arrow" aria-hidden="true"><ArrowDown :size="16" :stroke-width="2" /></span>
          <span class="ef__between-text">{{ form.relation_type === 'FRIEND' ? '互为好友' : '起点关注终点' }}</span>
          <button type="button" class="ef__swap" @click="swap">
            <ArrowUpDown :size="14" :stroke-width="2" />
            对调
          </button>
        </div>
        <label class="ef__label">终点</label>
        <UserPicker v-model="form.target" size="large" placeholder="搜索姓名或 ID" />
      </div>

      <div class="ef__row">
        <div class="ef__field">
          <label class="ef__label">关系类型</label>
          <Segmented v-model="form.relation_type" :options="typeOptions" />
        </div>
        <div class="ef__field">
          <label class="ef__label">互动权重</label>
          <el-input-number v-model="form.weight" :min="0" :max="100" :step="0.1" :precision="2" :controls="false" class="ef__weight" />
        </div>
      </div>

      <p v-if="error" class="ef__error" role="alert">{{ error }}</p>
    </div>
    <template #footer>
      <div class="ef__footer">
        <UiButton variant="secondary" @click="open = false">取消</UiButton>
        <UiButton variant="primary" :loading="saving" @click="submit">建立关系</UiButton>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.ef {
  display: flex;
  flex-direction: column;
  gap: var(--s-5);
}
.ef__pair {
  display: flex;
  flex-direction: column;
}
.ef__label {
  display: block;
  font-size: var(--fs-caption);
  font-weight: 500;
  color: var(--text-2);
  margin-bottom: 6px;
}
.ef__between {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: var(--s-3) 0 var(--s-3) 10px;
}
.ef__arrow {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--accent-soft);
  color: var(--accent);
}
.ef__between-text {
  font-size: var(--fs-caption);
  color: var(--text-2);
}
.ef__swap {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 12px;
  border: 0;
  border-radius: var(--r-pill);
  background: transparent;
  color: var(--accent);
  font-size: var(--fs-caption);
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease);
}
.ef__swap:hover {
  background: var(--accent-soft);
}
.ef__row {
  display: flex;
  gap: var(--s-5);
  align-items: flex-start;
}
.ef__field {
  display: flex;
  flex-direction: column;
}
.ef__weight {
  width: 140px;
}
.ef__weight :deep(.el-input__inner) {
  text-align: left;
  font-variant-numeric: tabular-nums;
}
.ef__error {
  font-size: var(--fs-small);
  color: var(--danger);
}
.ef__footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--s-2);
}
</style>
