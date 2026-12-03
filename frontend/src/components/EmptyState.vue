<script setup lang="ts">
/**
 * Empty state.
 *
 * A 24 px icon in `--color-text-4`, a title describing what is missing, and
 * the next available action (section 10 of `docs/FRONTEND-ARCHITECTURE.md`).
 *
 * Text is **left-aligned**: only titles are centered (section 5.2).
 */
withDefaults(
  defineProps<{
    /** Description of what is missing. */
    title: string
    /** What can be done next. */
    text?: string
  }>(),
  {
    text: '',
  },
)
</script>

<template>
  <div class="flex flex-col items-start gap-2 py-4">
    <svg
      class="h-6 w-6 text-text-4"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.5"
      aria-hidden="true"
    >
      <path d="M4 4h16v16H4z" />
      <path d="M8 9h8" />
      <path d="M8 13h5" />
    </svg>

    <p class="text-base font-semibold text-text-2">
      {{ title }}
    </p>

    <p
      v-if="text !== ''"
      class="max-w-lg text-sm text-text-3"
    >
      {{ text }}
    </p>

    <slot />
  </div>
</template>
