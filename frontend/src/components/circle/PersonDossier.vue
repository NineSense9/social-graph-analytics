<script setup lang="ts">
/** Right-hand dossier: who this person is, whether they look real, and their structural check-up. */
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowDown, ArrowUp, CircleCheck, FileText, Route, Users } from 'lucide-vue-next'
import type { UserDetailResponse } from '@/types/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import { ANOMALY_TYPES, deptColorVar, type AnomalyTypeKey } from '@/utils/palette'
import { exportUserDossierPdf } from '@/utils/exporters'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import UiButton from '@/components/ui/UiButton.vue'
import AnomalyGlyph from '@/components/ui/AnomalyGlyph.vue'
import { FEATURES, barPos, computeRanges } from './features'

const props = defineProps<{ detail: UserDetailResponse | null; loading: boolean }>()
const emit = defineEmits<{ common: [id: string] }>()

const router = useRouter()
const store = useWorkbenchStore()
const ranges = computed(() => computeRanges(store.userOptions.value))

const user = computed(() => props.detail?.user ?? null)
const name = computed(() => user.value?.nickname || user.value?.id || '')
const flagged = computed(() => Boolean(user.value && (user.value.is_anomaly === 1 || user.value.predicted_anomaly === 1)))

const anomaly = computed(() => {
  const u = user.value
  if (!u || !flagged.value) return null
  const key = u.anomaly_type as AnomalyTypeKey
  const meta = ANOMALY_TYPES[key]
  const source =
    u.is_anomaly === 1 && u.predicted_anomaly === 1
      ? '标注为异常，检测算法也认出了它'
      : u.is_anomaly === 1
        ? '数据集中标注为异常账号'
        : '检测算法判定为异常'
  return {
    key: meta ? key : null,
    label: meta?.label ?? '疑似异常账号',
    story: meta?.story ?? '',
    source,
    score: u.anomaly_score,
  }
})

const rows = computed(() => {
  const u = user.value
  const r = ranges.value
  if (!u) return []
  return FEATURES.map((f) => {
    const v = Number(u[f.key])
    const range = r?.[f.key]
    const dir: 'high' | 'low' | null = range ? (v > range.p90 ? 'high' : v < range.p10 ? 'low' : null) : null
    return {
      ...f,
      value: v,
      text: f.fmt(v),
      range,
      dir,
      band: range ? { left: barPos(range.p10, range) * 100, right: barPos(range.p90, range) * 100 } : null,
      marker: range ? barPos(v, range) * 100 : null,
      note: range && dir ? `${f.label} ${f.fmt(v)}，正常人一般在 ${f.fmt(range.p10)}–${f.fmt(range.p90)} 之间` : '',
    }
  })
})

const outCount = computed(() => rows.value.filter((r) => r.dir).length)
const exportingPdf = ref(false)
const datasetName = computed(
  () => store.presets.value.find((p) => p.id === store.activePresetId.value)?.name ?? '当前数据集',
)

function goPath() {
  if (user.value) router.push({ path: '/query', query: { mode: 'path', a: user.value.id } })
}

async function exportDossier() {
  if (!user.value || exportingPdf.value) return
  exportingPdf.value = true
  try {
    await exportUserDossierPdf(user.value.id, name.value, datasetName.value)
  } catch {
    /* toast handled by axios interceptor */
  } finally {
    exportingPdf.value = false
  }
}
</script>

<template>
  <div class="dossier">
    <!-- Loading skeleton -->
    <div v-if="!detail && loading" class="sk" aria-hidden="true">
      <span class="sk-avatar" />
      <span class="sk-bar sk-bar--lg" />
      <span class="sk-bar" />
      <span class="sk-bar sk-bar--sm" />
      <span v-for="i in 6" :key="i" class="sk-row" />
    </div>

    <template v-else-if="user">
      <header class="who" :class="{ 'is-stale': loading }">
        <PersonAvatar :name="name" :dept="user.department" :size="72" :anomaly="flagged" />
        <div class="who__text">
          <h2 class="who__name">{{ name }}</h2>
          <p class="who__id num">{{ user.id }} <span class="dim">·</span> @{{ user.username }}</p>
          <p class="who__dept">
            <span class="dot" :style="{ background: deptColorVar(user.department) }" />{{ user.department || '未分组' }}
          </p>
        </div>
      </header>
      <p v-if="user.bio" class="bio">{{ user.bio }}</p>

      <dl class="facts">
        <div>
          <dt>注册天数</dt>
          <dd class="num">{{ user.account_age_days }}</dd>
        </div>
        <div>
          <dt>发帖数</dt>
          <dd class="num">{{ user.post_count }}</dd>
        </div>
        <div>
          <dt>互关人数</dt>
          <dd class="num">{{ detail?.mutual_count ?? 0 }}</dd>
        </div>
      </dl>
      <p class="follow num">
        关注了 {{ detail?.following.length ?? 0 }} 人 <span class="dim">·</span> 被 {{ detail?.followers.length ?? 0 }} 人关注
      </p>

      <div v-if="anomaly" class="status status--danger">
        <span class="status__glyph">
          <AnomalyGlyph v-if="anomaly.key" :type="anomaly.key" :size="40" detail="icon" />
        </span>
        <div class="status__text">
          <p class="status__title">
            {{ anomaly.label }}
            <span class="status__score num">异常得分 {{ anomaly.score.toFixed(2) }}</span>
          </p>
          <p class="status__sub">{{ anomaly.story || anomaly.source }}</p>
        </div>
      </div>
      <div v-else class="status status--ok">
        <CircleCheck :size="20" :stroke-width="1.8" />
        <span>结构特征正常</span>
      </div>

      <section class="report" aria-label="结构体检报告">
        <div class="report__head">
          <h3 class="report__title">体检报告</h3>
          <p class="report__sub">
            灰色区间是 80% 正常同学所在的范围
            <template v-if="ranges">
              <span class="dim">·</span>
              <span :class="{ danger: outCount > 0 }">{{ outCount ? `${outCount} 项超出` : '全部在范围内' }}</span>
            </template>
          </p>
        </div>

        <ul class="rows">
          <li v-for="r in rows" :key="r.key" class="row" :class="{ 'is-out': r.dir }" :title="r.hint">
            <div class="row__top">
              <span class="row__label">{{ r.label }}</span>
              <span class="row__value num">
                <ArrowUp v-if="r.dir === 'high'" :size="16" :stroke-width="2" />
                <ArrowDown v-else-if="r.dir === 'low'" :size="16" :stroke-width="2" />
                {{ r.text }}
              </span>
            </div>
            <div v-if="r.band && r.marker !== null" class="bar" aria-hidden="true">
              <span class="bar__band" :style="{ left: `${r.band.left}%`, width: `${Math.max(1, r.band.right - r.band.left)}%` }" />
              <span class="bar__marker" :style="{ left: `${r.marker}%` }" />
            </div>
            <p v-if="r.note" class="row__note">{{ r.note }}</p>
          </li>
        </ul>
      </section>

      <div class="actions">
        <UiButton variant="secondary" @click="goPath"><Route :size="16" :stroke-width="1.8" />查他和别人的最短路径</UiButton>
        <UiButton variant="secondary" @click="emit('common', user.id)"><Users :size="16" :stroke-width="1.8" />看共同好友</UiButton>
        <UiButton variant="secondary" :loading="exportingPdf" @click="exportDossier">
          <FileText v-if="!exportingPdf" :size="16" :stroke-width="1.8" />导出体检档案 PDF
        </UiButton>
      </div>
    </template>
  </div>
</template>

<style scoped>
.dossier {
  padding: 22px 24px;
}
.who {
  display: flex;
  align-items: center;
  gap: 15px;
  transition: opacity var(--dur-2) var(--ease);
}
.who.is-stale {
  opacity: 0.55;
}
.who__text {
  min-width: 0;
}
.who__name {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.15;
  overflow-wrap: anywhere;
}
.who__id {
  margin-top: 4px;
  font-size: var(--fs-small);
  color: var(--text-2);
  overflow-wrap: anywhere;
}
.who__dept {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
  font-size: var(--fs-small);
  color: var(--text-2);
}
.dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex-shrink: 0;
}
.bio {
  margin-top: 16px;
  font-size: var(--fs-small);
  color: var(--text-2);
  line-height: 1.6;
}

.facts {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin: 16px 0 0;
  padding: 13px 0;
  border-top: 1px solid var(--hairline);
  border-bottom: 1px solid var(--hairline);
}
.facts dt {
  font-size: 13px;
  color: var(--text-2);
}
.facts dd {
  margin: 2px 0 0;
  font-size: 22px;
  font-weight: 600;
  letter-spacing: -0.01em;
}
.follow {
  margin-top: 10px;
  font-size: 13px;
  color: var(--text-2);
}

.status {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 18px;
  border-radius: 16px;
  font-size: var(--fs-small);
}
.status--ok {
  color: var(--text-2);
  padding: 4px 0;
}
.status--ok svg {
  color: var(--success);
}
.status--danger {
  padding: 13px 15px;
  background-color: var(--danger-soft);
  background-image: radial-gradient(ellipse 80% 90% at 0% 50%, var(--danger-soft), transparent 75%);
  border: 1px solid color-mix(in srgb, var(--danger) 26%, transparent);
  color: var(--danger);
}
.status__glyph {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
}
.status__title {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 10px;
  font-size: var(--fs-body);
  font-weight: 600;
}
.status__score {
  font-size: 13px;
  font-weight: 500;
}
.status__sub {
  margin-top: 2px;
  font-size: 13px;
  color: var(--danger);
  opacity: 0.85;
}

.report {
  margin-top: 18px;
}
.report__title {
  font-size: 18px;
  font-weight: 600;
}
.report__sub {
  margin-top: 2px;
  font-size: 12.5px;
  color: var(--text-2);
}
.danger {
  color: var(--danger);
}
.rows {
  list-style: none;
  margin: 10px 0 0;
  padding: 0;
}
.row {
  padding: 9px 8px;
  margin: 0 -8px;
  border-radius: 10px;
  border-top: 1px solid var(--hairline);
  transition: background-color var(--dur-1) var(--ease);
}
.row:hover {
  background: var(--bg-hover);
}
.row:first-child {
  border-top: 0;
}
.row__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}
.row__label {
  font-size: var(--fs-small);
  color: var(--text-2);
}
.row__value {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--text);
}
.row.is-out .row__value {
  color: var(--danger);
}
.bar {
  position: relative;
  height: 6px;
  margin-top: 10px;
  border-radius: 3px;
  background: var(--bg-active);
}
.bar__band {
  position: absolute;
  top: 0;
  bottom: 0;
  border-radius: 3px;
  background: var(--text-3);
  opacity: 0.55;
  transition:
    left var(--dur-3) var(--ease),
    width var(--dur-3) var(--ease);
}
.bar__marker {
  position: absolute;
  top: 50%;
  width: 12px;
  height: 12px;
  margin: -6px 0 0 -6px;
  border-radius: 50%;
  background: var(--text);
  box-shadow: 0 0 0 2.5px var(--bg-raised);
  transition:
    left var(--dur-3) var(--ease),
    transform var(--dur-1) var(--ease);
}
.row:hover .bar__marker {
  transform: scale(1.2);
}
.row.is-out .bar__marker {
  background: var(--danger);
}
.row__note {
  margin-top: 8px;
  font-size: 13px;
  color: var(--danger);
  line-height: 1.5;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 22px;
}

/* skeleton */
.sk {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.sk > span {
  display: block;
  background: var(--bg-active);
  animation: dossier-pulse 1.4s var(--ease) infinite alternate;
}
.sk-avatar {
  width: 72px;
  height: 72px;
  border-radius: 50%;
}
.sk-bar {
  height: 16px;
  width: 60%;
  border-radius: 8px;
}
.sk-bar--lg {
  height: 26px;
  width: 45%;
}
.sk-bar--sm {
  width: 35%;
}
.sk-row {
  height: 34px;
  border-radius: 10px;
}
@keyframes dossier-pulse {
  from {
    opacity: 0.45;
  }
  to {
    opacity: 1;
  }
}
</style>
