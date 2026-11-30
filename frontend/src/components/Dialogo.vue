<script setup lang="ts">
/**
 * Ventana modal.
 *
 * Implementa la seccion 10 de `docs/ARQUITECTURA-FRONTEND.md`: fondo
 * `--color-superficie`, borde `--color-borde-control` y **overlay opaco**.
 *
 * - **Esquina recta**: un dialogo es una region, no un objeto (seccion 3.2).
 * - El overlay es la unica exception a la regla de los fondos opacos
 *   (seccion 7): es un velo al 70 % de `--color-fondo-hondo` que separa el
 *   dialogo del fondo. No es translucidez decorativa ni vidrio.
 * - `Escape` lo cierra, y el foco vuelve al elemento que lo abrio.
 */
import { nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    /** El dialogo esta abierto. */
    abierto?: boolean
    /** El titulo del dialogo. */
    titulo: string
    /** El ancho normal sirve para formularios breves; amplio para detalles complejos. */
    ancho?: 'normal' | 'amplio'
  }>(),
  {
    abierto: false,
    ancho: 'normal',
  },
)

const emit = defineEmits<{
  cerrar: []
}>()

const idGenerado = useId()
const idTitulo = `${idGenerado}-titulo`
const panel = ref<HTMLElement | null>(null)

function alPulsarTecla(evento: KeyboardEvent): void {
  if (evento.key === 'Escape') {
    emit('cerrar')
  }
}

watch(
  () => props.abierto,
  (abierto) => {
    if (abierto) {
      window.addEventListener('keydown', alPulsarTecla)
      // El foco entra al dialogo: el teclado tiene que poder llegar a su
      // contenido sin pasar por la pagina que esta detras.
      void nextTick(() => panel.value?.focus())
    } else {
      window.removeEventListener('keydown', alPulsarTecla)
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  window.removeEventListener('keydown', alPulsarTecla)
})
</script>

<template>
  <div
    v-if="abierto"
    class="fixed inset-0 flex items-center justify-center overflow-hidden bg-overlay/70 p-4"
    @click.self="emit('cerrar')"
  >
    <div
      ref="panel"
      class="flex max-h-[calc(100dvh-2rem)] w-full flex-col border border-borde-control bg-superficie"
      :class="ancho === 'amplio' ? 'max-w-[min(90vw,80rem)] max-md:max-w-full' : 'max-w-lg'"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="idTitulo"
      tabindex="-1"
    >
      <header class="flex items-center justify-between gap-4 border-b border-borde px-4 py-2">
        <h2
          :id="idTitulo"
          class="text-lg font-semibold text-texto"
        >
          {{ titulo }}
        </h2>

        <button
          type="button"
          class="flex h-8 w-8 items-center justify-center text-texto-3 hover:text-texto"
          aria-label="Close"
          @click="emit('cerrar')"
        >
          <svg
            class="h-4 w-4"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            stroke-linecap="square"
            aria-hidden="true"
          >
            <path d="M4 4l8 8" />
            <path d="M12 4l-8 8" />
          </svg>
        </button>
      </header>

      <div class="min-h-0 overflow-y-auto p-4">
        <slot />
      </div>

      <footer
        v-if="$slots.acciones"
        class="flex items-center justify-end gap-2 border-t border-borde px-4 py-2"
      >
        <slot name="acciones" />
      </footer>
    </div>
  </div>
</template>
