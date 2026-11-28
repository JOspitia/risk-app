<script setup lang="ts">
/**
 * Boton.
 *
 * Implementa la seccion 10.2 de `docs/ARQUITECTURA-FRONTEND.md`:
 *
 * - Alto 32 px, padding 0 12 px, **esquina recta**.
 * - Cuatro variantes: primario, secundario, fantasma y peligro.
 * - **Un solo boton primario por pantalla.** Si hay dos, uno de los dos no es
 *   prioritario.
 */
import { computed } from 'vue'

type Variante = 'primario' | 'secundario' | 'fantasma' | 'peligro'

const props = withDefaults(
  defineProps<{
    /** Variante visual. */
    variante?: Variante
    /** Tipo del boton dentro del formulario. */
    type?: 'button' | 'submit' | 'reset'
    /** El boton esta deshabilitado. */
    deshabilitado?: boolean
  }>(),
  {
    variante: 'secundario',
    type: 'button',
    deshabilitado: false,
  },
)

const clases = computed(() => {
  switch (props.variante) {
    case 'primario':
      return 'bg-primario text-white hover:bg-primario-hover active:bg-primario-activo'
    case 'fantasma':
      return 'bg-transparent text-enlace hover:bg-superficie-2'
    case 'peligro':
      return 'bg-error text-white hover:opacity-90'
    case 'secundario':
    default:
      return 'border border-borde-control bg-superficie-2 text-texto hover:bg-superficie-3'
  }
})
</script>

<template>
  <button
    class="inline-flex h-8 items-center justify-center px-3 text-base font-medium disabled:pointer-events-none disabled:opacity-60"
    :class="clases"
    :type="type"
    :disabled="deshabilitado"
  >
    <slot />
  </button>
</template>
