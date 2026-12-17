<script setup lang="ts">
/**
 * 社交圈 — pick a person, see who they know and who their friends know.
 * Mode A (default): ego rings + dossier. Mode B: common friends of A and B.
 * The URL is the source of truth: ?user=<id>  |  ?user=<a>&with=<b>  |  ?user=<a>&mode=common
 */
import { computed, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter, type LocationQueryRaw } from 'vue-router'
import { ArrowLeftRight, Database, Search } from 'lucide-vue-next'
import { graphApi, queryApi } from '@/api'
import type { CommonFriendsQueryResponse, NHopQueryResponse, UserDetailResponse } from '@/types/api'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import UserPicker from '@/components/ui/UserPicker.vue'
import Segmented from '@/components/ui/Segmented.vue'
import UiButton from '@/components/ui/UiButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import EgoRings from '@/components/circle/EgoRings.vue'
import PersonDossier from '@/components/circle/PersonDossier.vue'
import CommonFriends from '@/components/circle/CommonFriends.vue'

type Mode = 'ego' | 'common'

const route = useRoute()
const router = useRouter()
const store = useWorkbenchStore()

const users = computed(() => store.userOptions.value)
const userMap = computed(() => new Map(users.value.map((u) => [u.id, u])))
const graphVersion = computed(() => store.graphVersion.value)
const isEmptyDb = computed(() => store.isEmptyDatabase.value)

const q = (k: string) => {
  const v = route.query[k]
  return typeof v === 'string' ? v : Array.isArray(v) && typeof v[0] === 'string' ? v[0] : ''
}

/** A well-connected normal user to start with. */
const defaultUserId = computed(() => {
  const list = users.value
  if (!list.length) return ''
  let best = list.find((u) => u.is_anomaly !== 1) ?? list[0]
  for (const u of list) if (u.is_anomaly !== 1 && u.degree > best.degree) best = u
  return best.id
})

const mode = computed<Mode>(() => (q('with') || q('mode') === 'common' ? 'common' : 'ego'))
const userId = computed(() => q('user') || defaultUserId.value)
const withId = computed(() => q('with'))

// Mode B drafts (committed to the URL by “查找共同好友”).
const draftA = ref(q('user'))
const draftB = ref(q('with'))

function setQuery(query: LocationQueryRaw, push = false) {
  const clean: LocationQueryRaw = {}
  for (const [k, v] of Object.entries(query)) if (v) clean[k] = v
  return push ? router.push({ query: clean }) : router.replace({ query: clean })
}

// Write the default user into the URL once users are known.
watch(
  defaultUserId,
  (id) => {
    if (id && !q('user')) setQuery({ ...route.query, user: id })
  },
  { immediate: true },
)

const modeModel = computed<Mode>({
  get: () => mode.value,
  set: (m) => {
    if (m === mode.value) return
    if (m === 'common') {
      draftA.value = userId.value
      draftB.value = ''
      setQuery({ user: userId.value, mode: 'common' })
    } else {
      setQuery({ user: draftA.value || userId.value })
    }
  },
})
const modeOptions: Array<{ label: string; value: Mode; tourId: string }> = [
  { label: '个人社交圈', value: 'ego', tourId: 'circle-tab-ego' },
  { label: '共同好友', value: 'common', tourId: 'circle-tab-common' },
]

// ---------------------------------------------------------------- mode A
const egoPicker = computed<string>({
  get: () => userId.value,
  set: (id) => {
    if (id && id !== userId.value) setQuery({ user: id }, true)
  },
})

const nhop = shallowRef<NHopQueryResponse | null>(null)
const detail = shallowRef<UserDetailResponse | null>(null)
const nhopLoading = ref(false)
const detailLoading = ref(false)
const egoError = ref('')
let egoToken = 0

function loadEgo(id: string) {
  const token = ++egoToken
  egoError.value = ''
  nhopLoading.value = true
  detailLoading.value = true
  queryApi
    .getNHop({ user_id: id, hops: 2, limit: 300 })
    .then((res) => {
      if (token === egoToken) nhop.value = res
    })
    .catch((e: Error) => {
      if (token === egoToken) {
        nhop.value = null
        egoError.value = e.message
      }
    })
    .finally(() => {
      if (token === egoToken) nhopLoading.value = false
    })
  graphApi
    .getUserDetail(id)
    .then((res) => {
      if (token === egoToken) detail.value = res
    })
    .catch(() => {
      if (token === egoToken) detail.value = null
    })
    .finally(() => {
      if (token === egoToken) detailLoading.value = false
    })
}

watch(
  [mode, userId, graphVersion],
  ([m, id]) => {
    if (m === 'ego' && id) loadEgo(id)
  },
  { immediate: true },
)

function recenter(id: string) {
  setQuery({ user: id }, true)
}

function startCommon(id: string) {
  draftA.value = id
  draftB.value = ''
  setQuery({ user: id, mode: 'common' }, true)
}

// ---------------------------------------------------------------- mode B
const common = shallowRef<CommonFriendsQueryResponse | null>(null)
const commonLoading = ref(false)
let commonToken = 0

// Keep drafts in step with the URL (back/forward, deep links).
watch([userId, withId], ([a, b]) => {
  if (mode.value !== 'common') return
  draftA.value = a
  draftB.value = b
})

async function loadCommon(a: string, b: string) {
  const token = ++commonToken
  commonLoading.value = true
  try {
    const res = await queryApi.getCommonFriends({ user_a: a, user_b: b })
    if (token === commonToken) common.value = res
  } catch {
    if (token === commonToken) common.value = null
  } finally {
    if (token === commonToken) commonLoading.value = false
  }
}

watch(
  [mode, userId, withId, graphVersion],
  ([m, a, b]) => {
    if (m !== 'common') return
    if (a && b && a !== b) loadCommon(a, b)
    else common.value = null
  },
  { immediate: true },
)

const canQuery = computed(() => Boolean(draftA.value && draftB.value && draftA.value !== draftB.value))
/** Only show a result while the pickers still match the pair it was computed for. */
const shownCommon = computed(() =>
  common.value && userId.value === draftA.value && withId.value === draftB.value ? common.value : null,
)

function runCommon() {
  if (!canQuery.value) return
  if (draftA.value === userId.value && draftB.value === withId.value) {
    loadCommon(draftA.value, draftB.value)
    return
  }
  setQuery({ user: draftA.value, with: draftB.value }, true)
}
function swap() {
  const a = draftA.value
  draftA.value = draftB.value
  draftB.value = a
  if (withId.value && canQuery.value) setQuery({ user: draftA.value, with: draftB.value })
}
function goPath() {
  router.push({ path: '/query', query: { mode: 'path', a: draftA.value, b: draftB.value } })
}

const personA = computed(() => userMap.value.get(draftA.value) ?? null)
const personB = computed(() => userMap.value.get(draftB.value) ?? null)

const booting = computed(() => !users.value.length && !isEmptyDb.value)
</script>

<template>
  <main class="page circle">
    <div v-if="isEmptyDb" class="empty-wrap">
      <header class="head-empty">
        <h1 class="page-title">社交圈</h1>
        <p class="page-lede">选一个人，看他认识谁，以及他的朋友又认识谁。</p>
      </header>
      <div class="tile empty-db">
        <EmptyState title="数据库里还没有人" text="先去数据管理加载一份社交网络数据集，再回来看每个人的社交圈。">
          <template #icon><Database :size="36" :stroke-width="1.6" /></template>
          <UiButton variant="primary" @click="router.push('/data')">去数据管理</UiButton>
        </EmptyState>
      </div>
    </div>

    <template v-else>
      <header class="circle__bar">
        <div class="circle__title-wrap">
          <h1 class="circle__title">社交圈</h1>
          <p class="circle__sub">
            {{ mode === 'ego' ? '点击圆环节点重排中心，悬停或点击外圈院系可定向筛选' : '查找两位用户之间的共同认识好友' }}
          </p>
        </div>

        <div class="circle__actions" data-tour="circle-picker">
          <div v-if="mode === 'ego'" class="controls__pick">
            <UserPicker v-model="egoPicker" placeholder="搜索一个人的姓名或 ID" />
          </div>
          <div v-else class="controls__pair">
            <div class="pair__field">
              <span class="pair__tag" aria-hidden="true">A</span>
              <UserPicker v-model="draftA" placeholder="第一个人" />
            </div>
            <button type="button" class="swap" aria-label="交换 A 和 B" title="交换 A 和 B" @click="swap">
              <ArrowLeftRight :size="17" :stroke-width="1.8" />
            </button>
            <div class="pair__field">
              <span class="pair__tag" aria-hidden="true">B</span>
              <UserPicker v-model="draftB" placeholder="第二个人" />
            </div>
            <UiButton variant="primary" :disabled="!canQuery" :loading="commonLoading" @click="runCommon">
              <Search v-if="!commonLoading" :size="16" :stroke-width="2" />查找共同好友
            </UiButton>
          </div>
          <Segmented v-model="modeModel" :options="modeOptions" class="controls__seg" />
        </div>
      </header>

      <!-- MODE A: Fits cleanly inside 100vh without vertical scrolling -->
      <div v-if="mode === 'ego'" class="grid">
        <section class="tile ego-tile" data-tour="circle-ego" aria-label="两层社交圈">
          <div v-if="egoError && !nhop && !nhopLoading" class="ego-error">
            <EmptyState title="没能载入这个人的社交圈" :text="egoError">
              <UiButton variant="secondary" @click="loadEgo(userId)">重试</UiButton>
            </EmptyState>
          </div>
          <EgoRings v-else :data="nhop" :loading="nhopLoading || booting" @recenter="recenter" />
        </section>
        <aside class="tile dossier-tile" data-tour="circle-dossier" aria-label="个人档案">
          <PersonDossier :detail="detail" :loading="detailLoading || booting" @common="startCommon" />
        </aside>
      </div>

      <!-- MODE B -->
      <section v-else class="tile" data-tour="circle-common" aria-label="共同好友">
        <CommonFriends
          :a="personA"
          :b="personB"
          :result="shownCommon"
          :loading="commonLoading"
          @open="recenter"
          @path="goPath"
        />
      </section>
    </template>
  </main>
</template>

<style scoped>
.circle {
  padding-top: calc(var(--nav-h) + 34px);
  padding-bottom: 24px;
}
.head-empty {
  margin-bottom: var(--s-6);
}
.circle__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}
.circle__title-wrap {
  display: flex;
  align-items: baseline;
  gap: 14px;
  flex-wrap: wrap;
}
.circle__title {
  font-size: 30px;
  font-weight: 700;
  line-height: 1.15;
}
.circle__sub {
  font-size: 14.5px;
  color: var(--text-2);
}
.circle__actions {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1;
  justify-content: flex-end;
  min-width: 0;
}
.controls__pick {
  width: clamp(240px, 23vw, 340px);
}
.controls__pair {
  flex: 1;
  max-width: 720px;
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.pair__field {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
}
.pair__tag {
  display: inline-grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--bg-active);
  color: var(--text-2);
  font-size: 12.5px;
  font-weight: 700;
}
.swap {
  display: inline-grid;
  place-items: center;
  width: 38px;
  height: 38px;
  flex-shrink: 0;
  border-radius: 50%;
  border: 1px solid var(--hairline);
  background: var(--bg-raised-2);
  color: var(--text-2);
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease),
    transform var(--dur-2) var(--ease);
}
.swap:hover {
  background: var(--bg-active);
  color: var(--text);
}
.swap:active {
  transform: rotate(180deg);
}
.controls__seg {
  flex-shrink: 0;
}

/* Single-viewport fit: full concentric ego diagram + footer always visible on entry */
.grid {
  display: grid;
  grid-template-columns: minmax(0, 2.05fr) minmax(340px, 1fr);
  gap: 18px;
  height: calc(100vh - var(--nav-h) - 118px);
  min-height: 540px;
  max-height: 820px;
  align-items: stretch;
}
.ego-tile {
  height: 100%;
  overflow: hidden;
}
.ego-error {
  height: 100%;
  display: grid;
  place-items: center;
}
.dossier-tile {
  height: 100%;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.empty-db {
  padding: var(--s-6) 0;
}

@media (max-width: 1080px) {
  .circle__bar {
    flex-direction: column;
    align-items: stretch;
  }
  .circle__actions {
    justify-content: flex-start;
    flex-wrap: wrap;
  }
  .controls__pick {
    flex: 1;
    width: auto;
  }
  .grid {
    grid-template-columns: 1fr;
    height: auto;
    max-height: none;
  }
  .ego-tile {
    height: 600px;
  }
  .dossier-tile {
    height: auto;
    overflow-y: visible;
  }
  .controls__pair {
    flex-wrap: wrap;
    flex-basis: 100%;
  }
  .pair__field {
    flex-basis: 240px;
  }
}
</style>
