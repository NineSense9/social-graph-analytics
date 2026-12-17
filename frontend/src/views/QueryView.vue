<script setup lang="ts">
/**
 * 关系查询 — shortest path / friends / N-hop, straight against Neo4j.
 * Mode + inputs are mirrored into the URL (?mode=path&a=..&b=..) so any page can
 * deep-link a query, and the query re-runs when such a link is opened.
 */
import { ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Database } from 'lucide-vue-next'
import { useWorkbenchStore } from '@/stores/workbenchStore'
import Segmented from '@/components/ui/Segmented.vue'
import UiButton from '@/components/ui/UiButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import PathPanel from '@/components/query/PathPanel.vue'
import FriendsPanel from '@/components/query/FriendsPanel.vue'
import NHopPanel from '@/components/query/NHopPanel.vue'
import {
  MODE_OPTIONS,
  parseMode,
  presetFromQuery,
  queryKey,
  type QueryMode,
  type QueryParams,
  type QueryPreset,
} from '@/components/query/queryShared'

const route = useRoute()
const router = useRouter()
const store = useWorkbenchStore()

let nonce = 1
const mode = ref<QueryMode>(parseMode(route.query.mode))
const preset = shallowRef<QueryPreset>(presetFromQuery(route.query, nonce))

/** Last params each panel ran with, so switching tabs restores its URL. */
const paramsByMode: Partial<Record<QueryMode, QueryParams>> = {}
let lastWritten = queryKey(route.query)

function writeRoute() {
  if (route.path !== '/query') return
  const q: QueryParams = { mode: mode.value, ...(paramsByMode[mode.value] ?? {}) }
  const key = queryKey(q)
  lastWritten = key
  if (key === queryKey(route.query)) return
  router.replace({ query: q })
}

function onSync(m: QueryMode, params: QueryParams) {
  paramsByMode[m] = params
  if (m === mode.value) writeRoute()
}

watch(mode, writeRoute)

// In-app links to /query?... while already here → prefill + re-run.
watch(
  () => route.query,
  (q) => {
    if (route.path !== '/query') return
    const key = queryKey(q)
    if (key === lastWritten) return
    lastWritten = key
    mode.value = parseMode(q.mode)
    preset.value = presetFromQuery(q, ++nonce)
  },
)
</script>

<template>
  <main class="page query">
    <header class="query__head">
      <h1 class="page-title">关系查询</h1>
      <p class="page-lede">直接在 Neo4j 图数据库里查最短路径、好友列表和 N 跳邻居，每次查询都会显示耗时。</p>
    </header>

    <div v-if="store.isEmptyDatabase.value" class="tile query__empty">
      <EmptyState title="数据库里还没有数据" text="先去「数据管理」载入校园社交网络或导入 CSV，再回来查询。">
        <template #icon><Database :size="36" :stroke-width="1.6" /></template>
        <UiButton variant="primary" @click="router.push('/data')">去载入数据</UiButton>
      </EmptyState>
    </div>

    <template v-else>
      <div class="query__modes">
        <Segmented v-model="mode" :options="MODE_OPTIONS" />
      </div>

      <KeepAlive>
        <PathPanel v-if="mode === 'path'" data-tour="query-path" :preset="preset" @sync="(p) => onSync('path', p)" />
        <FriendsPanel v-else-if="mode === 'friends'" data-tour="query-friends" :preset="preset" @sync="(p) => onSync('friends', p)" />
        <NHopPanel v-else data-tour="query-nhop" :preset="preset" @sync="(p) => onSync('nhop', p)" />
      </KeepAlive>
    </template>
  </main>
</template>

<style scoped>
.query__modes {
  margin: var(--s-6) 0 var(--s-5);
}
.query__empty {
  margin-top: var(--s-7);
}
</style>
