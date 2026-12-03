import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import {
  DEFAULT_THEME,
  getStoredTheme,
  THEME_STORAGE_KEY,
  useThemeStore,
} from '@/stores/theme'

describe('theme store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    window.localStorage.clear()
    document.documentElement.removeAttribute('data-theme')
  })

  it('starts in the default mode, which is dark', () => {
    const theme = useThemeStore()

    expect(theme.theme).toBe(DEFAULT_THEME)
    expect(theme.isDark).toBe(true)
  })

  it('does not follow the operating system preference', () => {
    // The mode is a project decision, not a team preference.
    expect(DEFAULT_THEME).toBe('dark')
  })

  it('applies the mode to the document data-theme attribute', () => {
    const theme = useThemeStore()

    theme.setMode('light')

    expect(document.documentElement.dataset['theme']).toBe('light')
  })

  it('toggles between both modes and stores the preference', () => {
    const theme = useThemeStore()

    theme.toggle()

    expect(theme.theme).toBe('light')
    expect(theme.isDark).toBe(false)
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')

    theme.toggle()

    expect(theme.theme).toBe('dark')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark')
  })

  it('restores the stored preference before paint', () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, 'light')
    const theme = useThemeStore()

    theme.applyThemeBeforePaint()

    expect(theme.theme).toBe('light')
    expect(document.documentElement.dataset['theme']).toBe('light')
  })

  it('ignores a stored preference that is not a valid mode', () => {
    // Any code can write to `localStorage`.
    window.localStorage.setItem(THEME_STORAGE_KEY, 'morado')
    const theme = useThemeStore()

    theme.applyThemeBeforePaint()

    expect(theme.theme).toBe(DEFAULT_THEME)
  })

  it('getStoredTheme returns null when nothing is stored', () => {
    expect(getStoredTheme()).toBeNull()
  })
})
