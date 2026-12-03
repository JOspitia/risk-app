<script setup lang="ts">
/**
 * Inline notice within the content.
 *
 * A 3 px **left border** in the semantic color, a `--color-surface-2`
 * background, and text in the semantic color (section 10 of
 * `docs/FRONTEND-ARCHITECTURE.md`).
 *
 * **Never show an error only as a toast**: a toast disappears automatically
 * and can be missed. This notice remains until the issue is resolved or the
 * user navigates away (section 12).
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    /** Notice text. */
    message: string
    /** Notice semantic tone. */
    tone?: 'error' | 'warning' | 'success'
  }>(),
  {
    tone: 'error',
  },
)

const classes = computed(() => {
  switch (props.tone) {
    case 'warning':
      return 'border-warning text-warning-text'
    case 'success':
      return 'border-success text-success-text'
    case 'error':
    default:
      return 'border-error text-error-text'
  }
})

/** Announce errors as alerts and other notices as status messages. */
const role = computed(() => (props.tone === 'error' ? 'alert' : 'status'))
</script>

<template>
  <p
    class="border-l-3 bg-surface-2 px-3 py-2 text-sm"
    :class="classes"
    :role="role"
  >
    {{ message }}
  </p>
</template>
