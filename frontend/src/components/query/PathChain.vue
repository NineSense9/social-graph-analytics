<script setup lang="ts">
/**
 * The page's one authored moment: the shortest path drawn as a horizontal
 * chain of people. Cards + links fade/slide in left → right (60 ms stagger).
 */
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, ArrowLeftRight, ArrowRight } from 'lucide-vue-next'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'
import { deptColorVar } from '@/utils/palette'
import type { GraphEdge, GraphNode } from '@/types/api'

const props = defineProps<{ nodes: GraphNode[]; edges: GraphEdge[] }>()
const router = useRouter()

type LinkKind = 'forward' | 'backward' | 'mutual' | 'unknown'

const edgeSet = computed(() => new Set(props.edges.map((e) => `${e.source}\u0000${e.target}`)))

function linkKind(u: string, v: string): LinkKind {
  const fwd = edgeSet.value.has(`${u}\u0000${v}`)
  const back = edgeSet.value.has(`${v}\u0000${u}`)
  if (fwd && back) return 'mutual'
  if (fwd) return 'forward'
  if (back) return 'backward'
  return 'unknown'
}

const items = computed(() => {
  const last = props.nodes.length - 1
  return props.nodes.map((n, i) => ({
    node: n,
    caption: i === 0 ? '起点' : i === last ? '终点' : `第 ${i} 步`,
    endpoint: i === 0 || i === last,
    link: i < last ? linkKind(n.id, props.nodes[i + 1].id) : null,
  }))
})

const LINK_TEXT: Record<LinkKind, string> = {
  forward: '关注',
  backward: '关注',
  mutual: '互相关注',
  unknown: '相连',
}

function linkTitle(kind: LinkKind, a: GraphNode, b: GraphNode): string {
  const an = a.nickname || a.id
  const bn = b.nickname || b.id
  if (kind === 'mutual') return `${an} 和 ${bn} 互相关注`
  if (kind === 'forward') return `${an} 关注了 ${bn}`
  if (kind === 'backward') return `${bn} 关注了 ${an}`
  return `${an} 与 ${bn} 相连`
}

function open(id: string) {
  router.push({ path: '/circle', query: { user: id } })
}
</script>

<template>
  <div class="chain" role="list" aria-label="最短路径">
    <div class="chain__track">
      <template v-for="(it, i) in items" :key="it.node.id">
        <button
          type="button"
          role="listitem"
          class="card chain-item"
          :class="{ 'card--end': it.endpoint }"
          :style="{ '--i': i * 2 }"
          :title="`查看 ${it.node.nickname || it.node.id} 的社交圈`"
          @click="open(it.node.id)"
        >
          <span class="card__cap">{{ it.caption }}</span>
          <PersonAvatar
            :name="it.node.nickname || it.node.id"
            :dept="it.node.department"
            :size="it.endpoint ? 60 : 52"
            :anomaly="it.node.is_anomaly === 1"
          />
          <span class="card__name">{{ it.node.nickname || it.node.id }}</span>
          <span class="card__dept">
            <span class="card__dot" :style="{ background: deptColorVar(it.node.department) }" />
            <span class="card__dept-text">{{ it.node.department || '未分组' }}</span>
          </span>
          <span class="card__deg num">度数 {{ it.node.degree }}</span>
        </button>

        <div
          v-if="it.link && items[i + 1]"
          class="link chain-item"
          :class="`link--${it.link}`"
          :style="{ '--i': i * 2 + 1 }"
          :title="linkTitle(it.link, it.node, items[i + 1].node)"
        >
          <span class="link__line" />
          <span class="link__label">
            <ArrowLeft v-if="it.link === 'backward'" :size="15" :stroke-width="2.2" />
            <ArrowLeftRight v-else-if="it.link === 'mutual'" :size="15" :stroke-width="2.2" />
            {{ LINK_TEXT[it.link] }}
            <ArrowRight v-if="it.link === 'forward'" :size="15" :stroke-width="2.2" />
          </span>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.chain {
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scroll-snap-type: x proximity;
  /* room for the endpoint ring + focus outline */
  padding: 6px 4px 18px;
  margin: 0 -4px;
}
.chain__track {
  display: flex;
  align-items: center;
  width: max-content;
}

.card {
  scroll-snap-align: start;
  flex-shrink: 0;
  width: 196px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 18px 16px 20px;
  border-radius: var(--r-card);
  background: var(--bg-raised);
  border: 1px solid var(--hairline);
  box-shadow: var(--shadow-tile);
  color: var(--text);
  text-align: center;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease),
    transform var(--dur-2) var(--ease),
    box-shadow var(--dur-2) var(--ease);
}
:root[data-theme='light'] .card {
  border-color: transparent;
}
.card:hover {
  transform: translateY(-3px);
  border-color: var(--hairline-strong);
}
.card--end,
:root[data-theme='light'] .card--end {
  border: 2px solid var(--accent);
  padding: 17px 15px 19px;
  background-image:
    radial-gradient(ellipse 90% 65% at 50% 0%, var(--accent-soft), transparent 72%),
    var(--tile-sheen);
}
.card--end:hover {
  border-color: var(--accent);
}
.card__cap {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-3);
  margin-bottom: 4px;
}
.card--end .card__cap {
  color: var(--accent);
}
.card__name {
  margin-top: 6px;
  font-size: 20px;
  font-weight: 650;
  letter-spacing: -0.01em;
  line-height: 1.25;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.card__dept {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  font-size: var(--fs-small);
  color: var(--text-2);
}
.card__dept-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.card__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.card__deg {
  font-size: 13px;
  color: var(--text-3);
}

.link {
  position: relative;
  flex-shrink: 0;
  width: 128px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.link__line {
  position: absolute;
  left: 0;
  right: 0;
  top: 50%;
  height: 2px;
  margin-top: -1px;
  background: var(--hairline-strong);
  transform-origin: left center;
  overflow: hidden;
}
.link__line::after {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  width: 42%;
  background: linear-gradient(90deg, transparent, var(--accent), transparent);
  animation: link-comet-fwd 2.1s ease-in-out infinite;
}
.link--backward .link__line::after {
  animation-name: link-comet-back;
}
@keyframes link-comet-fwd {
  0% {
    left: -45%;
  }
  100% {
    left: 105%;
  }
}
@keyframes link-comet-back {
  0% {
    left: 105%;
  }
  100% {
    left: -45%;
  }
}
.link--mutual .link__line {
  background: var(--accent);
  opacity: 0.65;
}
.link__label {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 30px;
  padding: 0 11px;
  border-radius: var(--r-pill);
  border: 1px solid var(--hairline-strong);
  background: var(--bg);
  color: var(--text);
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
}
.link--mutual .link__label {
  color: var(--accent);
  border-color: transparent;
  background:
    linear-gradient(var(--accent-soft), var(--accent-soft)),
    var(--bg);
}

/* Authored entrance: left → right, 60 ms per item */
.chain-item {
  animation: chain-in 520ms var(--ease) backwards;
  animation-delay: calc(var(--i) * 60ms);
}
.link.chain-item .link__line {
  animation: line-draw 520ms var(--ease) backwards;
  animation-delay: calc(var(--i) * 60ms);
}
@keyframes chain-in {
  from {
    opacity: 0;
    transform: translateX(-14px) scale(0.97);
    filter: blur(6px);
  }
  to {
    opacity: 1;
    transform: none;
    filter: none;
  }
}
@keyframes line-draw {
  from {
    transform: scaleX(0);
  }
  to {
    transform: scaleX(1);
  }
}
@media (prefers-reduced-motion: reduce) {
  .chain-item,
  .link.chain-item .link__line {
    animation: none;
  }
}
</style>
