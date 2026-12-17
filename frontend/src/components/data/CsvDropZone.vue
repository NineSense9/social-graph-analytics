<script setup lang="ts">
/** One CSV drop area: drag or pick a single .csv file, shows the chosen file inline. */
import { ref, watch } from 'vue'
import { ElMessage, genFileId } from 'element-plus'
import type { UploadFile, UploadInstance, UploadRawFile } from 'element-plus'
import { Download, FileCheck2, FileSpreadsheet, X } from 'lucide-vue-next'

defineProps<{
  title: string
  fileName: string
  required?: boolean
}>()
const emit = defineEmits<{ template: [] }>()
const model = defineModel<File | null>({ default: null })
const uploadRef = ref<UploadInstance>()

function onChange(file: UploadFile) {
  const raw = file.raw
  if (!raw) return
  if (!/\.csv$/i.test(raw.name)) {
    ElMessage.warning('请选择 .csv 格式的文件')
    uploadRef.value?.clearFiles()
    model.value = null
    return
  }
  model.value = raw
}

function onExceed(files: File[]) {
  // limit=1: a new pick replaces the current file instead of being rejected
  uploadRef.value?.clearFiles()
  const next = files[0] as UploadRawFile
  next.uid = genFileId()
  uploadRef.value?.handleStart(next)
}

function remove() {
  uploadRef.value?.clearFiles()
  model.value = null
}

watch(model, (v) => {
  if (!v) uploadRef.value?.clearFiles()
})

function sizeText(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}
</script>

<template>
  <div class="zone" :class="{ 'has-file': !!model }">
    <el-upload
      ref="uploadRef"
      drag
      accept=".csv"
      :auto-upload="false"
      :limit="1"
      :show-file-list="false"
      :on-change="onChange"
      :on-exceed="onExceed"
    >
      <div class="zone__body">
        <span class="zone__icon" aria-hidden="true">
          <FileCheck2 v-if="model" :size="22" :stroke-width="1.8" />
          <FileSpreadsheet v-else :size="22" :stroke-width="1.8" />
        </span>
        <div class="zone__head">
          <span class="zone__title">{{ title }}</span>
          <span class="zone__tag" :class="{ 'is-required': required }">{{ required ? '必填' : '选填' }}</span>
        </div>
        <template v-if="model">
          <div class="zone__file">
            <span class="zone__name">{{ model.name }}</span>
            <span class="zone__size num">{{ sizeText(model.size) }}</span>
            <button type="button" class="zone__remove" aria-label="移除文件" @click.stop="remove">
              <X :size="14" :stroke-width="2" />
            </button>
          </div>
          <span class="zone__hint">再拖一个文件进来可以替换</span>
        </template>
        <template v-else>
          <span class="zone__code num">{{ fileName }}</span>
          <span class="zone__hint">拖到这里，或点击选择文件</span>
        </template>
      </div>
    </el-upload>
    <button type="button" class="zone__template" @click="emit('template')">
      <Download :size="14" :stroke-width="2" />
      下载 {{ fileName }} 模板
    </button>
  </div>
</template>

<style scoped>
.zone {
  display: flex;
  flex-direction: column;
  gap: var(--s-2);
  min-width: 0;
}
.zone :deep(.el-upload),
.zone :deep(.el-upload-dragger) {
  width: 100%;
}
.zone :deep(.el-upload-dragger) {
  padding: var(--s-6) var(--s-5);
  transition:
    border-color var(--dur-1) var(--ease),
    background-color var(--dur-1) var(--ease);
}
.zone.has-file :deep(.el-upload-dragger) {
  border-style: solid !important;
  border-color: var(--success) !important;
  background: var(--success-soft) !important;
}
.zone__body {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  min-height: 132px;
  justify-content: center;
}
.zone__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: var(--bg-active);
  color: var(--text-2);
  margin-bottom: 6px;
}
.has-file .zone__icon {
  background: var(--success);
  color: var(--bg-raised);
}
.zone__head {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.zone__title {
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--text);
}
.zone__tag {
  font-size: var(--fs-caption);
  font-weight: 500;
  padding: 1px 8px;
  border-radius: var(--r-pill);
  background: var(--bg-active);
  color: var(--text-2);
}
.zone__tag.is-required {
  background: var(--accent-soft);
  color: var(--accent);
}
.zone__code {
  font-size: var(--fs-small);
  color: var(--text-2);
}
.zone__hint {
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.zone__file {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: 100%;
  font-size: var(--fs-small);
}
.zone__name {
  color: var(--text);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.zone__size {
  color: var(--text-2);
  flex-shrink: 0;
}
.zone__remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 0;
  background: var(--bg-active);
  color: var(--text-2);
  cursor: pointer;
  flex-shrink: 0;
  transition:
    background-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease);
}
.zone__remove:hover {
  background: var(--danger-soft);
  color: var(--danger);
}
.zone__template {
  align-self: center;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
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
.zone__template:hover {
  background: var(--accent-soft);
}
</style>
