<script setup lang="ts">
/**
 * Aviso dentro del contenido.
 *
 * Borde **izquierdo** de 3 px del color semantico, fondo `--color-superficie-2`
 * y el texto en el color semantico (seccion 10 de
 * `docs/ARQUITECTURA-FRONTEND.md`).
 *
 * **Un error nunca se muestra solo como un aviso flotante**: un aviso
 * flotante se cierra solo y se pierde. Este se queda en la pantalla hasta que
 * se resuelve o hasta que se navega (seccion 12).
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    /** El mensaje. */
    mensaje: string
    /** El color semantico del aviso. */
    tono?: 'error' | 'alerta' | 'exito'
  }>(),
  {
    tono: 'error',
  },
)

const clases = computed(() => {
  switch (props.tono) {
    case 'alerta':
      return 'border-alerta text-alerta-texto'
    case 'exito':
      return 'border-exito text-exito-texto'
    case 'error':
    default:
      return 'border-error text-error-texto'
  }
})

/** El error se anuncia como error; el resto, como estado. */
const rol = computed(() => (props.tono === 'error' ? 'alert' : 'status'))
</script>

<template>
  <p
    class="border-l-3 bg-superficie-2 px-3 py-2 text-sm"
    :class="clases"
    :role="rol"
  >
    {{ mensaje }}
  </p>
</template>
