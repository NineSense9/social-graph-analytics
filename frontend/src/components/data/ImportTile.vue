<script setup lang="ts">
/** Import own CSV files, plus the quiet "clear everything" row. */
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CheckCircle2, Upload } from 'lucide-vue-next'
import { datasetApi } from '@/api'
import type { ImportCsvResponse } from '@/types/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { downloadTextFile, formatInt } from '@/utils/formatters'
import UiButton from '@/components/ui/UiButton.vue'
import LatencyPill from '@/components/ui/LatencyPill.vue'
import CsvDropZone from './CsvDropZone.vue'
import { CSV_TEMPLATES } from './presetMeta'

const store = useWorkbenchStore()

const edgesFile = ref<File | null>(null)
const usersFile = ref<File | null>(null)
const clearExisting = ref(true)
const importing = ref(false)
const clearing = ref(false)
const result = ref<ImportCsvResponse | null>(null)

function downloadTemplate(kind: 'users' | 'edges') {
  const t = CSV_TEMPLATES[kind]
  downloadTextFile(t.filename, t.content)
}

async function afterMutation() {
  // Data no longer matches any preset tile
  store.activePresetId.value = ''
  store.notifyGraphMutated()
  await Promise.all([store.refreshSystemOverview(), store.refreshUserOptions()])
}

async function startImport() {
  if (!edgesFile.value) {
    ElMessage.warning('请先选择关系表 edges.csv')
    return
  }
  const fd = new FormData()
  fd.append('edges_file', edgesFile.value)
  if (usersFile.value) fd.append('users_file', usersFile.value)
  fd.append('clear_existing', String(clearExisting.value))
  importing.value = true
  result.value = null
  try {
    result.value = await datasetApi.importCsv(fd)
    edgesFile.value = null
    usersFile.value = null
    await afterMutation()
  } catch {
    // toast handled by the interceptor; files stay selected so the user can retry
  } finally {
    importing.value = false
  }
}

async function clearDatabase() {
  const n = store.stats.value?.node_count ?? 0
  const e = store.stats.value?.edge_count ?? 0
  try {
    await ElMessageBox.confirm(
      `图里的 ${formatInt(n)} 位用户和 ${formatInt(e)} 段关系会全部删除，这一步无法撤销。`,
      '清空数据库？',
      {
        confirmButtonText: '全部清空',
        cancelButtonText: '取消',
        type: 'warning',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }
  clearing.value = true
  try {
    const res = await datasetApi.clearDatabase()
    ElMessage.success(res.message || '数据库已清空')
    result.value = null
    await afterMutation()
  } catch {
    // toast handled by the interceptor
  } finally {
    clearing.value = false
  }
}
</script>

<template>
  <section class="tile import" aria-labelledby="import-title">
    <div class="import__head">
      <h2 id="import-title" class="section-title">导入自己的数据</h2>
      <p class="section-sub">上传 CSV 文件。只有关系表也可以，系统会根据关系自动补齐用户。</p>
    </div>

    <div class="import__zones">
      <CsvDropZone
        v-model="edgesFile"
        title="关系表"
        file-name="edges.csv"
        required
        @template="downloadTemplate('edges')"
      />
      <CsvDropZone
        v-model="usersFile"
        title="用户表"
        file-name="users.csv"
        @template="downloadTemplate('users')"
      />
    </div>

    <div class="import__actions">
      <label class="import__switch">
        <el-switch v-model="clearExisting" />
        <span>
          <span class="import__switch-title">导入前清空现有数据</span>
          <span class="import__switch-sub">
            {{ clearExisting ? '图里只会留下这次导入的内容。' : '新数据会合并进现有的图，相同 ID 的用户会被更新。' }}
          </span>
        </span>
      </label>
      <UiButton variant="primary" size="lg" :loading="importing" :disabled="!edgesFile" @click="startImport">
        <Upload v-if="!importing" :size="18" :stroke-width="2" />
        开始导入
      </UiButton>
    </div>

    <Transition name="result">
      <div v-if="result" class="import__result" role="status" aria-live="polite">
        <CheckCircle2 class="import__result-icon" :size="22" :stroke-width="2" />
        <div class="import__result-body">
          <p class="import__result-title">导入完成</p>
          <p class="import__result-text">
            这次导入了
            <b class="num">{{ formatInt(result.imported_nodes) }}</b> 位用户、
            <b class="num">{{ formatInt(result.imported_edges) }}</b> 段关系，其中
            <b class="num" :class="{ 'is-danger': result.anomaly_count > 0 }">{{ formatInt(result.anomaly_count) }}</b>
            个标注为异常。
          </p>
        </div>
        <LatencyPill :ms="result.elapsed_ms" label="耗时" />
      </div>
    </Transition>

    <div class="import__danger">
      <div>
        <p class="import__danger-title">清空数据库</p>
        <p class="import__danger-sub">删除图里的全部用户和关系，无法撤销。</p>
      </div>
      <UiButton variant="danger" size="sm" :loading="clearing" @click="clearDatabase">清空数据库</UiButton>
    </div>
  </section>
</template>

<style scoped>
.import {
  padding: var(--s-6);
}
.import__head {
  margin-bottom: var(--s-5);
}
.import__zones {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--s-5);
}
.import__actions {
  margin-top: var(--s-5);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s-5);
}
.import__switch {
  display: flex;
  align-items: flex-start;
  gap: var(--s-3);
  cursor: pointer;
}
.import__switch :deep(.el-switch) {
  margin-top: 1px;
}
.import__switch-title {
  display: block;
  font-size: var(--fs-small);
  font-weight: 500;
  color: var(--text);
}
.import__switch-sub {
  display: block;
  font-size: var(--fs-caption);
  color: var(--text-2);
}
.import__result {
  margin-top: var(--s-5);
  display: flex;
  align-items: center;
  gap: var(--s-4);
  padding: var(--s-4) var(--s-5);
  border-radius: var(--r-card);
  background: var(--success-soft);
}
.import__result-icon {
  color: var(--success);
  flex-shrink: 0;
}
.import__result-body {
  flex: 1;
  min-width: 0;
}
.import__result-title {
  font-weight: 600;
  font-size: var(--fs-small);
}
.import__result-text {
  font-size: var(--fs-small);
  color: var(--text-2);
}
.import__result-text b {
  color: var(--text);
  font-weight: 600;
}
.import__result-text b.is-danger {
  color: var(--danger);
}
.result-enter-active,
.result-leave-active {
  transition:
    opacity var(--dur-2) var(--ease),
    transform var(--dur-2) var(--ease);
}
.result-enter-from,
.result-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
.import__danger {
  margin-top: var(--s-6);
  padding-top: var(--s-5);
  border-top: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s-4);
}
.import__danger-title {
  font-size: var(--fs-small);
  font-weight: 500;
}
.import__danger-sub {
  font-size: var(--fs-caption);
  color: var(--text-3);
}

@media (max-width: 860px) {
  .import__zones {
    grid-template-columns: 1fr;
  }
  .import__actions {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
