<script setup lang="ts">
/**
 * Campo de formulario.
 *
 * Implementa la seccion 10.1 de `docs/ARQUITECTURA-FRONTEND.md`:
 *
 * - Etiqueta arriba, en `--text-sm` 600.
 * - Campo de 32 px, fondo `--color-fondo`, borde `--color-borde-control`.
 * - **Esquina recta.** El radio no es una opcion de este componente.
 * - El foco lo pone el anillo global de `:focus-visible`: el campo no cambia
 *   ni su radio ni su borde al enfocarse.
 * - La ayuda va debajo del campo, antes del error. El error, cuando existe,
 *   esta **siempre visible**: no solo al perder el foco.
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
    /** Tipo del input. */
    tipo?: 'text' | 'email' | 'password' | 'search' | 'url'
    /** Texto de ayuda, debajo del campo. */
    ayuda?: string
    /** Mensaje de error. Cuando esta, el campo se marca y el mensaje aparece. */
    error?: string | null
    /** Texto del marcador de posicion. */
    placeholder?: string | undefined
    /** Valor de `autocomplete` del navegador. */
    autocomplete?: string | undefined
    /** El campo es obligatorio. */
    requerido?: boolean
    /** El campo esta deshabilitado. */
    deshabilitado?: boolean
  }>(),
  {
    id: undefined,
    tipo: 'text',
    ayuda: '',
    error: null,
    placeholder: undefined,
    autocomplete: undefined,
    requerido: false,
    deshabilitado: false,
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

    <input
      :id="id"
      v-model="modelo"
      class="h-8 w-full border bg-fondo px-2 text-texto placeholder:text-texto-4 disabled:opacity-60"
      :class="error ? 'border-error' : 'border-borde-control'"
      :type="tipo"
      :name="id"
      :placeholder="placeholder"
      :autocomplete="autocomplete"
      :required="requerido"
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
