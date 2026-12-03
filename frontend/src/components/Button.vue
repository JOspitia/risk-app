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

type Variante = 'primary' | 'secundario' | 'fantasma' | 'peligro'

const props = withDefaults(
  defineProps<{
    /** Visual variant. */
    variante?: Variante
    /** Button type when used in a form. */
    type?: 'button' | 'submit' | 'reset'
    /** Whether the button is disabled. */
    disabled?: boolean
  }>(),
  {
    variante: 'secundario',
    type: 'button',
    disabled: false,
  },
)

const clases = computed(() => {
  switch (props.variante) {
    case 'primary':
      return 'bg-primary text-white hover:bg-primary-hover active:bg-primary-active'
    case 'fantasma':
      return 'bg-transparent text-enlace hover:bg-surface-2'
    case 'peligro':
      return 'bg-error text-white hover:opacity-90'
    case 'secundario':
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
