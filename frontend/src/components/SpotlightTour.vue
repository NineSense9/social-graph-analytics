<script setup lang="ts">
/**
 * Cross-Page Interactive Spotlight Guided Tour:
 * - Teleported to <body> at z-index 9992
 * - Full-viewport SVG <mask> cutout with 300ms cubic-bezier(0.22, 1, 0.36, 1) rAF tweening
 * - Glowing accent border + breathing pulse + 4 precision L-corner brackets (pointer-events: none)
 * - Smart collision-avoiding floating glass card with chapter quick-jump bar, linear progress & keyboard nav
 * - Cross-route navigation, clickBefore tab auto-switching, Home slide sync, and 2.5s async waitForSelector
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight, Check, Compass, X } from 'lucide-vue-next'
import {
  TOUR_CHAPTERS,
  TOUR_STEPS,
  useTourStore,
  type TourPlacement,
  type TourStep,
} from '@/stores/tourStore'

interface BoxRect {
  x: number
  y: number
  w: number
  h: number
}

const router = useRouter()
const route = useRoute()
const tour = useTourStore()

const isNarrow = ref(typeof window !== 'undefined' ? window.innerWidth <= 960 : false)
const activeSteps = computed<TourStep[]>(() =>
  isNarrow.value ? TOUR_STEPS.filter((s) => !s.skipOnNarrow) : TOUR_STEPS,
)

const stepIndex = ref(0)
const currentStep = computed<TourStep | null>(() => activeSteps.value[stepIndex.value] ?? null)
const totalSteps = computed(() => activeSteps.value.length)
const isFirst = computed(() => stepIndex.value <= 0)
const isLast = computed(() => stepIndex.value >= totalSteps.value - 1)
const progressPct = computed(() =>
  totalSteps.value ? Math.round(((stepIndex.value + 1) / totalSteps.value) * 100) : 0,
)
const stepBadge = computed(() => {
  const cur = String(stepIndex.value + 1).padStart(2, '0')
  const tot = String(totalSteps.value).padStart(2, '0')
  return `STEP ${cur} / ${tot}`
})

const vw = ref(typeof window !== 'undefined' ? window.innerWidth : 1920)
const vh = ref(typeof window !== 'undefined' ? window.innerHeight : 1080)

/* Animated cutout rect (SVG <mask> + glowing frame stay 100% in sync) */
const cutout = ref<BoxRect>({ x: 0, y: 0, w: 0, h: 0 })
const hasCutout = ref(false)
const locating = ref(false)
const cardEl = ref<HTMLElement | null>(null)
const cardStyle = ref<Record<string, string>>({})

let currentTargetEl: HTMLElement | null = null
let runTicket = 0
let tweenRaf = 0
let relayoutRaf = 0
let settleTimer: ReturnType<typeof setTimeout> | null = null

/* Cubic bezier approximation matching cubic-bezier(0.22, 1, 0.36, 1) */
function easeOutQuintic(t: number): number {
  const p = Math.min(1, Math.max(0, t))
  return 1 - Math.pow(1 - p, 4)
}

function animateCutoutTo(target: BoxRect, immediate = false) {
  cancelAnimationFrame(tweenRaf)
  const reduce =
    typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  if (immediate || !hasCutout.value || reduce) {
    cutout.value = { ...target }
    hasCutout.value = true
    positionCard(target, currentStep.value?.placement ?? 'bottom')
    return
  }
  const from = { ...cutout.value }
  const start = performance.now()
  const dur = 300
  const tick = (now: number) => {
    const t = Math.min(1, (now - start) / dur)
    const e = easeOutQuintic(t)
    cutout.value = {
      x: from.x + (target.x - from.x) * e,
      y: from.y + (target.y - from.y) * e,
      w: from.w + (target.w - from.w) * e,
      h: from.h + (target.h - from.h) * e,
    }
    if (t < 1) {
      tweenRaf = requestAnimationFrame(tick)
    } else {
      cutout.value = { ...target }
    }
  }
  tweenRaf = requestAnimationFrame(tick)
  positionCard(target, currentStep.value?.placement ?? 'bottom')
}

function measureElementRect(el: HTMLElement, padding: number, isNavTarget = false): BoxRect {
  const r = el.getBoundingClientRect()
  const pad = padding
  const minTop = isNavTarget ? 8 : 78
  const x = Math.max(8, r.left - pad)
  const y = Math.max(minTop, r.top - pad)
  const right = Math.min(vw.value - 8, r.right + pad)
  const bottom = Math.min(vh.value - 8, r.bottom + pad)
  return {
    x,
    y,
    w: Math.max(24, right - x),
    h: Math.max(24, bottom - y),
  }
}

function positionCard(rect: BoxRect, preferred: TourPlacement) {
  const W = vw.value
  const H = vh.value
  const cardW = cardEl.value?.offsetWidth || Math.min(416, W - 28)
  const cardH = cardEl.value?.offsetHeight || 286
  const gap = 18
  const margin = 16
  const topSafe = 16

  // If the highlighted target occupies most of the screen, dock cleanly at bottom-right
  const isHuge = rect.w > W * 0.72 && rect.h > H * 0.56
  if (isHuge) {
    cardStyle.value = {
      left: `${Math.max(margin, W - cardW - 24)}px`,
      top: `${Math.max(topSafe, H - cardH - 24)}px`,
    }
    return
  }

  const orderMap: Record<TourPlacement, TourPlacement[]> = {
    right: ['right', 'left', 'bottom', 'top'],
    left: ['left', 'right', 'bottom', 'top'],
    bottom: ['bottom', 'top', 'right', 'left'],
    top: ['top', 'bottom', 'right', 'left'],
  }

  const clamp = (val: number, min: number, max: number) => Math.max(min, Math.min(max, val))

  for (const side of orderMap[preferred]) {
    if (side === 'right' && rect.x + rect.w + gap + cardW <= W - margin) {
      const left = rect.x + rect.w + gap
      const top = clamp(rect.y + rect.h * 0.5 - cardH * 0.5, topSafe, H - cardH - margin)
      cardStyle.value = { left: `${Math.round(left)}px`, top: `${Math.round(top)}px` }
      return
    }
    if (side === 'left' && rect.x - gap - cardW >= margin) {
      const left = rect.x - gap - cardW
      const top = clamp(rect.y + rect.h * 0.5 - cardH * 0.5, topSafe, H - cardH - margin)
      cardStyle.value = { left: `${Math.round(left)}px`, top: `${Math.round(top)}px` }
      return
    }
    if (side === 'bottom' && rect.y + rect.h + gap + cardH <= H - margin) {
      const left = clamp(rect.x + rect.w * 0.5 - cardW * 0.5, margin, W - cardW - margin)
      const top = rect.y + rect.h + gap
      cardStyle.value = { left: `${Math.round(left)}px`, top: `${Math.round(top)}px` }
      return
    }
    if (side === 'top' && rect.y - gap - cardH >= topSafe) {
      const left = clamp(rect.x + rect.w * 0.5 - cardW * 0.5, margin, W - cardW - margin)
      const top = rect.y - gap - cardH
      cardStyle.value = { left: `${Math.round(left)}px`, top: `${Math.round(top)}px` }
      return
    }
  }

  // Fallback: dock cleanly at bottom-right (or top-right if target sits in bottom-right)
  const targetCoversBottomRight =
    rect.x + rect.w > W - cardW - 40 && rect.y + rect.h > H - cardH - 40
  const fallbackTop = targetCoversBottomRight ? Math.max(76, topSafe) : Math.max(topSafe, H - cardH - 22)
  cardStyle.value = {
    left: `${Math.round(Math.max(margin, W - cardW - 22))}px`,
    top: `${Math.round(fallbackTop)}px`,
  }
}

function sleep(ms: number) {
  return new Promise<void>((resolve) => setTimeout(resolve, ms))
}

/** Poll up to 2.5s via rAF until selector mounts with non-zero bounding box. */
function waitForSelector(selector: string, ticket: number, timeoutMs = 2500): Promise<HTMLElement | null> {
  return new Promise((resolve) => {
    const start = performance.now()
    const check = () => {
      if (ticket !== runTicket || !tour.isOpen.value) {
        resolve(null)
        return
      }
      const el = document.querySelector<HTMLElement>(selector)
      if (el) {
        const r = el.getBoundingClientRect()
        if (r.width > 0 && r.height > 0) {
          resolve(el)
          return
        }
      }
      if (performance.now() - start >= timeoutMs) {
        resolve(document.querySelector<HTMLElement>(selector))
        return
      }
      requestAnimationFrame(check)
    }
    check()
  })
}

async function activateStep(idx: number) {
  const steps = activeSteps.value
  if (!steps.length) return
  const clamped = Math.max(0, Math.min(steps.length - 1, idx))
  stepIndex.value = clamped
  const step = steps[clamped]
  const ticket = ++runTicket
  locating.value = true
  currentTargetEl = null
  if (settleTimer) clearTimeout(settleTimer)

  // 1. Cross-page automatic route transition
  if (route.path !== step.route) {
    await router.push(step.route)
    if (ticket !== runTicket || !tour.isOpen.value) return
    // Wait for Vue out-in route transition (~240ms) + DOM mount
    await sleep(340)
    if (ticket !== runTicket || !tour.isOpen.value) return
  }

  // 2. If Home slide is specified, sync Home full-viewport slide deck cleanly
  if (step.route === '/' && step.homeSlide !== undefined) {
    window.dispatchEvent(new CustomEvent('tour:home-slide', { detail: step.homeSlide }))
    await sleep(460)
    if (ticket !== runTicket || !tour.isOpen.value) return
  }

  // 3. Auto-click tab / subview switch before locating target (works both forward & backward)
  if (step.clickBefore) {
    const trigger = await waitForSelector(step.clickBefore, ticket, 2200)
    if (ticket !== runTicket || !tour.isOpen.value) return
    if (trigger) {
      const alreadySelected =
        trigger.getAttribute('aria-selected') === 'true' || trigger.classList.contains('is-active')
      if (!alreadySelected) {
        trigger.click()
        await sleep(240)
        if (ticket !== runTicket || !tour.isOpen.value) return
      }
    }
  }

  // 4. Wait asynchronously up to 2.5s for target element to mount with non-zero size
  const el = await waitForSelector(step.selector, ticket, 2500)
  if (ticket !== runTicket || !tour.isOpen.value) return

  if (!el) {
    locating.value = false
    hasCutout.value = false
    cardStyle.value = {
      left: `${Math.round(Math.max(16, (vw.value - 416) / 2))}px`,
      top: `${Math.round(Math.max(96, (vh.value - 280) / 2))}px`,
    }
    return
  }

  currentTargetEl = el

  // 5. Scroll into view if target sits outside the comfortable viewport band (skip on Home full-screen deck)
  const r0 = el.getBoundingClientRect()
  const isHomeDeck = step.route === '/' && !isNarrow.value
  const outOfView = r0.top < 78 || r0.bottom > vh.value - 24
  if (!isHomeDeck && outOfView) {
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    await sleep(340)
    if (ticket !== runTicket || !tour.isOpen.value) return
  }

  const pad = step.padding ?? 10
  const isNavTarget = step.selector.includes('nav-')
  await nextTick()
  const rect = measureElementRect(el, pad, isNavTarget)
  locating.value = false
  animateCutoutTo(rect, false)

  // 6. Second calibration pass 300ms later once smooth scrolling / animations fully settle
  settleTimer = setTimeout(() => {
    if (ticket !== runTicket || !tour.isOpen.value || !currentTargetEl) return
    const calibrated = measureElementRect(currentTargetEl, pad, isNavTarget)
    animateCutoutTo(calibrated, false)
  }, 300)
}

function nextStep() {
  if (isLast.value) {
    close()
  } else {
    void activateStep(stepIndex.value + 1)
  }
}

function prevStep() {
  if (!isFirst.value) {
    void activateStep(stepIndex.value - 1)
  }
}

function jumpToChapter(chapterId: string) {
  const idx = activeSteps.value.findIndex((s) => s.chapterId === chapterId)
  if (idx >= 0) void activateStep(idx)
}

function close() {
  runTicket++
  cancelAnimationFrame(tweenRaf)
  if (settleTimer) clearTimeout(settleTimer)
  currentTargetEl = null
  hasCutout.value = false
  tour.closeTour()
}

function onRelayout() {
  vw.value = window.innerWidth
  vh.value = window.innerHeight
  isNarrow.value = window.innerWidth <= 960
  if (!tour.isOpen.value || !currentTargetEl || locating.value) return
  cancelAnimationFrame(relayoutRaf)
  relayoutRaf = requestAnimationFrame(() => {
    if (!currentTargetEl || !tour.isOpen.value) return
    const pad = currentStep.value?.padding ?? 10
    const isNavTarget = Boolean(currentStep.value?.selector.includes('nav-'))
    const rect = measureElementRect(currentTargetEl, pad, isNavTarget)
    animateCutoutTo(rect, true)
  })
}

function onKeyDown(e: KeyboardEvent) {
  if (!tour.isOpen.value) return
  if (e.key === 'Escape') {
    e.preventDefault()
    e.stopImmediatePropagation()
    close()
  } else if (e.key === 'ArrowRight' || e.key === 'Enter') {
    e.preventDefault()
    e.stopImmediatePropagation()
    nextStep()
  } else if (e.key === 'ArrowLeft') {
    e.preventDefault()
    e.stopImmediatePropagation()
    prevStep()
  }
}

/* Smart contextual start: open at first step of current page if user is already on a sub-page */
watch(
  () => tour.isOpen.value,
  (open) => {
    if (!open) return
    vw.value = window.innerWidth
    vh.value = window.innerHeight
    isNarrow.value = window.innerWidth <= 960
    const path = tour.startRoute.value || route.path
    const startIdx = path && path !== '/'
      ? Math.max(0, activeSteps.value.findIndex((s) => s.route === path))
      : 0
    void activateStep(startIdx)
  },
)

onMounted(() => {
  window.addEventListener('resize', onRelayout, { passive: true })
  window.addEventListener('scroll', onRelayout, { passive: true, capture: true })
  window.addEventListener('keydown', onKeyDown, true)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(tweenRaf)
  cancelAnimationFrame(relayoutRaf)
  if (settleTimer) clearTimeout(settleTimer)
  window.removeEventListener('resize', onRelayout)
  window.removeEventListener('scroll', onRelayout, true)
  window.removeEventListener('keydown', onKeyDown, true)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="tour-fade">
      <div v-if="tour.isOpen.value" class="tour-root" role="dialog" aria-modal="true" aria-label="交互式功能导览">
        <!-- 1. Full-viewport SVG Spotlight Mask Cutout -->
        <svg class="tour-mask" :width="vw" :height="vh" :viewBox="`0 0 ${vw} ${vh}`" aria-hidden="true">
          <defs>
            <mask id="spotlight-tour-cutout">
              <rect x="0" y="0" :width="vw" :height="vh" fill="#ffffff" />
              <rect
                v-if="hasCutout"
                :x="cutout.x"
                :y="cutout.y"
                :width="cutout.w"
                :height="cutout.h"
                rx="16"
                ry="16"
                fill="#000000"
              />
            </mask>
          </defs>
          <rect
            x="0"
            y="0"
            :width="vw"
            :height="vh"
            class="tour-mask__scrim"
            mask="url(#spotlight-tour-cutout)"
          />
        </svg>

        <!-- 2. Glowing Highlight Frame + 4 Precision Corner Brackets -->
        <div
          v-if="hasCutout"
          class="tour-ring"
          :style="{
            transform: `translate3d(${cutout.x}px, ${cutout.y}px, 0)`,
            width: `${cutout.w}px`,
            height: `${cutout.h}px`,
          }"
          aria-hidden="true"
        >
          <span class="tour-corner tour-corner--tl" />
          <span class="tour-corner tour-corner--tr" />
          <span class="tour-corner tour-corner--bl" />
          <span class="tour-corner tour-corner--br" />
        </div>

        <!-- 3. Smart Collision-Avoiding Floating Tour Card -->
        <section
          v-if="currentStep"
          ref="cardEl"
          class="tour-card"
          :style="cardStyle"
          aria-live="polite"
        >
          <header class="tour-card__head">
            <div class="tour-card__meta">
              <span class="tour-badge num">{{ stepBadge }}</span>
              <span class="tour-page">{{ currentStep.pageLabel }}</span>
            </div>
            <button type="button" class="tour-close" aria-label="关闭功能导览" @click="close">
              <X :size="15" :stroke-width="2.1" />
            </button>
          </header>

          <!-- Clickable Module Chapter Jump Bar -->
          <nav class="tour-chapters" aria-label="导览章节快捷跳转">
            <button
              v-for="ch in TOUR_CHAPTERS"
              :key="ch.id"
              type="button"
              class="tour-ch"
              :class="{ 'is-active': currentStep.chapterId === ch.id }"
              @click="jumpToChapter(ch.id)"
            >
              {{ ch.label }}
            </button>
          </nav>

          <div class="tour-card__body">
            <h3 class="tour-title">
              <Compass :size="17" :stroke-width="2" class="tour-title__icon" />
              <span>{{ currentStep.title }}</span>
            </h3>
            <p class="tour-desc">{{ currentStep.description }}</p>
          </div>

          <div class="tour-progress">
            <div class="tour-progress__track" aria-hidden="true">
              <span class="tour-progress__fill" :style="{ width: `${progressPct}%` }" />
            </div>
            <span class="tour-progress__pct num">{{ progressPct }}%</span>
          </div>

          <footer class="tour-card__foot">
            <button type="button" class="tour-exit" @click="close">退出导览</button>
            <div class="tour-nav">
              <button
                type="button"
                class="tour-btn tour-btn--ghost"
                :disabled="isFirst"
                @click="prevStep"
              >
                <ArrowLeft :size="14" :stroke-width="2" />
                <span>上一步</span>
              </button>
              <button
                type="button"
                class="tour-btn tour-btn--primary"
                @click="nextStep"
              >
                <template v-if="isLast">
                  <Check :size="15" :stroke-width="2.3" />
                  <span>完成导览</span>
                </template>
                <template v-else>
                  <span>下一步</span>
                  <ArrowRight :size="14" :stroke-width="2.2" />
                </template>
              </button>
            </div>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.tour-root {
  position: fixed;
  inset: 0;
  z-index: 9992;
  pointer-events: auto;
}

.tour-mask {
  position: fixed;
  inset: 0;
  display: block;
  width: 100vw;
  height: 100vh;
}
.tour-mask__scrim {
  fill: var(--tour-scrim);
  transition: fill var(--dur-2) var(--ease);
}

/* Glowing highlight frame + 4 calibration corners */
.tour-ring {
  position: fixed;
  left: 0;
  top: 0;
  pointer-events: none;
  border-radius: 16px;
  border: 2px solid var(--accent);
  box-shadow:
    0 0 0 1px color-mix(in srgb, var(--accent) 35%, transparent),
    0 0 28px color-mix(in srgb, var(--accent) 42%, transparent);
  animation: tour-ring-breathe 2.4s ease-in-out infinite;
}
@keyframes tour-ring-breathe {
  0%,
  100% {
    box-shadow:
      0 0 0 1px color-mix(in srgb, var(--accent) 32%, transparent),
      0 0 22px color-mix(in srgb, var(--accent) 36%, transparent);
  }
  50% {
    box-shadow:
      0 0 0 4px color-mix(in srgb, var(--accent) 20%, transparent),
      0 0 36px color-mix(in srgb, var(--accent) 56%, transparent);
  }
}

.tour-corner {
  position: absolute;
  width: 12px;
  height: 12px;
  border-color: var(--accent);
  border-style: solid;
  border-width: 0;
}
.tour-corner--tl {
  top: -6px;
  left: -6px;
  border-top-width: 2px;
  border-left-width: 2px;
  border-top-left-radius: 5px;
}
.tour-corner--tr {
  top: -6px;
  right: -6px;
  border-top-width: 2px;
  border-right-width: 2px;
  border-top-right-radius: 5px;
}
.tour-corner--bl {
  bottom: -6px;
  left: -6px;
  border-bottom-width: 2px;
  border-left-width: 2px;
  border-bottom-left-radius: 5px;
}
.tour-corner--br {
  bottom: -6px;
  right: -6px;
  border-bottom-width: 2px;
  border-right-width: 2px;
  border-bottom-right-radius: 5px;
}

/* Floating glass tour card */
.tour-card {
  position: fixed;
  z-index: 9995;
  width: min(416px, calc(100vw - 28px));
  padding: 18px 20px 16px;
  border-radius: 22px;
  background: var(--nav-bg);
  backdrop-filter: saturate(200%) blur(26px);
  -webkit-backdrop-filter: saturate(200%) blur(26px);
  border: 1px solid var(--hairline-strong);
  box-shadow: var(--shadow-pop);
  color: var(--text);
  transition:
    left 0.3s cubic-bezier(0.22, 1, 0.36, 1),
    top 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}

.tour-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.tour-card__meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.tour-badge {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 9px;
  border-radius: var(--r-pill);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.03em;
  white-space: nowrap;
}
.tour-page {
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tour-close {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: 1px solid var(--hairline);
  background: transparent;
  color: var(--text-2);
  display: inline-grid;
  place-items: center;
  cursor: pointer;
  flex-shrink: 0;
  transition:
    background-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease);
}
.tour-close:hover {
  background: var(--bg-active);
  color: var(--text);
}

/* Chapter quick-jump bar */
.tour-chapters {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  border-radius: var(--r-pill);
  background: var(--bg-raised-2);
  border: 1px solid var(--hairline);
}
.tour-ch {
  flex: 1;
  height: 26px;
  padding: 0 6px;
  border: 0;
  border-radius: var(--r-pill);
  background: transparent;
  color: var(--text-2);
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease);
}
.tour-ch:hover {
  color: var(--text);
  background: var(--bg-hover);
}
.tour-ch.is-active {
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 650;
}

.tour-card__body {
  margin-top: 14px;
}
.tour-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: -0.015em;
  color: var(--text);
}
.tour-title__icon {
  color: var(--accent);
  flex-shrink: 0;
}
.tour-desc {
  margin-top: 8px;
  font-size: 14px;
  line-height: 1.65;
  color: var(--text-2);
}

.tour-progress {
  margin-top: 16px;
  display: flex;
  align-items: center;
  gap: 10px;
}
.tour-progress__track {
  flex: 1;
  height: 4px;
  border-radius: var(--r-pill);
  background: var(--bg-active);
  overflow: hidden;
}
.tour-progress__fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--accent), var(--dept-6));
  transition: width 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}
.tour-progress__pct {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-3);
  min-width: 34px;
  text-align: right;
}

.tour-card__foot {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.tour-exit {
  border: 0;
  background: transparent;
  color: var(--text-3);
  font-size: 13px;
  font-weight: 500;
  padding: 6px 8px;
  margin-left: -8px;
  border-radius: var(--r-pill);
  white-space: nowrap;
  cursor: pointer;
  transition:
    color var(--dur-1) var(--ease),
    background-color var(--dur-1) var(--ease);
}
.tour-exit:hover {
  color: var(--text);
  background: var(--bg-hover);
}
.tour-nav {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.tour-btn {
  height: 34px;
  padding: 0 14px;
  border-radius: var(--r-pill);
  font-size: 13.5px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease),
    color var(--dur-1) var(--ease),
    transform var(--dur-1) var(--ease);
}
.tour-btn:active:not(:disabled) {
  transform: scale(0.97);
}
.tour-btn:disabled {
  opacity: 0.38;
  cursor: not-allowed;
}
.tour-btn--ghost {
  border: 1px solid var(--hairline-strong);
  background: var(--bg-raised-2);
  color: var(--text);
}
.tour-btn--ghost:hover:not(:disabled) {
  background: var(--bg-active);
}
.tour-btn--primary {
  border: 1px solid transparent;
  background: var(--accent);
  color: var(--on-accent);
}
.tour-btn--primary:hover {
  background: var(--accent-hover);
}

.tour-fade-enter-active,
.tour-fade-leave-active {
  transition: opacity 220ms var(--ease);
}
.tour-fade-enter-from,
.tour-fade-leave-to {
  opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
  .tour-ring {
    animation: none;
  }
  .tour-card {
    transition: none;
  }
}
</style>
