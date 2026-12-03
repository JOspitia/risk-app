<script setup lang="ts">
/**
 * Progress bar.
 *
 * Implements section 10 of `docs/FRONTEND-ARCHITECTURE.md`: 7.5 px tall, with
 * 2 px end caps (`rounded-bar`, the only small radius allowed here).
 *
 * - **Keep it inside the panel**, in its place: a bar floating above the
 *   content is a prohibited design (section 3.3).
 * - **No `width` transition**: transitions communicate state changes, while
 *   `width` is content (section 13).
 */
withDefaults(
  defineProps<{
    /** Progress percentage from 0 to 100. */
    percentage: number
    /** Process name for screen readers. */
    label?: string
  }>(),
  {
    label: 'Progress',
  },
)
</script>

<template>
  <div
    class="h-1.5 w-full bg-surface-3"
    role="progressbar"
    :aria-label="label"
    aria-valuemin="0"
    aria-valuemax="100"
    :aria-valuenow="Math.round(percentage)"
  >
    <div
      class="h-1.5 rounded-bar bg-primary"
      :style="{ width: `${percentage}%` }"
    />
  </div>
</template>
