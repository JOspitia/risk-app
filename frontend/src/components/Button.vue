<script setup lang="ts">
/**
 * Button.
 *
 * Implements section 10.2 of `docs/FRONTEND-ARCHITECTURE.md`:
 *
 * - 32 px high, 0 12 px padding, and **square corners**.
 * - Four variants: primary, secondary, ghost, and danger.
 * - **Only one primary button per screen.** If there are two, one is not the
 *   primary action.
 */
import { computed } from 'vue'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

const props = withDefaults(
  defineProps<{
    /** Visual variant. */
    variant?: Variant
    /** Button type when used in a form. */
    type?: 'button' | 'submit' | 'reset'
    /** Whether the button is disabled. */
    disabled?: boolean
  }>(),
  {
    variant: 'secondary',
    type: 'button',
    disabled: false,
  },
)

const clases = computed(() => {
  switch (props.variant) {
    case 'primary':
      return 'bg-primary text-white hover:bg-primary-hover active:bg-primary-active'
    case 'ghost':
      return 'bg-transparent text-enlace hover:bg-surface-2'
    case 'danger':
      return 'bg-error text-white hover:opacity-90'
    case 'secondary':
    default:
      return 'border border-control-border bg-surface-2 text-text hover:bg-surface-3'
  }
})
</script>

<template>
  <button
    class="inline-flex h-8 items-center justify-center px-3 text-base font-medium disabled:pointer-events-none disabled:opacity-60"
    :class="clases"
    :type="type"
    :disabled="disabled"
  >
    <slot />
  </button>
</template>
