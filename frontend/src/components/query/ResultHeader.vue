<script setup lang="ts">
/**
 * Result headline row shared by the three query panels:
 * big sentence + latency pill + a collapsible "查看 Cypher 语句" code block.
 */
import { computed, ref } from 'vue'
import { Check, ChevronDown, Copy, FileText } from 'lucide-vue-next'
import LatencyPill from '@/components/ui/LatencyPill.vue'

const props = withDefaults(
  defineProps<{ ms: number | null | undefined; cypher: string; exportable?: boolean; exporting?: boolean }>(),
  { exportable: false, exporting: false },
)
const emit = defineEmits<{ export: [] }>()

const open = ref(false)
const copied = ref(false)
let copiedTimer: ReturnType<typeof setTimeout> | null = null

const KEYWORDS = new Set([
  'MATCH',
  'OPTIONAL',
  'WHERE',
  'WITH',
  'RETURN',
  'ORDER',
  'BY',
  'DESC',
  'ASC',
  'AND',
  'OR',
  'NOT',
  'DISTINCT',
  'EXISTS',
  'AS',
  'LIMIT',
  'CASE',
  'WHEN',
  'THEN',
  'ELSE',
  'END',
])

type Tok = { t: string; k: 'kw' | 'param' | 'str' | 'label' | 'comment' | 'plain' }

/** Tiny Cypher highlighter → token spans (no v-html). */
const lines = computed<Tok[][]>(() =>
  props.cypher.split('\n').map((line) => {
    if (line.trimStart().startsWith('//')) return [{ t: line, k: 'comment' }]
    const out: Tok[] = []
    const re = /("[^"]*"|\$[A-Za-z_]\w*|:[A-Z][A-Za-z_]*|[A-Za-z_]+|[^A-Za-z_"$:]+|.)/g
    let m: RegExpExecArray | null
    while ((m = re.exec(line))) {
      const t = m[0]
      if (t.startsWith('"')) out.push({ t, k: 'str' })
      else if (t.startsWith('$')) out.push({ t, k: 'param' })
      else if (/^:[A-Z]/.test(t)) out.push({ t, k: 'label' })
      else if (KEYWORDS.has(t)) out.push({ t, k: 'kw' })
      else out.push({ t, k: 'plain' })
    }
    return out
  }),
)

async function copy() {
  try {
    await navigator.clipboard.writeText(props.cypher)
    copied.value = true
    if (copiedTimer) clearTimeout(copiedTimer)
    copiedTimer = setTimeout(() => (copied.value = false), 1600)
  } catch {
    /* clipboard may be unavailable over plain http; ignore */
  }
}
</script>

<template>
  <div class="rh">
    <div class="rh__row">
      <div class="rh__text">
        <h2 class="rh__title"><slot /></h2>
        <p v-if="$slots.sub" class="rh__sub"><slot name="sub" /></p>
      </div>
      <div class="rh__meta">
        <LatencyPill :ms="ms" label="查询耗时" />
        <button
          v-if="exportable"
          type="button"
          class="rh__toggle"
          :disabled="exporting"
          @click="emit('export')"
        >
          <FileText :size="14" :stroke-width="2" />
          {{ exporting ? '正在生成...' : '导出 PDF' }}
        </button>
        <button
          type="button"
          class="rh__toggle"
          :class="{ 'is-open': open }"
          :aria-expanded="open"
          @click="open = !open"
        >
          {{ open ? '收起 Cypher 语句' : '查看 Cypher 语句' }}
          <ChevronDown :size="16" :stroke-width="2" class="rh__chev" />
        </button>
      </div>
    </div>

    <div class="rh__code-wrap" :class="{ 'is-open': open }">
      <div class="rh__code-inner">
        <div class="code">
          <button type="button" class="code__copy" @click="copy">
            <Check v-if="copied" :size="14" :stroke-width="2" />
            <Copy v-else :size="14" :stroke-width="2" />
            {{ copied ? '已复制' : '复制' }}
          </button>
          <pre><code><span v-for="(line, li) in lines" :key="li" class="code__line"><span v-for="(tok, ti) in line" :key="ti" :class="`tk-${tok.k}`">{{ tok.t }}</span></span></code></pre>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rh__row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--s-5);
  flex-wrap: wrap;
}
.rh__text {
  min-width: 0;
  flex: 1 1 520px;
}
.rh__title {
  font-size: 34px;
  line-height: 1.2;
  font-weight: 650;
  letter-spacing: var(--track-tight);
  color: var(--text);
}
.rh__sub {
  margin-top: var(--s-2);
  font-size: var(--fs-small);
  color: var(--text-2);
}
.rh__meta {
  display: flex;
  align-items: center;
  gap: var(--s-3);
  flex-shrink: 0;
}
.rh__toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 12px 0 14px;
  border-radius: var(--r-pill);
  border: 1px solid var(--hairline-strong);
  background: transparent;
  color: var(--text);
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease);
}
.rh__toggle:hover:not(:disabled) {
  background: var(--bg-hover);
}
.rh__toggle:disabled {
  opacity: 0.6;
  cursor: wait;
}
.rh__chev {
  transition: transform var(--dur-2) var(--ease);
}
.rh__toggle.is-open .rh__chev {
  transform: rotate(180deg);
}

/* Collapsible: animate grid row 0fr → 1fr */
.rh__code-wrap {
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  transition:
    grid-template-rows var(--dur-2) var(--ease),
    opacity var(--dur-2) var(--ease),
    margin-top var(--dur-2) var(--ease);
}
.rh__code-wrap.is-open {
  grid-template-rows: 1fr;
  opacity: 1;
  margin-top: var(--s-4);
}
.rh__code-inner {
  overflow: hidden;
  min-height: 0;
}
.code {
  position: relative;
  border-radius: var(--r-card);
  background: var(--bg-inset);
  border: 1px solid var(--hairline);
}
.code pre {
  margin: 0;
  padding: 20px 24px;
  overflow-x: auto;
  font-family: ui-monospace, 'SF Mono', 'Cascadia Mono', 'JetBrains Mono', Consolas, monospace;
  font-size: 15px;
  line-height: 1.7;
  color: var(--text-2);
}
.code__line {
  display: block;
  white-space: pre;
}
.code__copy {
  position: absolute;
  top: 12px;
  right: 12px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 10px;
  border-radius: var(--r-pill);
  border: 1px solid var(--hairline-strong);
  background: var(--bg-raised);
  color: var(--text-2);
  font-size: 13px;
  cursor: pointer;
  transition: color var(--dur-1) var(--ease);
}
.code__copy:hover {
  color: var(--text);
}
.tk-kw {
  color: var(--text);
  font-weight: 600;
}
.tk-param {
  color: var(--accent);
}
.tk-str {
  color: var(--success);
}
.tk-label {
  color: var(--text);
}
.tk-comment {
  color: var(--text-3);
}
</style>
