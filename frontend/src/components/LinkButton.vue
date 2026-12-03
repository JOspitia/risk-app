<script setup lang="ts">
/**
 * Link that looks like a button.
 *
 * Implements section 10.2 of `docs/FRONTEND-ARCHITECTURE.md`: the same 32 px
 * height, 12 px padding and square corners as `Button.vue`, but rendered as a
 * router link so it navigates instead of submitting.
 *
 * - **Square corners**: the control is a region, not an object (section 3.2).
 * - The variants are the same four as `Button.vue`: primary, secondary, ghost
 *   and danger.
 */
import { computed } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

const props = withDefaults(
  defineProps<{
    /** Destination of the link. */
    to: RouteLocationRaw
    /** Visual variant. */
    variant?: Variant
  }>(),
  {
    variant: 'ghost',
  },
)

const classes = computed(() => {
  const base = 'inline-flex h-8 items-center justify-center px-3 text-base font-medium'
  const variants: Record<Variant, string> = {
    primary: 'bg-primary text-white hover:bg-primary-hover active:bg-primary-active',
    secondary: 'border border-control-border bg-surface-2 text-text hover:bg-surface-3',
    ghost: 'bg-transparent text-enlace hover:bg-surface-2',
    danger: 'bg-error text-white hover:opacity-90',
  }
  return `${base} ${variants[props.variant]}`
})
</script>

<template>
  <RouterLink
    :to="to"
    :class="classes"
  >
    <slot />
  </RouterLink>
</template>
