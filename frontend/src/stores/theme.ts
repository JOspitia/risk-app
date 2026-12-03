/**
 * The interface theme: dark or light.
 *
 * See section 4.5 of `docs/FRONTEND-ARCHITECTURE.md`.
 *
 * The mode does **not follow the operating system**: it is a project decision,
 * not a team preference. Everyone sees the same screen, and users can
 * explicitly choose light mode.
 *
 * The preference is stored in `localStorage` and **applied before paint** to
 * avoid a flash of the opposite mode on load. The store's
 * `applyThemeBeforePaint()` method is called from `main.ts` before mounting
 * the application.
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

/** The two modes. Dark is the default. */
export type ThemeMode = 'dark' | 'light'

/** Preference key in `localStorage`. */
export const THEME_STORAGE_KEY = 'risk-app.theme'

/** The mode used when no preference is stored. */
export const DEFAULT_THEME: ThemeMode = 'dark'

/**
 * Read the stored preference.
 *
 * Ignore a stored value that is not a valid mode: any code can write to
 * `localStorage`, and an unknown mode would leave the interface without a
 * background.
 */
export function getStoredTheme(): ThemeMode | null {
  try {
    const storedTheme = window.localStorage.getItem(THEME_STORAGE_KEY)
    return storedTheme === 'dark' || storedTheme === 'light' ? storedTheme : null
  } catch {
    // Without `localStorage` (private mode in some browsers), use the default.
    // This is not an error worth showing to the user.
    return null
  }
}

/** Store the preference. */
export function storeTheme(theme: ThemeMode): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme)
  } catch {
    // Without `localStorage`, the theme applies for this tab and is lost on
    // reload. This is acceptable: the preference is a convenience.
  }
}

export const useThemeStore = defineStore('theme', () => {
  const theme = ref<ThemeMode>(DEFAULT_THEME)

  const isDark = computed(() => theme.value === 'dark')

  /**
   * Set the mode on the `<html>` element.
   *
   * The `data-theme` attribute is read by `styles.css`. CSS sets
   * `color-scheme` based on the mode so native browser controls render
   * correctly.
   */
  function applyThemeToDocument(): void {
    document.documentElement.dataset['theme'] = theme.value
  }

  /**
   * Apply the mode before mounting the application.
   *
   * Called from `main.ts`. Without this, the page paints with the default
   * mode and then changes, causing a one-frame flash.
   */
  function applyThemeBeforePaint(): void {
    const storedTheme = getStoredTheme()
    if (storedTheme !== null) {
      theme.value = storedTheme
    }
    applyThemeToDocument()
  }

/** Toggle the mode and store it. */
  function toggle(): void {
    theme.value = isDark.value ? 'light' : 'dark'
    applyThemeToDocument()
    storeTheme(theme.value)
  }

/** Set a specific mode and store it. */
  function setMode(mode: ThemeMode): void {
    theme.value = mode
    applyThemeToDocument()
    storeTheme(mode)
  }

  return {
    theme,
    isDark,
    applyThemeToDocument,
    applyThemeBeforePaint,
    toggle,
    setMode,
  }
})
