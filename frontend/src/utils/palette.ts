import { computed, nextTick, ref, watch } from 'vue'
import { theme } from '@/stores/theme'

/** Read a CSS custom property from :root (resolved for the active theme). */
export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/** Known campus departments get fixed, stable colors in this order. */
const KNOWN_DEPARTMENTS = [
  '计算机学院',
  '人工智能学院',
  '电子信息学院',
  '数学与统计学院',
  '经济管理学院',
  '数字媒体学院',
]

function hashIndex(key: string, mod: number): number {
  let h = 0
  for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) >>> 0
  return h % mod
}

export function isAnomalyGroup(dept?: string): boolean {
  return Boolean(dept && dept.includes('异常'))
}

/** Index 1..8 of the department color token for a department name. */
export function deptSlot(dept?: string): number {
  const key = (dept || '未分组').trim()
  const known = KNOWN_DEPARTMENTS.indexOf(key)
  if (known >= 0) return known + 1
  // SNAP-style "社群A..H" → letters map in order
  const m = key.match(/社群\s*([A-Z])/)
  if (m) return ((m[1].charCodeAt(0) - 65) % 8) + 1
  return hashIndex(key, 8) + 1
}

/** CSS `var()` reference — use in templates / inline styles. */
export function deptColorVar(dept?: string): string {
  if (isAnomalyGroup(dept)) return 'var(--danger)'
  return `var(--dept-${deptSlot(dept)})`
}

export type AnomalyTypeKey = 'spammer' | 'clique' | 'random_bot'

export const ANOMALY_TYPES: Record<AnomalyTypeKey, { label: string; short: string; story: string; token: string }> = {
  spammer: {
    label: '刷粉营销号',
    short: '刷粉号',
    story: '向全校大量单向关注，几乎没人回关',
    token: '--anom-spammer',
  },
  clique: {
    label: '水军互关团伙',
    short: '水军团伙',
    story: '几个号互相全关注，抱团刷热度',
    token: '--anom-clique',
  },
  random_bot: {
    label: '跨社群机器号',
    short: '机器号',
    story: '随机连接各个院系，好友之间互不认识',
    token: '--anom-bot',
  },
}

/**
 * Resolved (hex) colors for canvas / ECharts, recomputed whenever the theme flips.
 * Usage: const colors = useThemeColors(); colors.value.text, colors.value.dept(name)
 */
export function useThemeColors() {
  const version = ref(0)
  watch(theme, async () => {
    await nextTick()
    version.value++
  })
  return computed(() => {
    void version.value
    void theme.value
    const dept = (name?: string) =>
      isAnomalyGroup(name) ? cssVar('--danger') : cssVar(`--dept-${deptSlot(name)}`)
    return {
      theme: theme.value,
      bg: cssVar('--bg'),
      raised: cssVar('--bg-raised'),
      raised2: cssVar('--bg-raised-2'),
      hairline: cssVar('--hairline'),
      hairlineStrong: cssVar('--hairline-strong'),
      text: cssVar('--text'),
      text2: cssVar('--text-2'),
      text3: cssVar('--text-3'),
      accent: cssVar('--accent'),
      danger: cssVar('--danger'),
      success: cssVar('--success'),
      warning: cssVar('--warning'),
      link: cssVar('--graph-link'),
      linkStrong: cssVar('--graph-link-strong'),
      label: cssVar('--graph-label'),
      glow: cssVar('--graph-glow') === '1',
      font: cssVar('--font'),
      depts: Array.from({ length: 8 }, (_, i) => cssVar(`--dept-${i + 1}`)),
      anomaly: {
        spammer: cssVar('--anom-spammer'),
        clique: cssVar('--anom-clique'),
        random_bot: cssVar('--anom-bot'),
      } as Record<AnomalyTypeKey, string>,
      dept,
    }
  })
}

/** Hex → rgba string with alpha (accepts #rgb / #rrggbb). */
export function withAlpha(hex: string, alpha: number): string {
  let h = hex.replace('#', '').trim()
  if (h.length === 3) h = h.split('').map((c) => c + c).join('')
  const n = parseInt(h, 16)
  if (Number.isNaN(n)) return hex
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`
}
