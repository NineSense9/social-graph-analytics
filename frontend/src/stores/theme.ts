import { ref, watch } from 'vue'

export type ThemeName = 'dark' | 'light'

const STORAGE_KEY = 'sga-theme'

function readInitial(): ThemeName {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === 'dark' || saved === 'light') return saved
  } catch {
    /* ignore */
  }
  return 'dark'
}

/** Global reactive theme. Canvas / chart code watches `theme` and redraws. */
export const theme = ref<ThemeName>(readInitial())

export function applyTheme(name: ThemeName) {
  const root = document.documentElement
  root.dataset.theme = name
  root.classList.toggle('dark', name === 'dark') // Element Plus dark css-vars
}

export function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
}

export function initTheme() {
  applyTheme(theme.value)
  watch(theme, (name) => {
    applyTheme(name)
    try {
      localStorage.setItem(STORAGE_KEY, name)
    } catch {
      /* ignore */
    }
  })
}
