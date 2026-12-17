<script setup lang="ts">
/** Create / edit one user. ID is fixed once the user exists. */
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import { graphApi } from '@/api'
import type { GraphNode } from '@/types/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { ANOMALY_TYPES, deptColorVar, type AnomalyTypeKey } from '@/utils/palette'
import UiButton from '@/components/ui/UiButton.vue'
import Segmented from '@/components/ui/Segmented.vue'

const props = defineProps<{ user: GraphNode | null }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ saved: [user: GraphNode, mode: 'create' | 'edit'] }>()

const store = useWorkbenchStore()
const isEdit = computed(() => !!props.user)
const formRef = ref<FormInstance>()
const saving = ref(false)

type Nature = 'normal' | 'anomaly'
const form = reactive({
  id: '',
  username: '',
  nickname: '',
  department: '',
  bio: '',
  account_age_days: 365 as number | undefined,
  post_count: 20 as number | undefined,
  nature: 'normal' as Nature,
  anomaly_type: 'spammer' as AnomalyTypeKey,
})

const natureOptions: Array<{ label: string; value: Nature }> = [
  { label: '真实用户', value: 'normal' },
  { label: '异常账号', value: 'anomaly' },
]
const typeOptions = (Object.keys(ANOMALY_TYPES) as AnomalyTypeKey[]).map((k) => ({
  label: ANOMALY_TYPES[k].label,
  value: k,
}))

const departments = computed(() => {
  const list = (store.stats.value?.departments ?? []).map((d) => d.name)
  if (form.department && !list.includes(form.department)) list.push(form.department)
  return list
})

function reset() {
  const u = props.user
  form.id = u?.id ?? ''
  form.username = u?.username ?? ''
  form.nickname = u?.nickname ?? ''
  form.department = u?.department ?? store.stats.value?.departments?.[0]?.name ?? ''
  form.bio = u?.bio ?? ''
  form.account_age_days = u?.account_age_days ?? 365
  form.post_count = u?.post_count ?? 20
  form.nature = u?.is_anomaly === 1 ? 'anomaly' : 'normal'
  form.anomaly_type =
    u && u.anomaly_type in ANOMALY_TYPES ? (u.anomaly_type as AnomalyTypeKey) : 'spammer'
  formRef.value?.clearValidate()
}

watch(open, (v) => {
  if (v) reset()
})

const rules: FormRules = {
  id: [
    { required: true, message: '请填写用户 ID', trigger: 'blur' },
    {
      pattern: /^[A-Za-z0-9_-]+$/,
      message: '只能使用字母、数字、下划线和短横线',
      trigger: 'blur',
    },
    {
      validator: (_rule, value: string, cb) => {
        if (!isEdit.value && store.userOptions.value.some((u) => u.id === value.trim())) {
          cb(new Error('这个 ID 已经被占用了'))
        } else cb()
      },
      trigger: 'blur',
    },
  ],
  nickname: [{ required: true, message: '请填写昵称', trigger: 'blur' }],
}

async function submit() {
  if (!formRef.value) return
  const ok = await formRef.value.validate().catch(() => false)
  if (!ok) return
  const body = {
    username: form.username.trim() || undefined,
    nickname: form.nickname.trim(),
    department: form.department.trim() || undefined,
    bio: form.bio.trim(),
    account_age_days: form.account_age_days ?? 365,
    post_count: form.post_count ?? 0,
    is_anomaly: form.nature === 'anomaly' ? 1 : 0,
    anomaly_type: form.nature === 'anomaly' ? form.anomaly_type : ('normal' as const),
  }
  saving.value = true
  try {
    if (isEdit.value && props.user) {
      const res = await graphApi.updateUser(props.user.id, body)
      ElMessage.success(`已保存「${res.nickname || res.id}」的资料`)
      emit('saved', res, 'edit')
    } else {
      const res = await graphApi.createUser({ id: form.id.trim(), ...body })
      ElMessage.success(`已新建用户「${res.nickname || res.id}」`)
      emit('saved', res, 'create')
    }
    open.value = false
  } catch {
    // toast handled by the interceptor; keep the dialog open so nothing is lost
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="open"
    :title="isEdit ? '编辑用户' : '新建用户'"
    width="620px"
    align-center
    class="data-form-dialog"
  >
    <el-form
      ref="formRef"
      class="uf"
      :model="form"
      :rules="rules"
      label-position="top"
      hide-required-asterisk
      @submit.prevent="submit"
    >
      <div class="uf__grid">
        <el-form-item label="用户 ID" prop="id">
          <el-input v-model="form.id" :disabled="isEdit" placeholder="例如 U0999" maxlength="40" />
        </el-form-item>
        <el-form-item label="昵称" prop="nickname">
          <el-input v-model="form.nickname" placeholder="例如 林宇" maxlength="40" />
        </el-form-item>
        <el-form-item label="用户名">
          <el-input v-model="form.username" placeholder="不填则与 ID 相同" maxlength="40" />
        </el-form-item>
        <el-form-item label="院系 / 社群">
          <el-select
            v-model="form.department"
            filterable
            allow-create
            default-first-option
            placeholder="选择或输入新的院系"
            size="large"
            class="uf__full"
          >
            <el-option v-for="d in departments" :key="d" :value="d" :label="d">
              <span class="uf__dept">
                <i class="uf__dot" :style="{ background: deptColorVar(d) }" />
                {{ d }}
              </span>
            </el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="个人简介" class="uf__span">
          <el-input
            v-model="form.bio"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 4 }"
            placeholder="一句话介绍这个人"
            maxlength="120"
          />
        </el-form-item>
        <el-form-item label="注册天数">
          <el-input-number v-model="form.account_age_days" :min="0" :max="100000" :controls="false" class="uf__full" />
        </el-form-item>
        <el-form-item label="发帖数">
          <el-input-number v-model="form.post_count" :min="0" :max="1000000" :controls="false" class="uf__full" />
        </el-form-item>
        <el-form-item label="真实身份" class="uf__span">
          <div class="uf__nature">
            <Segmented v-model="form.nature" :options="natureOptions" size="sm" />
            <Segmented v-if="form.nature === 'anomaly'" v-model="form.anomaly_type" :options="typeOptions" size="sm" />
          </div>
          <p class="uf__help">这个标签只用来评估检测算法找得准不准，不会参与检测本身。</p>
        </el-form-item>
      </div>
    </el-form>
    <template #footer>
      <div class="uf__footer">
        <UiButton variant="secondary" @click="open = false">取消</UiButton>
        <UiButton variant="primary" :loading="saving" @click="submit">
          {{ isEdit ? '保存修改' : '创建用户' }}
        </UiButton>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.uf__grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  column-gap: var(--s-4);
}
.uf__span {
  grid-column: 1 / -1;
}
.uf__full {
  width: 100%;
}
.uf :deep(.el-form-item) {
  margin-bottom: var(--s-4);
}
.uf :deep(.el-form-item__label) {
  font-size: var(--fs-caption);
  font-weight: 500;
  color: var(--text-2);
  line-height: 1.4;
  margin-bottom: 6px;
}
.uf :deep(.el-input-number .el-input__inner) {
  text-align: left;
  font-variant-numeric: tabular-nums;
}
.uf__dept {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.uf__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.uf__nature {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s-2);
}
.uf__help {
  width: 100%;
  margin-top: 6px;
  font-size: var(--fs-caption);
  color: var(--text-3);
  line-height: 1.5;
}
.uf__footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--s-2);
}
</style>
