<script setup lang="ts">
import { ref, watch, computed } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { graphApi } from '@/api'
import type { AnomalyType, GraphNode } from '@/types/api'

const props = defineProps<{
  modelValue: boolean
  mode: 'create' | 'edit'
  initialUser?: GraphNode | null
  departments?: string[]
}>()

const emit = defineEmits<{
  'update:modelValue': [val: boolean]
  saved: [user: GraphNode]
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const formRef = ref<FormInstance>()
const submitting = ref(false)

const form = ref({
  id: '',
  username: '',
  nickname: '',
  department: '计算机学院',
  bio: '',
  account_age_days: 365,
  post_count: 20,
  is_anomaly: 0,
  anomaly_type: 'normal' as AnomalyType,
})

const rules: FormRules = {
  id: [
    { required: true, message: '请输入唯一用户 ID（如 U0999）', trigger: 'blur' },
    { min: 2, max: 40, message: '长度需在 2 到 40 个字符之间', trigger: 'blur' },
  ],
  nickname: [{ required: true, message: '请输入用户显示昵称', trigger: 'blur' }],
  department: [{ required: true, message: '请输入或选择所属院系/社群', trigger: 'change' }],
}

const defaultDepts = [
  '计算机学院',
  '数学学院',
  '人工智能学院',
  '电子工程学院',
  '经济管理学院',
  '新闻传播学院',
  '未分组',
]

const deptSuggestions = computed(() => {
  const merged = new Set<string>([...(props.departments || []), ...defaultDepts])
  return Array.from(merged)
})

watch(
  () => [props.modelValue, props.initialUser, props.mode] as const,
  ([open]) => {
    if (!open) return
    if (props.mode === 'edit' && props.initialUser) {
      const u = props.initialUser
      form.value = {
        id: u.id,
        username: u.username || u.id,
        nickname: u.nickname || u.id,
        department: u.department || '未分组',
        bio: u.bio || '',
        account_age_days: u.account_age_days ?? 365,
        post_count: u.post_count ?? 20,
        is_anomaly: u.is_anomaly ?? 0,
        anomaly_type: (u.anomaly_type as AnomalyType) || 'normal',
      }
    } else {
      const randNum = String(Math.floor(1000 + Math.random() * 8999))
      form.value = {
        id: `U${randNum}`,
        username: `user_${randNum}`,
        nickname: '',
        department: props.departments?.[0] || '计算机学院',
        bio: '',
        account_age_days: 180,
        post_count: 15,
        is_anomaly: 0,
        anomaly_type: 'normal',
      }
    }
    formRef.value?.clearValidate()
  },
  { immediate: true }
)

function handleAnomalyFlagChange(val: string | number | boolean | undefined) {
  if (Number(val) === 0) {
    form.value.anomaly_type = 'normal'
  } else if (form.value.anomaly_type === 'normal') {
    form.value.anomaly_type = 'spammer'
  }
}

async function handleSubmit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    let savedUser: GraphNode
    if (props.mode === 'create') {
      savedUser = await graphApi.createUser({
        id: form.value.id.trim(),
        username: form.value.username.trim() || form.value.id.trim(),
        nickname: form.value.nickname.trim(),
        department: form.value.department.trim() || '未分组',
        bio: form.value.bio.trim(),
        account_age_days: form.value.account_age_days,
        post_count: form.value.post_count,
        is_anomaly: form.value.is_anomaly,
        anomaly_type: form.value.is_anomaly === 1 ? form.value.anomaly_type : 'normal',
      })
      ElMessage.success(`已创建用户节点 ${savedUser.nickname} (${savedUser.id})`)
    } else {
      savedUser = await graphApi.updateUser(form.value.id, {
        username: form.value.username.trim() || form.value.id,
        nickname: form.value.nickname.trim(),
        department: form.value.department.trim() || '未分组',
        bio: form.value.bio.trim(),
        account_age_days: form.value.account_age_days,
        post_count: form.value.post_count,
        is_anomaly: form.value.is_anomaly,
        anomaly_type: form.value.is_anomaly === 1 ? form.value.anomaly_type : 'normal',
      })
      ElMessage.success(`已保存节点 ${savedUser.nickname} (${savedUser.id}) 的属性修改`)
    }
    visible.value = false
    emit('saved', savedUser)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    :title="mode === 'create' ? '新增社交用户节点' : `编辑节点属性 — ${form.id}`"
    width="520px"
    destroy-on-close
  >
    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-width="96px"
      label-position="left"
    >
      <el-form-item label="用户 ID" prop="id">
        <el-input
          v-model="form.id"
          :disabled="mode === 'edit'"
          placeholder="唯一主键，如 U0999…"
          autocomplete="off"
          spellcheck="false"
        />
      </el-form-item>

      <el-form-item label="显示昵称" prop="nickname">
        <el-input
          v-model="form.nickname"
          placeholder="输入用户姓名或昵称，如 林宇…"
          autocomplete="off"
        />
      </el-form-item>

      <el-form-item label="账号标识" prop="username">
        <el-input
          v-model="form.username"
          placeholder="选填，如 lin_yu…"
          autocomplete="off"
          spellcheck="false"
        />
      </el-form-item>

      <el-form-item label="院系 / 社群" prop="department">
        <el-select
          v-model="form.department"
          filterable
          allow-create
          default-first-option
          placeholder="选择或输入社群分组…"
          style="width: 100%"
        >
          <el-option
            v-for="dept in deptSuggestions"
            :key="dept"
            :label="dept"
            :value="dept"
          />
        </el-select>
      </el-form-item>

      <div class="form-row-2">
        <el-form-item label="注册天数" prop="account_age_days">
          <el-input-number
            v-model="form.account_age_days"
            :min="0"
            :max="10000"
            controls-position="right"
            style="width: 100%"
          />
        </el-form-item>

        <el-form-item label="发帖动态数" prop="post_count">
          <el-input-number
            v-model="form.post_count"
            :min="0"
            :max="100000"
            controls-position="right"
            style="width: 100%"
          />
        </el-form-item>
      </div>

      <el-form-item label="真实标签" prop="is_anomaly">
        <el-radio-group v-model="form.is_anomaly" @change="handleAnomalyFlagChange">
          <el-radio :value="0">正常用户 (0)</el-radio>
          <el-radio :value="1">异常样本 (1)</el-radio>
        </el-radio-group>
      </el-form-item>

      <el-form-item v-if="form.is_anomaly === 1" label="异常类型" prop="anomaly_type">
        <el-select v-model="form.anomaly_type" style="width: 100%">
          <el-option label="刷粉营销号 (spammer)" value="spammer" />
          <el-option label="水军互关团伙 (clique)" value="clique" />
          <el-option label="跨社群随机机器号 (random_bot)" value="random_bot" />
        </el-select>
      </el-form-item>

      <el-form-item label="个人简介" prop="bio">
        <el-input
          v-model="form.bio"
          type="textarea"
          :rows="2"
          maxlength="200"
          show-word-limit
          placeholder="输入用户简介说明…"
        />
      </el-form-item>
    </el-form>

    <template #footer>
      <div class="dialog-footer">
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="handleSubmit">
          {{ mode === 'create' ? '创建节点' : '保存修改' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.form-row-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
