import { onBeforeUnmount, ref, watch, type Ref } from 'vue'

/**
 * Flips to true the first time `el` scrolls into view (once by default).
 * Works with elements that mount later (v-if) because it watches the ref.
 */
export function useInView(
  el: Ref<HTMLElement | null | undefined>,
  options: { threshold?: number; rootMargin?: string; once?: boolean } = {},
) {
  const { threshold = 0.3, rootMargin = '0px', once = true } = options
  const inView = ref(false)
  let io: IntersectionObserver | null = null

  function disconnect() {
    io?.disconnect()
    io = null
  }

  watch(
    el,
    (node) => {
      disconnect()
      if (!node) return
      if (typeof IntersectionObserver === 'undefined') {
        inView.value = true
        return
      }
      io = new IntersectionObserver(
        (entries) => {
          const hit = entries.some((e) => e.isIntersecting)
          if (hit) {
            inView.value = true
            if (once) disconnect()
          } else if (!once) {
            inView.value = false
          }
        },
        { threshold, rootMargin },
      )
      io.observe(node)
    },
    { immediate: true, flush: 'post' },
  )

  onBeforeUnmount(disconnect)
  return inView
}

/** True when the user asked the OS to reduce motion. */
export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}
