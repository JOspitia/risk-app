<script setup lang="ts">
/**
 * Status badge.
 *
 * Implements section 10 of `docs/FRONTEND-ARCHITECTURE.md`: a label with a dot
 * and a **2 px radius** (`rounded-badge`). It is the only project element
 * with a small radius; without it, the badge looks like another table cell.
 *
 * The background uses a **subtle** semantic color and the text uses its
 * semantic text color (section 4.4): saturated color blocks are too heavy in
 * dense rows.
 *
 * The dot is a 7.5 px SVG circle; a square would look like a rendering artifact.
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    /** Badge label. */
    text: string
    /** Badge semantic tone. */
    tone?: 'success' | 'warning' | 'error' | 'info' | 'neutral'
  }>(),
  {
    tone: 'neutral',
  },
)

const classes = computed(() => {
  switch (props.tone) {
    case 'success':
      return 'bg-success-subtle text-success-text'
    case 'warning':
      return 'bg-warning-subtle text-warning-text'
    case 'error':
      return 'bg-error-subtle text-error-text'
    case 'info':
      return 'bg-primary-subtle text-primary-text'
    case 'neutral':
    default:
      return 'bg-surface-3 text-text-2'
  }
})
</script>

<template>
  <span
    class="inline-flex items-center gap-1 rounded-badge px-1.5 py-0.5 text-xs"
    :class="classes"
  >
    <svg
      class="h-1.5 w-1.5"
      viewBox="0 0 6 6"
      fill="currentColor"
      aria-hidden="true"
    >
      <circle
        cx="3"
        cy="3"
        r="3"
      />
    </svg>
    {{ text }}
  </span>
</template>
