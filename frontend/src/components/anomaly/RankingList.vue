<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Download } from 'lucide-vue-next'
import AnomalyGlyph from '@/components/ui/AnomalyGlyph.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import Segmented from '@/components/ui/Segmented.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { exportAnomalyRankingsCsv } from '@/utils/exporters'
import { ANOMALY_TYPES, deptColorVar, type AnomalyTypeKey } from '@/utils/palette'
import type { AnomalyRankingItem, DetectAnomalyResponse } from '@/types/api'
import { METHOD_BY_ID, METHODS, score2 } from './anomalyMeta'

const props = defineProps<{ result: DetectAnomalyResponse }>()
const router = useRouter()

type Filter = 'all' | 'TP' | 'FP' | 'FN'
const filter = ref<Filter>('all')
const showAll = ref(false)
const LIMIT = 20

const hasGT = computed(() => props.result.has_ground_truth)
const primary = computed(() => METHOD_BY_ID[props.result.primary_method])
const ranked = computed(() => props.result.rankings ?? [])
const methodCols = computed(() =>
  METHODS.filter((m) => props.result.method_results.some((r) => r.method === m.id)),
)

function countTag(tag: string) {
  return ranked.value.filter((r) => r.eval_tag === tag).length
}

const filterOptions = computed(() => [
  { label: `全部 ${ranked.value.length}`, value: 'all' as Filter },
  { label: `命中 ${countTag('TP')}`, value: 'TP' as Filter },
  { label: `误报 ${countTag('FP')}`, value: 'FP' as Filter },
  { label: `漏报 ${countTag('FN')}`, value: 'FN' as Filter },
])

const filtered = computed(() =>
  filter.value === 'all' ? ranked.value : ranked.value.filter((r) => r.eval_tag === filter.value),
)
const visible = computed(() => (showAll.value ? filtered.value : filtered.value.slice(0, LIMIT)))

watch(
  () => props.result,
  () => {
    filter.value = 'all'
    showAll.value = false
  },
)

const EMPTY_TEXT: Record<Filter, string> = {
  all: '这次检测没有返回排行数据。',
  TP: '排行里还没有被正确找出的异常账号。',
  FP: '排行里没有误报，被标出的账号都是真的异常。',
  FN: '排行里没有漏报，真实异常都被找出来了。',
}

function verdict(r: AnomalyRankingItem): { label: string; cls: string } {
  if (!hasGT.value) {
    return r.predicted_anomaly ? { label: '可疑', cls: 'is-warn' } : { label: '未标出', cls: 'is-neutral' }
  }
  switch (r.eval_tag) {
    case 'TP':
      return { label: '命中', cls: 'is-hit' }
    case 'FP':
      return { label: '误报', cls: 'is-warn' }
    case 'FN':
      return { label: '漏报', cls: 'is-miss' }
    default:
      return { label: '正常', cls: 'is-neutral' }
  }
}

function typeKey(r: AnomalyRankingItem): AnomalyTypeKey | null {
  return r.is_anomaly && r.anomaly_type !== 'normal' && r.anomaly_type in ANOMALY_TYPES
    ? (r.anomaly_type as AnomalyTypeKey)
    : null
}

function open(r: AnomalyRankingItem) {
  router.push('/circle?user=' + encodeURIComponent(r.id))
}
</script>

<template>
  <section class="rank tile" aria-labelledby="rank-title">
    <header class="rank__head">
      <div>
        <h2 id="rank-title" class="tile-title">异常得分排行</h2>
        <p class="tile-sub">
          按 {{ primary?.name ?? result.primary_method }} 的异常得分从高到低，点一行可以查看这个人的社交圈。
        </p>
      </div>
      <div class="rank__tools">
        <Segmented v-if="hasGT" v-model="filter" :options="filterOptions" size="sm" />
        <UiButton variant="secondary" size="sm" @click="exportAnomalyRankingsCsv(result)">
          <Download :size="14" :stroke-width="2" />
          导出排行 CSV
        </UiButton>
      </div>
    </header>

    <div class="rank__table">
      <div class="rank__row rank__row--head">
        <span class="rank__c-rank">#</span>
        <span>账号</span>
        <span class="rank__c-dept">院系</span>
        <span>{{ primary?.short ?? '' }} 得分</span>
        <span class="rank__c-methods">
          <span v-for="m in methodCols" :key="m.id" class="rank__mh" :title="m.name">
            <span class="rank__mdot" :style="{ background: m.cssColor }" />{{ m.abbr }}
          </span>
        </span>
        <span>真实身份</span>
        <span class="rank__c-verdict">判定</span>
      </div>

      <TransitionGroup name="rank-list" tag="div">
        <button
          v-for="r in visible"
          :key="r.id"
          type="button"
          class="rank__row rank__item"
         
          :aria-label="`查看 ${r.nickname} 的社交圈`"
          @click="open(r)"
        >
          <span class="rank__c-rank num">{{ r.rank }}</span>
          <span class="rank__person">
            <PersonAvatar :name="r.nickname || r.id" :dept="r.department" :size="34" />
            <span class="rank__names">
              <span class="rank__nick">{{ r.nickname || r.username || r.id }}</span>
              <span class="rank__id num">{{ r.id }}</span>
            </span>
          </span>
          <span class="rank__c-dept rank__dept">
            <span class="rank__ddot" :style="{ background: deptColorVar(r.department) }" />
            <span class="rank__dname">{{ r.department || '未分组' }}</span>
          </span>
          <span class="rank__score">
            <span class="rank__track">
              <span
                class="rank__fill"
                :class="{ 'is-high': r.predicted_anomaly === 1 || r.anomaly_score >= 0.7 }"
                :style="{ width: `${r.anomaly_score * 100}%` }"
              />
            </span>
            <span class="num rank__score-val">{{ score2(r.anomaly_score) }}</span>
          </span>
          <span class="rank__c-methods">
            <span v-for="m in methodCols" :key="m.id" class="rank__ms num" :title="m.name">
              {{ score2(r.method_scores?.[m.id]) }}
            </span>
          </span>
          <span class="rank__type">
            <template v-if="typeKey(r)">
              <AnomalyGlyph :type="typeKey(r)!" detail="icon" :size="20" :play="false" />
              <span>{{ ANOMALY_TYPES[typeKey(r)!].short }}</span>
            </template>
            <span v-else class="dim">正常</span>
          </span>
          <span class="rank__c-verdict">
            <span class="rank__chip" :class="verdict(r).cls">{{ verdict(r).label }}</span>
            <span class="rank__go" aria-hidden="true">查看社交圈<ArrowRight :size="14" :stroke-width="2" /></span>
          </span>
        </button>
      </TransitionGroup>
    </div>

    <EmptyState v-if="!filtered.length" title="这里是空的" :text="EMPTY_TEXT[filter]" />

    <div v-if="filtered.length > LIMIT" class="rank__more">
      <UiButton variant="ghost" size="sm" @click="showAll = !showAll">
        {{ showAll ? `只看前 ${LIMIT} 名` : `显示全部 ${filtered.length} 个` }}
      </UiButton>
    </div>
  </section>
</template>

<style scoped>
.rank {
  padding: var(--s-6);
}
.rank__head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--s-4);
  flex-wrap: wrap;
  margin-bottom: var(--s-5);
}
.rank__tools {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.rank__row {
  display: grid;
  grid-template-columns: 36px minmax(180px, 1.6fr) minmax(110px, 1fr) minmax(140px, 1.1fr) 264px 104px 128px;
  align-items: center;
  gap: var(--s-4);
  padding: 10px var(--s-3);
}
.rank__row--head {
  padding-top: 0;
  padding-bottom: var(--s-2);
  font-size: var(--fs-caption);
  color: var(--text-3);
  border-bottom: 1px solid var(--hairline);
}
.rank__item {
  width: 100%;
  border: 0;
  background: transparent;
  color: var(--text);
  text-align: left;
  font: inherit;
  cursor: pointer;
  border-radius: 14px;
  transition: background-color var(--dur-1) var(--ease);
}
.rank__item + .rank__item {
  box-shadow: 0 -1px 0 var(--hairline);
}
.rank__item:hover,
.rank__item:focus-visible {
  background: var(--bg-hover);
  box-shadow: none;
}
.rank__item:hover + .rank__item {
  box-shadow: none;
}
.rank__c-rank {
  color: var(--text-3);
  font-size: var(--fs-small);
  font-weight: 600;
}
.rank__person {
  display: flex;
  align-items: center;
  gap: var(--s-3);
  min-width: 0;
}
.rank__names {
  display: grid;
  min-width: 0;
}
.rank__nick {
  font-size: var(--fs-small);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rank__id {
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.rank__dept {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: var(--fs-small);
  color: var(--text-2);
}
.rank__dname {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rank__ddot,
.rank__mdot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.rank__score {
  display: grid;
  grid-template-columns: 1fr 40px;
  align-items: center;
  gap: var(--s-3);
}
.rank__track {
  height: 4px;
  border-radius: var(--r-pill);
  background: var(--bg-active);
  overflow: hidden;
}
.rank__fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--text-2);
  transition: width 540ms var(--ease);
}
.rank__fill.is-high {
  background: var(--danger);
}
.rank__score-val {
  font-size: var(--fs-small);
  font-weight: 600;
  text-align: right;
}
.rank__c-methods {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 6px;
}
.rank__mh {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
  overflow: hidden;
}
.rank__ms {
  font-size: var(--fs-caption);
  color: var(--text-2);
}
.rank__type {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-small);
}
.rank__c-verdict {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: flex-start;
}
.rank__chip {
  display: inline-flex;
  align-items: center;
  height: 26px;
  padding: 0 12px;
  border-radius: var(--r-pill);
  font-size: var(--fs-caption);
  font-weight: 600;
  transition: opacity var(--dur-1) var(--ease);
}
.rank__chip.is-hit {
  background: var(--success-soft);
  color: var(--success);
}
.rank__chip.is-warn {
  background: var(--warning-soft);
  color: var(--warning);
}
.rank__chip.is-miss {
  background: var(--danger-soft);
  color: var(--danger);
}
.rank__chip.is-neutral {
  background: var(--bg-active);
  color: var(--text-2);
}
.rank__go {
  position: absolute;
  left: 0;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: var(--fs-caption);
  font-weight: 600;
  color: var(--accent);
  white-space: nowrap;
  opacity: 0;
  transform: translateX(-4px);
  pointer-events: none;
  transition:
    opacity var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.rank__item:hover .rank__chip,
.rank__item:focus-visible .rank__chip {
  opacity: 0;
}
.rank__item:hover .rank__go,
.rank__item:focus-visible .rank__go {
  opacity: 1;
  transform: none;
}
.rank__more {
  display: flex;
  justify-content: center;
  margin-top: var(--s-4);
}
.rank-list-enter-active,
.rank-list-leave-active {
  transition: opacity var(--dur-1) var(--ease);
}
.rank-list-enter-from,
.rank-list-leave-to {
  opacity: 0;
}
.rank-list-leave-active {
  display: none;
}
@media (max-width: 1100px) {
  .rank__row {
    grid-template-columns: 36px minmax(160px, 1.6fr) minmax(130px, 1fr) 100px 110px;
  }
  .rank__c-dept,
  .rank__c-methods {
    display: none;
  }
}
</style>
