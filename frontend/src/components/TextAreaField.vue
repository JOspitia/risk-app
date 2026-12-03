<script setup lang="ts">
/**
 * Multiline field.
 *
 * Implements section 10.1 of `docs/FRONTEND-ARCHITECTURE.md` with the
 * **same structure as `TextField`**: label above, help text below the field,
 * and error below the help text.
 *
 * - Label above the field, in `--text-sm` at weight 600.
 * - `--color-background` background, 1 px `--color-control-border` border,
 *   `--color-text` text, and `--color-text-4` placeholder.
 * - **Square corners.** This component does not support a radius option.
 * - Focus is provided by the global `:focus-visible` ring: the field's radius
 *   and border do not change when focused.
 * - Help text appears below the field, before the error. Errors are **always
 *   visible** when present, not only after the field loses focus.
 *
 * The multiline height is configurable: the 32 px field is for a single line
 * (section 6), and a JSON Schema does not fit in 32 px. The field cannot be
 * resized: `resize-none` keeps the layout intact.
 */
import { computed, useId } from 'vue'

const idGenerado = useId()

const props = withDefaults(
  defineProps<{
    /**
     * Field identifier. One is generated when omitted.
     *
     * Explicit `| undefined` is required because the project uses
     * `exactOptionalPropertyTypes`: without it, a default of `undefined` is
     * not a valid prop value.
     */
    id?: string | undefined
    /** Label text. Always visible. */
    label: string
    /** Help text displayed below the field. */
    help?: string
    /** Error message. When present, the field is marked and the message is shown. */
    error?: string | null
    /** Placeholder text. */
    placeholder?: string | undefined
    /** Whether the field is required. */
    required?: boolean
    /** Whether the field is disabled. */
    disabled?: boolean
    /** Number of visible lines. */
    rows?: number
  }>(),
  {
    id: undefined,
    help: '',
    error: null,
    placeholder: undefined,
    required: false,
    disabled: false,
    rows: 12,
  },
)

const modelo = defineModel<string>({ default: '' })

const id = computed(() => props.id ?? idGenerado)
const describedBy = computed(() => {
  const partes: string[] = []
  if (props.help !== '') {
    partes.push(`${id.value}-help`)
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
      class="text-sm font-semibold text-text-2"
      :for="id"
    >{{ label }}</label>

    <textarea
      :id="id"
      v-model="modelo"
      class="w-full resize-none border bg-background px-2 py-1.5 text-text placeholder:text-text-4 disabled:opacity-60"
      :class="error ? 'border-error' : 'border-control-border'"
      :name="id"
      :rows="rows"
      :placeholder="placeholder"
      :required="required"
      :disabled="disabled"
      :aria-invalid="error ? 'true' : undefined"
      :aria-describedby="describedBy"
    />

    <p
      v-if="help !== ''"
      :id="`${id}-help`"
      class="text-xs text-text-3"
    >
      {{ help }}
    </p>

    <p
      v-if="error !== null && error !== ''"
      :id="`${id}-error`"
      class="text-xs text-error-text"
      role="alert"
    >
      {{ error }}
    </p>
  </div>
</template>
