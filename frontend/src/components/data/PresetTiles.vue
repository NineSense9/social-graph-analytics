<script setup lang="ts">
/** Three ready-made datasets; picking one replaces the current graph. */
import { computed, ref } from 'vue'
import { ElMessageBox } from 'element-plus'
import { Check, RotateCcw } from 'lucide-vue-next'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import type { DatasetPreset } from '@/types/api'
import { deptColorVar } from '@/utils/palette'
import { formatInt } from '@/utils/formatters'
import UiButton from '@/components/ui/UiButton.vue'
import { PRESET_META } from './presetMeta'

const store = useWorkbenchStore()
const loadingId = ref('')

const tiles = computed(() =>
  store.presets.value.map((p) => {
    const meta = PRESET_META[p.id]
    const groups = meta?.groups ?? []
    const segments = groups.map((g) => ({
      key: g.name,
      flex: g.count,
      color: deptColorVar(g.name),
      title: `${g.name} ${g.count} 人`,
    }))
    if (p.anomaly_count > 0) {
      segments.push({
        key: '__anomaly',
        flex: Math.max(p.anomaly_count, 1),
        color: 'var(--danger)',
        title: `异常账号 ${p.anomaly_count} 个`,
      })
    }
    return {
      preset: p,
      title: meta?.title ?? p.name,
      text: meta?.text ?? p.description,
      groupLabel: meta?.groupLabel ?? '',
      segments,
      active: store.activePresetId.value === p.id,
    }
  }),
)

const busy = computed(() => store.isLoadingPreset.value)

async function usePreset(p: DatasetPreset, title: string, reload = false) {
  try {
    await ElMessageBox.confirm(
      reload
        ? '重新加载会丢掉你在这份数据上做过的修改，比如新建的用户、注入的异常。'
        : '当前图里的全部用户和关系会被这份数据替换，之前的修改不会保留。',
      reload ? `重新加载「${title}」？` : `换成「${title}」？`,
      {
        confirmButtonText: reload ? '重新加载' : '替换数据',
        cancelButtonText: '取消',
        type: 'warning',
      },
    )
  } catch {
    return
  }
  loadingId.value = p.id
  try {
    await store.loadPresetById(p.id, true)
  } catch {
    // toast handled by the interceptor
  } finally {
    loadingId.value = ''
  }
}
</script>

<template>
  <section class="presets" data-tour="data-presets" aria-labelledby="presets-title">
    <div class="section-head">
      <h2 id="presets-title" class="section-title">选一份现成的数据</h2>
      <p class="section-sub">换数据会替换图里现有的内容，其他页面会跟着刷新。</p>
    </div>

    <div v-if="tiles.length" class="presets__grid">
      <article v-for="t in tiles" :key="t.preset.id" class="tile preset" :class="{ 'is-active': t.active }">
        <div class="preset__top">
          <h3 class="preset__title">{{ t.title }}</h3>
          <span v-if="t.active" class="preset__badge">
            <Check :size="14" :stroke-width="2.4" />
            正在使用
          </span>
        </div>
        <p class="preset__text">{{ t.text }}</p>

        <div class="preset__identity">
          <div class="preset__strip" role="img" :aria-label="`${t.groupLabel}的人数构成`">
            <span
              v-for="s in t.segments"
              :key="s.key"
              class="preset__seg"
              :style="{ flexGrow: s.flex, background: s.color }"
              :title="s.title"
            />
          </div>
          <span v-if="t.groupLabel" class="preset__caption">
            {{ t.groupLabel }}<template v-if="t.preset.anomaly_count > 0">，红色是异常账号</template>
          </span>
        </div>

        <dl class="preset__counts">
          <div>
            <dt class="num">{{ formatInt(t.preset.node_count) }}</dt>
            <dd>人</dd>
          </div>
          <div>
            <dt class="num">{{ formatInt(t.preset.edge_count) }}</dt>
            <dd>段关系</dd>
          </div>
          <div :class="{ 'is-danger': t.preset.anomaly_count > 0 }">
            <dt class="num">{{ formatInt(t.preset.anomaly_count) }}</dt>
            <dd>个异常</dd>
          </div>
        </dl>

        <div class="preset__foot">
          <UiButton
            v-if="!t.active"
            variant="secondary"
            :loading="loadingId === t.preset.id"
            :disabled="busy && loadingId !== t.preset.id"
            @click="usePreset(t.preset, t.title)"
          >
            使用这份数据
          </UiButton>
          <UiButton
            v-else
            variant="ghost"
            size="sm"
            :loading="loadingId === t.preset.id"
            :disabled="busy && loadingId !== t.preset.id"
            @click="usePreset(t.preset, t.title, true)"
          >
            <RotateCcw :size="14" :stroke-width="2" />
            重新加载
          </UiButton>
        </div>
      </article>
    </div>
    <div v-else class="presets__grid" aria-hidden="true">
      <div v-for="i in 3" :key="i" class="tile preset preset--skeleton">
        <span class="sk sk--title" />
        <span class="sk sk--line" />
        <span class="sk sk--line short" />
        <span class="sk sk--strip" />
      </div>
    </div>
  </section>
</template>

<style scoped>
.presets__grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--s-5);
}
.preset {
  display: flex;
  flex-direction: column;
  padding: var(--s-6) var(--s-6) var(--s-5);
  min-height: 360px;
  transition:
    transform var(--dur-2) var(--ease),
    border-color var(--dur-2) var(--ease),
    box-shadow var(--dur-2) var(--ease),
    outline-color var(--dur-2) var(--ease);
}
.preset:hover {
  transform: translateY(-3px);
  border-color: var(--hairline-strong);
}
.preset.is-active {
  outline: 1.5px solid var(--accent);
  outline-offset: -1.5px;
  background-image:
    radial-gradient(ellipse 90% 60% at 50% 0%, var(--accent-soft), transparent 70%),
    var(--tile-sheen);
}
.preset__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--s-3);
}
.preset__title {
  font-size: var(--fs-h3);
  font-weight: 600;
  line-height: 1.3;
}
.preset__badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  height: 26px;
  padding: 0 10px;
  border-radius: var(--r-pill);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: var(--fs-caption);
  font-weight: 600;
}
.preset__text {
  margin-top: var(--s-2);
  min-height: calc(1.6em * 3);
  font-size: var(--fs-small);
  color: var(--text-2);
  line-height: 1.6;
}
.preset__identity {
  margin-top: var(--s-5);
  display: flex;
  flex-direction: column;
  gap: var(--s-2);
}
.preset__strip {
  display: flex;
  gap: 3px;
  height: 6px;
}
.preset__seg {
  flex-basis: 0;
  min-width: 4px;
  border-radius: var(--r-pill);
}
.preset__caption {
  font-size: var(--fs-caption);
  color: var(--text-3);
}
.preset__counts {
  margin: var(--s-5) 0 0;
  display: flex;
  gap: var(--s-5);
}
.preset__counts > div {
  display: flex;
  align-items: baseline;
  gap: 4px;
}
.preset__counts dt {
  font-size: var(--fs-h3);
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--text);
}
.preset__counts dd {
  margin: 0;
  font-size: var(--fs-caption);
  color: var(--text-2);
}
.preset__counts .is-danger dt {
  color: var(--danger);
}
.preset__foot {
  margin-top: auto;
  padding-top: var(--s-5);
  display: flex;
  align-items: center;
}

/* Skeleton while presets load */
.preset--skeleton {
  gap: var(--s-3);
}
.sk {
  display: block;
  border-radius: var(--r-pill);
  background: var(--bg-active);
  animation: sk-pulse 1.4s ease-in-out infinite;
}
.sk--title {
  width: 60%;
  height: 22px;
}
.sk--line {
  width: 100%;
  height: 12px;
}
.sk--line.short {
  width: 70%;
}
.sk--strip {
  margin-top: var(--s-5);
  height: 6px;
}
@keyframes sk-pulse {
  50% {
    opacity: 0.5;
  }
}

@media (max-width: 1080px) {
  .presets__grid {
    grid-template-columns: 1fr;
  }
  .preset {
    min-height: 0;
  }
}
</style>
