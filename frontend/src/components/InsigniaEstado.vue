<script setup lang="ts">
/**
 * Insignia de estado.
 *
 * Implementa la seccion 10 de `docs/ARQUITECTURA-FRONTEND.md`: una etiqueta
 * con un punto, de **radio 2 px** (`rounded-insignia`). Es el unico elemento
 * del proyecto con radio pequeno: sin el, la insignia se confunde con una
 * celda mas de la tabla.
 *
 * El fondo es el **tenue** del color semantico y el texto, el color semantico
 * de texto (seccion 4.4): en una fila densa, un bloque de color saturado pesa
 * demasiado.
 *
 * El punto es un circulo de 6 px dibujado en SVG: un cuadrado se leeria como
 * un artefacto.
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    /** El texto de la insignia. */
    texto: string
    /** El color semantico de la insignia. */
    tono?: 'exito' | 'alerta' | 'error' | 'info' | 'neutro'
  }>(),
  {
    tono: 'neutro',
  },
)

const clases = computed(() => {
  switch (props.tono) {
    case 'exito':
      return 'bg-exito-tenue text-exito-texto'
    case 'alerta':
      return 'bg-alerta-tenue text-alerta-texto'
    case 'error':
      return 'bg-error-tenue text-error-texto'
    case 'info':
      return 'bg-primario-tenue text-primario-texto'
    case 'neutro':
    default:
      return 'bg-superficie-3 text-texto-2'
  }
})
</script>

<template>
  <span
    class="inline-flex items-center gap-1 rounded-insignia px-1.5 py-0.5 text-xs"
    :class="clases"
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
    {{ texto }}
  </span>
</template>
