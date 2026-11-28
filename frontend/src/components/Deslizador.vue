<script setup lang="ts">
/**
 * Deslizador.
 *
 * Un control de valor numerico con rango: la **temperatura**, la **ventana de
 * contexto** y el **solapamiento** del motor (HU-04).
 *
 * Implementa la seccion 10.1 de `docs/ARQUITECTURA-FRONTEND.md`: etiqueta
 * arriba, control de 32 px, ayuda y error debajo.
 *
 * - La etiqueta se conecta con `for` e `id`.
 * - El valor va en `--font-mono` con cifras tabulares: es un dato, no un
 *   texto corrido.
 * - **Esquina recta**: el control es del sistema, no de consumo.
 * - El error, cuando esta, esta **siempre visible**: no solo al perder el
 *   foco.
 */
import { computed, useId } from 'vue'

const props = withDefaults(
  defineProps<{
    /** Identificador del control. Si no se pasa, se genera uno. */
    id?: string | undefined
    /** Texto de la etiqueta. */
    etiqueta: string
    /** El valor mas bajo del rango. */
    min: number
    /** El valor mas alto del rango. */
    max: number
    /** Cuanto se mueve el valor en cada paso. */
    paso?: number
    /** Texto de ayuda, debajo del control. */
    ayuda?: string
    /** Mensaje de error. Cuando esta, el control se marca y el mensaje aparece. */
    error?: string | null
    /** El control esta deshabilitado. */
    deshabilitado?: boolean
    /**
     * Como se muestra el valor. Sin esta funcion se muestra el numero.
     *
     * Es una funcion y no un texto porque el valor depende del control: la
     * ventana se muestra en tokens y la temperatura con dos decimales.
     */
    formatoValor?: ((valor: number) => string) | undefined
  }>(),
  {
    id: undefined,
    paso: 1,
    ayuda: '',
    error: null,
    deshabilitado: false,
    formatoValor: undefined,
  },
)

const modelo = defineModel<number>({ required: true })

const idGenerado = useId()

const id = computed(() => props.id ?? idGenerado)
const describedBy = computed(() => {
  const partes: string[] = []
  if (props.ayuda !== '') {
    partes.push(`${id.value}-ayuda`)
  }
  if (props.error !== null && props.error !== '') {
    partes.push(`${id.value}-error`)
  }
  return partes.length > 0 ? partes.join(' ') : undefined
})
const textoDelValor = computed(() =>
  props.formatoValor === undefined ? String(modelo.value) : props.formatoValor(modelo.value),
)
</script>

<template>
  <div class="flex flex-col gap-1">
    <div class="flex items-baseline justify-between gap-2">
      <label
        class="text-sm font-semibold text-texto-2"
        :for="id"
      >{{ etiqueta }}</label>

      <span class="font-mono text-sm tabular-nums text-texto-3">{{ textoDelValor }}</span>
    </div>

    <input
      :id="id"
      v-model.number="modelo"
      type="range"
      class="h-8 w-full accent-primario disabled:opacity-60"
      :min="min"
      :max="max"
      :step="paso"
      :disabled="deshabilitado"
      :aria-invalid="error ? 'true' : undefined"
      :aria-describedby="describedBy"
    >

    <p
      v-if="ayuda !== ''"
      :id="`${id}-ayuda`"
      class="text-xs text-texto-3"
    >
      {{ ayuda }}
    </p>

    <p
      v-if="error !== null && error !== ''"
      :id="`${id}-error`"
      class="text-xs text-error-texto"
      role="alert"
    >
      {{ error }}
    </p>
  </div>
</template>
