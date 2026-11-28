<script setup lang="ts">
/**
 * Lista desplegable.
 *
 * Implementa la seccion 10.1 de `docs/ARQUITECTURA-FRONTEND.md`: **el mismo
 * esqueleto que el `CampoTexto`**, con la etiqueta arriba, el campo de 32 px
 * y la ayuda y el error debajo.
 *
 * - **Esquina recta.** El radio no es una opcion de este componente.
 * - El foco lo pone el anillo global de `:focus-visible`.
 * - La etiqueta se conecta con `for` e `id`. Cuando la etiqueta se oculta
 *   (`ocultar-etiqueta`), sigue en el DOM: solo deja de verse. Es lo que
 *   permite un selector dentro de una fila de tabla, donde una etiqueta
 *   visible rompe la retícula.
 */
import { computed, useId } from 'vue'

type Opcion = { valor: string; texto: string }

const idGenerado = useId()

const props = withDefaults(
  defineProps<{
    /**
     * Identificador del campo. Si no se pasa, se genera uno.
     *
     * El `| undefined` explicito es necesario porque el proyecto usa
     * `exactOptionalPropertyTypes`.
     */
    id?: string | undefined
    /** Texto de la etiqueta. Siempre visible, salvo que se oculte. */
    etiqueta: string
    /** Las opciones de la lista. */
    opciones: Opcion[]
    /** Texto de ayuda, debajo del campo. */
    ayuda?: string
    /** Mensaje de error. Cuando esta, el campo se marca y el mensaje aparece. */
    error?: string | null
    /** Texto de la opcion vacia. Sin el, no hay opcion vacia. */
    placeholder?: string | undefined
    /** El campo es obligatorio. */
    requerido?: boolean
    /** El campo esta deshabilitado. */
    deshabilitado?: boolean
    /** La etiqueta no se ve, pero sigue conectada al campo para el lector de pantalla. */
    ocultarEtiqueta?: boolean
  }>(),
  {
    id: undefined,
    ayuda: '',
    error: null,
    placeholder: undefined,
    requerido: false,
    deshabilitado: false,
    ocultarEtiqueta: false,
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
      :class="ocultarEtiqueta ? 'sr-only' : 'text-sm font-semibold text-texto-2'"
      :for="id"
    >{{ etiqueta }}</label>

    <select
      :id="id"
      v-model="modelo"
      class="h-8 w-full border bg-fondo px-2 text-texto disabled:opacity-60"
      :class="error ? 'border-error' : 'border-borde-control'"
      :required="requerido"
      :disabled="deshabilitado"
      :aria-invalid="error ? 'true' : undefined"
      :aria-describedby="describedBy"
    >
      <option
        v-if="placeholder !== undefined"
        value=""
      >
        {{ placeholder }}
      </option>
      <option
        v-for="opcion in opciones"
        :key="opcion.valor"
        :value="opcion.valor"
      >
        {{ opcion.texto }}
      </option>
    </select>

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
