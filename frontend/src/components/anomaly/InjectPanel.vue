<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElInputNumber, ElMessage, ElSlider } from 'element-plus'
import AnomalyGlyph from '@/components/ui/AnomalyGlyph.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { anomalyApi } from '@/api'
import { ANOMALY_TYPES, type AnomalyTypeKey } from '@/utils/palette'
import type { InjectAnomalyResponse } from '@/types/api'
import { TYPE_KEYS } from './anomalyMeta'

const props = defineProps<{ nodeCount: number }>()
const emit = defineEmits<{ done: [res: InjectAnomalyResponse]; cancel: [] }>()

const ratioPct = ref(6)
const weights = ref<Record<AnomalyTypeKey, number>>({ spammer: 0.4, clique: 0.35, random_bot: 0.25 })
const seed = ref<number | undefined>(42)
const submitting = ref(false)

const weightSum = computed(() => TYPE_KEYS.reduce((s, k) => s + weights.value[k], 0))

/** Rough preview only — the backend decides the exact numbers. */
const preview = computed(() => {
  const total = Math.max(1, Math.round((ratioPct.value / 100) * Math.max(props.nodeCount, 0)))
  const sum = weightSum.value || 1
  return {
    total,
    parts: TYPE_KEYS.map((k) => ({ key: k, share: weights.value[k] / sum })),
  }
})

async function submit() {
  if (weightSum.value <= 0) {
    ElMessage.warning('三类异常的比例不能都为 0')
    return
  }
  submitting.value = true
  try {
    const res = await anomalyApi.inject({
      ratio: ratioPct.value / 100,
      spammer_weight: weights.value.spammer,
      clique_weight: weights.value.clique,
      random_bot_weight: weights.value.random_bot,
      seed: seed.value ?? undefined,
    })
    ElMessage.success({ message: res.message, duration: 3600 })
    emit('done', res)
  } catch {
    /* toast handled by interceptor */
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="inject">
    <div class="inject__row">
      <div class="inject__label">
        <span>注入比例</span>
        <span class="inject__value num">{{ ratioPct }}%</span>
      </div>
      <ElSlider v-model="ratioPct" :min="3" :max="15" :step="1" :show-tooltip="false" />
      <p class="inject__hint">
        按当前 <span class="num">{{ nodeCount }}</span> 个账号计算，大约会加入
        <span class="num">{{ preview.total }}</span> 个异常账号。
      </p>
    </div>

    <div class="inject__weights">
      <div v-for="k in TYPE_KEYS" :key="k" class="inject__weight">
        <div class="inject__label">
          <span class="inject__type">
            <AnomalyGlyph :type="k" detail="icon" :size="20" :play="false" />
            {{ ANOMALY_TYPES[k].label }}
          </span>
          <span class="inject__value num">{{ weights[k].toFixed(2) }}</span>
        </div>
        <ElSlider v-model="weights[k]" :min="0" :max="1" :step="0.05" :show-tooltip="false" />
      </div>
    </div>

    <div class="inject__foot">
      <label class="inject__seed">
        <span>随机种子</span>
        <ElInputNumber v-model="seed" :min="0" :max="999999" :step="1" controls-position="right" size="small" />
      </label>
      <div class="inject__actions">
        <UiButton variant="ghost" size="sm" @click="emit('cancel')">收起</UiButton>
        <UiButton variant="accent" size="sm" :loading="submitting" @click="submit">注入</UiButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.inject {
  display: grid;
  gap: var(--s-5);
  padding-top: var(--s-5);
  margin-top: var(--s-5);
  border-top: 1px solid var(--hairline);
}
.inject__label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s-3);
  font-size: var(--fs-small);
  color: var(--text-2);
}
.inject__value {
  color: var(--text);
  font-weight: 600;
}
.inject__hint {
  margin-top: 2px;
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.inject__weights {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--s-5);
}
.inject__type {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--text);
}
.inject__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s-4);
  flex-wrap: wrap;
}
.inject__seed {
  display: inline-flex;
  align-items: center;
  gap: var(--s-3);
  font-size: var(--fs-small);
  color: var(--text-2);
}
.inject__seed :deep(.el-input-number) {
  width: 120px;
}
.inject__actions {
  display: flex;
  gap: var(--s-2);
}
@media (max-width: 720px) {
  .inject__weights {
    grid-template-columns: 1fr;
  }
}
</style>
