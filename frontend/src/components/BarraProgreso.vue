<script setup lang="ts">
/**
 * Barra de progreso.
 *
 * Implementa la seccion 10 de `docs/ARQUITECTURA-FRONTEND.md`: 6 px de alto,
 * con el radio de 2 px en los extremos (`rounded-barra`, el unico radio
 * pequeno que le corresponde).
 *
 * - **Va dentro del panel**, en su sitio: una barra flotando sobre el
 *   contenido es uno de los disenos prohibidos (seccion 3.3).
 * - **Sin transicion de `width`**: las transiciones solo comunican cambios de
 *   estado, y `width` es el contenido (seccion 13).
 */
withDefaults(
  defineProps<{
    /** El porcentaje, de 0 a 100. */
    porcentaje: number
    /** El nombre del proceso, para el lector de pantalla. */
    etiqueta?: string
  }>(),
  {
    etiqueta: 'Progreso',
  },
)
</script>

<template>
  <div
    class="h-1.5 w-full bg-superficie-3"
    role="progressbar"
    :aria-label="etiqueta"
    aria-valuemin="0"
    aria-valuemax="100"
    :aria-valuenow="Math.round(porcentaje)"
  >
    <div
      class="h-1.5 rounded-barra bg-primario"
      :style="{ width: `${porcentaje}%` }"
    />
  </div>
</template>
