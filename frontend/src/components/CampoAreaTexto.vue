<script setup lang="ts">
/**
 * Campo de varias lineas.
 *
 * Implementa la seccion 10.1 de `docs/ARQUITECTURA-FRONTEND.md` con el
 * **mismo esqueleto que el `CampoTexto`**: la etiqueta arriba, la ayuda
 * debajo y el error debajo de la ayuda.
 *
 * - Etiqueta arriba, en `--text-sm` 600.
 * - Fondo `--color-fondo`, borde 1 px `--color-borde-control`, texto
 *   `--color-texto` y marcador de posicion `--color-texto-4`.
 * - **Esquina recta.** El radio no es una opcion de este componente.
 * - El foco lo pone el anillo global de `:focus-visible`: el campo no cambia
 *   ni su radio ni su borde al enfocarse.
 * - La ayuda va debajo del campo, antes del error. El error, cuando existe,
 *   esta **siempre visible**: no solo al perder el foco.
 *
 * El alto es de varias lineas y es un parametro: el campo de 32 px es el de
 * una linea (seccion 6), y un JSON Schema no cabe en 32 px. El campo no se
 * estira a lo ancho: `resize-none` para que la maqueta no se rompa.
 */
import { computed, useId } from 'vue'

const idGenerado = useId()

const props = withDefaults(
  defineProps<{
    /**
     * Identificador del campo. Si no se pasa, se genera uno.
     *
     * El `| undefined` explicito es necesario porque el proyecto usa
     * `exactOptionalPropertyTypes`: sin el, un default `undefined` no es un
     * valor valido para el prop.
     */
    id?: string | undefined
    /** Texto de la etiqueta. Siempre visible. */
    etiqueta: string
    /** Texto de ayuda, debajo del campo. */
    ayuda?: string
    /** Mensaje de error. Cuando esta, el campo se marca y el mensaje aparece. */
    error?: string | null
    /** Texto del marcador de posicion. */
    placeholder?: string | undefined
    /** El campo es obligatorio. */
    requerido?: boolean
    /** El campo esta deshabilitado. */
    deshabilitado?: boolean
    /** Numero de lineas visibles. */
    filas?: number
  }>(),
  {
    id: undefined,
    ayuda: '',
    error: null,
    placeholder: undefined,
    requerido: false,
    deshabilitado: false,
    filas: 12,
  },
)

const modelo = defineModel<string>({ default: '' })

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
</script>

<template>
  <div class="flex flex-col gap-1">
    <label
      class="text-sm font-semibold text-texto-2"
      :for="id"
    >{{ etiqueta }}</label>

    <textarea
      :id="id"
      v-model="modelo"
      class="w-full resize-none border bg-fondo px-2 py-1.5 text-texto placeholder:text-texto-4 disabled:opacity-60"
      :class="error ? 'border-error' : 'border-borde-control'"
      :name="id"
      :rows="filas"
      :placeholder="placeholder"
      :required="requerido"
      :disabled="deshabilitado"
      :aria-invalid="error ? 'true' : undefined"
      :aria-describedby="describedBy"
    />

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
