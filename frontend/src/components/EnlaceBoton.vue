<script setup lang="ts">
import { computed } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

type Variante = 'primario' | 'secundario' | 'fantasma' | 'peligro'

const props = withDefaults(defineProps<{
  to: RouteLocationRaw
  variante?: Variante
}>(), {
  variante: 'fantasma',
})

const clases = computed(() => {
  const base = 'inline-flex h-8 items-center justify-center px-3 text-base font-medium'
  const variantes: Record<Variante, string> = {
    primario: 'bg-primario text-white hover:bg-primario-hover active:bg-primario-activo',
    secundario: 'border border-borde-control bg-superficie-2 text-texto hover:bg-superficie-3',
    fantasma: 'bg-transparent text-enlace hover:bg-superficie-2',
    peligro: 'bg-error text-white hover:opacity-90',
  }
  return `${base} ${variantes[props.variante]}`
})
</script>

<template>
  <RouterLink
    :to="to"
    :class="clases"
  >
    <slot />
  </RouterLink>
</template>
