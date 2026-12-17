<script setup lang="ts">
/**
 * Structural fingerprint of an anomaly type, rendered with luminous halos & crisp geometry:
 *  spammer    → 52-ray starburst radiating from a glowing red core to multi-colored community dots
 *  clique     → K6 hexagon complete subgraph with glowing red nodes and feeder threads
 *  random_bot → glowing red bot shooting bridge beams into 6 hexagonal colored community rosettes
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
  { size: 220, play: true, detail: 'full' },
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
  glow?: boolean
}
interface Ln {
  x1: number
  y1: number
  x2: number
  y2: number
  color: string
  w: number
  opacity: number
  delay: number
}

const C = 110
const deptVars = Array.from({ length: 6 }, (_, i) => `var(--dept-${i + 1})`)

const shape = computed(() => {
  const icon = props.detail === 'icon'
  const pts: Pt[] = []
  const lns: Ln[] = []
  const hub = 'var(--anom-' + (props.type === 'random_bot' ? 'bot' : props.type) + ')'

  if (props.type === 'spammer') {
    const rand = rng(19)
    const n = icon ? 14 : 52
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + (rand() - 0.5) * 0.05
      const ring = i % 2 === 0 ? 78 + rand() * 14 : 58 + rand() * 14
      const rad = icon ? 76 : ring
      const x = C + Math.cos(a) * rad
      const y = C + Math.sin(a) * rad
      lns.push({
        x1: C,
        y1: C,
        x2: x,
        y2: y,
        color: hub,
        w: icon ? 6 : 1.05,
        opacity: icon ? 0.9 : 0.42,
        delay: i * 10,
      })
      if (!icon) {
        pts.push({ x, y, r: 2.9 + (i % 3) * 0.45, color: deptVars[(i + Math.floor(i / 4)) % 6] })
      }
    }
    pts.push({ x: C, y: C, r: icon ? 22 : 9.5, color: hub, glow: !icon })
  } else if (props.type === 'clique') {
    const k = 6
    const rad = icon ? 66 : 54
    const nodes = Array.from({ length: k }, (_, i) => {
      const a = (i / k) * Math.PI * 2 - Math.PI / 6
      return { x: C + Math.cos(a) * rad, y: C + Math.sin(a) * rad, a }
    })
    let d = 0
    for (let i = 0; i < k; i++) {
      for (let j = i + 1; j < k; j++) {
        lns.push({
          x1: nodes[i].x,
          y1: nodes[i].y,
          x2: nodes[j].x,
          y2: nodes[j].y,
          color: hub,
          w: icon ? 5.2 : 1.45,
          opacity: icon ? 0.9 : 0.55,
          delay: d++ * 26,
        })
      }
    }
    if (!icon) {
      ;[0, 2, 3, 5].forEach((i, idx) => {
        const a = nodes[i].a + (idx % 2 === 0 ? -0.18 : 0.18)
        const x = C + Math.cos(a) * 94
        const y = C + Math.sin(a) * 94
        lns.push({
          x1: nodes[i].x,
          y1: nodes[i].y,
          x2: x,
          y2: y,
          color: hub,
          w: 0.95,
          opacity: 0.26,
          delay: 420 + idx * 35,
        })
        pts.push({ x, y, r: 2.8, color: deptVars[idx] })
      })
    }
    nodes.forEach((p) => pts.push({ x: p.x, y: p.y, r: icon ? 16 : 7.6, color: hub, glow: !icon }))
  } else {
    const clusters = 6
    for (let c = 0; c < clusters; c++) {
      const a = (c / clusters) * Math.PI * 2 - Math.PI / 6
      const cx = C + Math.cos(a) * (icon ? 72 : 76)
      const cy = C + Math.sin(a) * (icon ? 72 : 76)
      if (icon) {
        lns.push({ x1: C, y1: C, x2: cx, y2: cy, color: hub, w: 5.2, opacity: 0.9, delay: c * 36 })
        pts.push({ x: cx, y: cy, r: 14, color: deptVars[c] })
        continue
      }
      const m = 6
      const ring = Array.from({ length: m }, (_, i) => {
        const b = a + Math.PI + (i / m) * Math.PI * 2
        return { x: cx + Math.cos(b) * 14, y: cy + Math.sin(b) * 14 }
      })
      for (let i = 0; i < m; i++) {
        const p = ring[i]
        const q = ring[(i + 1) % m]
        const opp = ring[(i + 2) % m]
        lns.push({ x1: p.x, y1: p.y, x2: q.x, y2: q.y, color: deptVars[c], w: 1.0, opacity: 0.5, delay: 260 + c * 22 })
        lns.push({ x1: p.x, y1: p.y, x2: opp.x, y2: opp.y, color: deptVars[c], w: 0.7, opacity: 0.28, delay: 280 + c * 22 })
      }
      // Bridge ray from central bot into closest member of this distant cluster
      lns.push({
        x1: C,
        y1: C,
        x2: ring[0].x,
        y2: ring[0].y,
        color: hub,
        w: 1.35,
        opacity: 0.55,
        delay: c * 55,
      })
      ring.forEach((p) => pts.push({ ...p, r: 3.1, color: deptVars[c] }))
    }
    pts.push({ x: C, y: C, r: icon ? 20 : 9, color: hub, glow: !icon })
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
    viewBox="0 0 220 220"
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
        :stroke-opacity="l.opacity"
        class="glyph__line"
        :style="{ animationDelay: `${l.delay}ms` }"
      />
    </g>
    <template v-for="(p, i) in shape.pts" :key="'p' + i">
      <circle
        v-if="p.glow"
        :cx="p.x"
        :cy="p.y"
        :r="p.r * 2.35"
        :fill="p.color"
        fill-opacity="0.24"
        class="glyph__dot glyph__halo"
        :style="{ animationDelay: `${180 + i * 7}ms, ${900 + (i % 5) * 260}ms` }"
      />
      <circle
        :cx="p.x"
        :cy="p.y"
        :r="p.r"
        :fill="p.color"
        class="glyph__dot"
        :style="{ animationDelay: `${180 + i * 7}ms` }"
      />
    </template>
  </svg>
</template>

<style scoped>
.glyph {
  display: block;
  overflow: visible;
}
.glyph__line {
  stroke-dasharray: 180;
  stroke-dashoffset: 0;
}
.glyph.is-playing .glyph__line {
  animation: glyph-draw 880ms var(--ease) both;
}
.glyph.is-playing .glyph__dot {
  animation: glyph-pop 560ms var(--ease) both;
  transform-box: fill-box;
  transform-origin: center;
}
.glyph.is-playing .glyph__halo {
  animation:
    glyph-pop 560ms var(--ease) both,
    glyph-breathe 2.8s ease-in-out infinite;
}
@keyframes glyph-breathe {
  0%,
  100% {
    transform: scale(1);
    fill-opacity: 0.2;
  }
  50% {
    transform: scale(1.28);
    fill-opacity: 0.36;
  }
}
@keyframes glyph-draw {
  from {
    stroke-dashoffset: 180;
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
