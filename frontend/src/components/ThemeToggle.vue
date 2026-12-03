<script setup lang="ts">
/**
 * Theme toggle: dark or light.
 *
 * Section 4.5 of `docs/FRONTEND-ARCHITECTURE.md`. This is a toggle with a
 * label, not an icon button: the mode is a preference changed deliberately,
 * and its status must be visible.
 *
 * The toggle has a **circular knob** (section 3.2): a toggle with a square
 * knob is not recognizable.
 */
import { useThemeStore } from '@/stores/theme'

const theme = useThemeStore()
</script>

<template>
  <!--
    The mode labels are hidden on a phone: the switch keeps its accessible name
    and the top bar does not overflow at 360 px (ADR-81).
  -->
  <label class="flex cursor-pointer items-center gap-2 text-sm text-text-3">
     <span class="hidden sm:inline">Light</span>

    <button
      type="button"
      role="switch"
      class="relative h-5 w-9 rounded-full border border-control-border bg-surface-2"
      :aria-checked="theme.isDark"
      aria-label="Dark mode"
      @click="theme.toggle()"
    >
      <span
        class="absolute top-0.5 h-4 w-4 rounded-full bg-text-2 transition-[left] duration-120"
        :class="theme.isDark ? 'left-4' : 'left-0.5'"
      />
    </button>

     <span class="hidden sm:inline">Dark</span>
  </label>
</template>
