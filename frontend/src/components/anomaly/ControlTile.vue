<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElOption, ElSelect, ElSlider } from 'element-plus'
import { ChevronDown, Play, Syringe } from 'lucide-vue-next'
import AnomalyGlyph from '@/components/ui/AnomalyGlyph.vue'
import UiButton from '@/components/ui/UiButton.vue'
import InjectPanel from './InjectPanel.vue'
import { ANOMALY_TYPES } from '@/utils/palette'
import { formatInt } from '@/utils/formatters'
import type { DetectionMethodId, InjectAnomalyResponse, SystemStats } from '@/types/api'
import { METHODS, TYPE_KEYS } from './anomalyMeta'

const props = defineProps<{
  stats: SystemStats | null
  datasetName: string
  running: boolean
  defaultContamination: number
}>()
const emit = defineEmits<{ run: []; injected: [res: InjectAnomalyResponse]; 'touch-contamination': [] }>()

const contamination = defineModel<number>('contamination', { required: true })
const primaryMethod = defineModel<DetectionMethodId>('primaryMethod', { required: true })

const injectOpen = ref(false)

const nodeCount = computed(() => props.stats?.node_count ?? 0)
const anomalyCount = computed(() => props.stats?.anomaly_count ?? 0)
const breakdown = computed(() => props.stats?.anomaly_breakdown)
const isEmpty = computed(() => props.stats !== null && nodeCount.value === 0)

const contaminationPct = computed({
  get: () => Math.round(contamination.value * 1000) / 10,
  set: (v: number) => {
    contamination.value = v / 100
    emit('touch-contamination')
  },
})

function onInjected(res: InjectAnomalyResponse) {
  injectOpen.value = false
  emit('injected', res)
}
</script>

<template>
  <section class="ctl tile" aria-label="数据与检测设置">
    <div class="ctl__grid">
      <div class="ctl__data">
        <h2 class="tile-title">当前数据</h2>
        <p class="ctl__dataset">{{ datasetName }}</p>
        <p class="ctl__counts">
          <span class="num">{{ formatInt(nodeCount) }}</span> 个账号 ·
          <span class="num">{{ formatInt(stats?.edge_count ?? 0) }}</span> 段关注关系 · 已知异常
          <span class="num ctl__anom">{{ formatInt(anomalyCount) }}</span> 个
        </p>
        <ul class="ctl__types">
          <li v-for="k in TYPE_KEYS" :key="k" class="ctl__type">
            <AnomalyGlyph :type="k" detail="icon" :size="28" :play="false" />
            <span class="ctl__type-label">{{ ANOMALY_TYPES[k].label }}</span>
            <span class="ctl__type-count num">{{ breakdown?.[k] ?? 0 }}</span>
          </li>
        </ul>
      </div>

      <div class="ctl__run">
        <h2 class="tile-title">检测设置</h2>
        <div class="ctl__setting">
          <div class="ctl__setting-head">
            <span>预计异常占比</span>
            <span class="num ctl__setting-val">{{ contaminationPct.toFixed(1) }}%</span>
          </div>
          <ElSlider
            v-model="contaminationPct"
            :min="1"
            :max="20"
            :step="0.1"
            :show-tooltip="false"
            :disabled="running"
          />
          <p class="ctl__hint">
            默认取已知异常的比例
            <span class="num">{{ (defaultContamination * 100).toFixed(1) }}%</span>，每种算法会标出这么多账号。
          </p>
        </div>
        <div class="ctl__setting ctl__setting--inline">
          <span class="ctl__setting-head">排行按哪种算法</span>
          <ElSelect v-model="primaryMethod" :disabled="running" class="ctl__select">
            <ElOption v-for="m in METHODS" :key="m.id" :label="m.name" :value="m.id" />
          </ElSelect>
        </div>
        <div class="ctl__actions">
          <UiButton
            variant="secondary"
            :disabled="running || isEmpty"
            :aria-expanded="injectOpen"
            @click="injectOpen = !injectOpen"
          >
            <Syringe :size="16" :stroke-width="2" />
            注入异常账号
            <ChevronDown :size="16" :stroke-width="2" class="ctl__chev" :class="{ 'is-open': injectOpen }" />
          </UiButton>
          <UiButton variant="primary" :loading="running" :disabled="isEmpty" @click="emit('run')">
            <Play v-if="!running" :size="16" :stroke-width="2" />
            {{ running ? '正在检测…' : '运行检测' }}
          </UiButton>
        </div>
      </div>
    </div>

    <InjectPanel v-if="injectOpen" :node-count="nodeCount" @done="onInjected" @cancel="injectOpen = false" />
  </section>
</template>

<style scoped>
.ctl {
  padding: var(--s-6);
}
.ctl__grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}
.ctl__data {
  padding-right: var(--s-6);
}
.ctl__run {
  padding-left: var(--s-6);
  border-left: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  gap: var(--s-4);
}
.ctl__dataset {
  margin-top: var(--s-4);
  font-size: var(--fs-h2);
  font-weight: 700;
  letter-spacing: var(--track-tight);
  line-height: 1.15;
}
.ctl__counts {
  margin-top: var(--s-2);
  font-size: var(--fs-small);
  color: var(--text-2);
}
.ctl__anom {
  color: var(--danger);
  font-weight: 600;
}
.ctl__types {
  list-style: none;
  margin: var(--s-5) 0 0;
  padding: 0;
  display: grid;
  gap: var(--s-2);
}
.ctl__type {
  display: grid;
  grid-template-columns: 28px 1fr auto;
  align-items: center;
  gap: var(--s-3);
  padding: 10px 0;
  border-top: 1px solid var(--hairline);
}
.ctl__type:first-child {
  border-top: 0;
}
.ctl__type-label {
  font-size: var(--fs-body);
}
.ctl__type-count {
  font-size: var(--fs-h3);
  font-weight: 600;
}
.ctl__setting {
  display: grid;
  gap: 2px;
}
.ctl__setting--inline {
  grid-template-columns: 1fr auto;
  align-items: center;
  gap: var(--s-4);
}
.ctl__setting-head {
  display: flex;
  justify-content: space-between;
  font-size: var(--fs-small);
  color: var(--text-2);
}
.ctl__setting-val {
  color: var(--text);
  font-weight: 600;
}
.ctl__hint {
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.ctl__select {
  width: 240px;
}
.ctl__actions {
  margin-top: auto;
  padding-top: var(--s-2);
  display: flex;
  justify-content: flex-end;
  gap: var(--s-3);
  flex-wrap: wrap;
}
.ctl__chev {
  transition: transform var(--dur-1) var(--ease);
}
.ctl__chev.is-open {
  transform: rotate(180deg);
}
@media (max-width: 900px) {
  .ctl__grid {
    grid-template-columns: 1fr;
  }
  .ctl__data {
    padding-right: 0;
    padding-bottom: var(--s-5);
  }
  .ctl__run {
    padding-left: 0;
    padding-top: var(--s-5);
    border-left: 0;
    border-top: 1px solid var(--hairline);
  }
}
</style>
