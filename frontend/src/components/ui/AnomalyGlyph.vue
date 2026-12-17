<script setup lang="ts">
/**
 * Structural fingerprint of an anomaly type, drawn as a tiny network.
 *  spammer    → starburst: one node, many one-way links outward
 *  clique     → knot: six nodes all linked to each other
 *  random_bot → jumps: one node linked into far-apart community clusters
 * `play` triggers the one-time draw-in animation (e.g. when scrolled into view).
 */
import { computed } from 'vue'
import type { AnomalyTypeKey } from '@/utils/palette'

const props = withDefaults(
  defineProps<{
    type: AnomalyTypeKey
    size?: number
    play?: boolean
    detail?: 'full' | 'icon'
  }>(),
  { size: 200, play: true, detail: 'full' },
)

function rng(seed: number) {
  let s = seed
  return () => {
    s = (s * 16807) % 2147483647
    return (s - 1) / 2147483646
  }
}

interface Pt {
  x: number
  y: number
  r: number
  color: string
}
interface Ln {
  x1: number
  y1: number
  x2: number
  y2: number
  color: string
  w: number
  delay: number
}

const C = 100
const deptVars = Array.from({ length: 6 }, (_, i) => `var(--dept-${i + 1})`)

const shape = computed(() => {
  const icon = props.detail === 'icon'
  const pts: Pt[] = []
  const lns: Ln[] = []
  const hub = 'var(--anom-' + (props.type === 'random_bot' ? 'bot' : props.type) + ')'

  if (props.type === 'spammer') {
    const rand = rng(7)
    const n = icon ? 14 : 44
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + rand() * 0.08
      const rad = (icon ? 70 : 64) + rand() * (icon ? 8 : 24)
      const x = C + Math.cos(a) * rad
      const y = C + Math.sin(a) * rad
      lns.push({ x1: C, y1: C, x2: x, y2: y, color: hub, w: icon ? 6 : 1, delay: i * 14 })
      pts.push({ x, y, r: icon ? 0 : 3.4, color: deptVars[i % 6] })
    }
    pts.push({ x: C, y: C, r: icon ? 20 : 8, color: hub })
  } else if (props.type === 'clique') {
    const k = 6
    const rad = icon ? 62 : 48
    const nodes = Array.from({ length: k }, (_, i) => {
      const a = (i / k) * Math.PI * 2 - Math.PI / 2
      return { x: C + Math.cos(a) * rad, y: C + Math.sin(a) * rad }
    })
    let d = 0
    for (let i = 0; i < k; i++)
      for (let j = i + 1; j < k; j++) {
        lns.push({ x1: nodes[i].x, y1: nodes[i].y, x2: nodes[j].x, y2: nodes[j].y, color: hub, w: icon ? 5 : 1.4, delay: d++ * 30 })
      }
    if (!icon) {
      ;[0, 2, 4].forEach((i, idx) => {
        const a = (i / k) * Math.PI * 2 - Math.PI / 2
        const x = C + Math.cos(a) * 86
        const y = C + Math.sin(a) * 86
        lns.push({ x1: nodes[i].x, y1: nodes[i].y, x2: x, y2: y, color: 'var(--text-3)', w: 1, delay: 500 + idx * 40 })
        pts.push({ x, y, r: 3.2, color: deptVars[idx + 1] })
      })
    }
    nodes.forEach((p) => pts.push({ ...p, r: icon ? 15 : 7, color: hub }))
  } else {
    const clusters = 6
    for (let c = 0; c < clusters; c++) {
      const a = (c / clusters) * Math.PI * 2 - Math.PI / 2
      const cx = C + Math.cos(a) * (icon ? 66 : 70)
      const cy = C + Math.sin(a) * (icon ? 66 : 70)
      if (icon) {
        lns.push({ x1: C, y1: C, x2: cx, y2: cy, color: hub, w: 5, delay: c * 40 })
        pts.push({ x: cx, y: cy, r: 13, color: deptVars[c] })
        continue
      }
      const ring = Array.from({ length: 5 }, (_, i) => {
        const b = (i / 5) * Math.PI * 2
        return { x: cx + Math.cos(b) * 11, y: cy + Math.sin(b) * 11 }
      })
      ring.forEach((p, i) => {
        const q = ring[(i + 1) % 5]
        lns.push({ x1: p.x, y1: p.y, x2: q.x, y2: q.y, color: deptVars[c], w: 1, delay: 300 + c * 20 })
        const r2 = ring[(i + 2) % 5]
        lns.push({ x1: p.x, y1: p.y, x2: r2.x, y2: r2.y, color: deptVars[c], w: 0.6, delay: 300 + c * 20 })
      })
      lns.push({ x1: C, y1: C, x2: ring[0].x, y2: ring[0].y, color: hub, w: 1.4, delay: c * 60 })
      ring.forEach((p) => pts.push({ ...p, r: 3, color: deptVars[c] }))
    }
    pts.push({ x: C, y: C, r: icon ? 18 : 8, color: hub })
  }
  return { pts, lns }
})
</script>

<template>
  <svg
    class="glyph"
    :class="{ 'is-playing': play, 'glyph--icon': detail === 'icon' }"
    :width="size"
    :height="size"
    viewBox="0 0 200 200"
    role="img"
    :aria-label="type"
  >
    <g stroke-linecap="round">
      <line
        v-for="(l, i) in shape.lns"
        :key="'l' + i"
        :x1="l.x1"
        :y1="l.y1"
        :x2="l.x2"
        :y2="l.y2"
        :stroke="l.color"
        :stroke-width="l.w"
        class="glyph__line"
        :style="{ animationDelay: `${l.delay}ms` }"
      />
    </g>
    <circle
      v-for="(p, i) in shape.pts"
      :key="'p' + i"
      :cx="p.x"
      :cy="p.y"
      :r="p.r"
      :fill="p.color"
      class="glyph__dot"
      :style="{ animationDelay: `${200 + i * 8}ms` }"
    />
  </svg>
</template>

<style scoped>
.glyph {
  display: block;
  overflow: visible;
}
.glyph__line {
  stroke-opacity: 0.55;
  stroke-dasharray: 160;
  stroke-dashoffset: 0;
}
.glyph--icon .glyph__line {
  stroke-opacity: 0.9;
}
.glyph.is-playing .glyph__line {
  animation: glyph-draw 900ms var(--ease) both;
}
.glyph.is-playing .glyph__dot {
  animation: glyph-pop 600ms var(--ease) both;
  transform-box: fill-box;
  transform-origin: center;
}
@keyframes glyph-draw {
  from {
    stroke-dashoffset: 160;
  }
  to {
    stroke-dashoffset: 0;
  }
}
@keyframes glyph-pop {
  from {
    opacity: 0;
    transform: scale(0.2);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}
</style>
