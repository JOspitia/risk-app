<script setup lang="ts">
/**
 * Form field.
 *
 * Implements section 10.1 of `docs/FRONTEND-ARCHITECTURE.md`:
 *
 * - Label above the field, in `--text-sm` at weight 600.
 * - 40 px field, `--color-background` background, `--color-control-border` border.
 * - **Square corners.** This component does not support a radius option.
 * - Focus is provided by the global `:focus-visible` ring: the field's radius
 *   and border do not change when focused.
 * - Help text appears below the field, before the error. Errors are **always
 *   visible** when present, not only after the field loses focus.
 */
import { computed, useId } from 'vue'

const generatedId = useId()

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
    /** Input type. */
    type?: 'text' | 'email' | 'password' | 'search' | 'url' | 'date'
    /** The maximum number of characters the field accepts. */
    maxlength?: number | undefined
    /** Help text displayed below the field. */
    help?: string
    /** Error message. When present, the field is marked and the message is shown. */
    error?: string | null
    /** Placeholder text. */
    placeholder?: string | undefined
    /** Browser `autocomplete` value. */
    autocomplete?: string | undefined
    /** Whether the field is required. */
    required?: boolean
    /** Whether the field is disabled. */
    disabled?: boolean
  }>(),
  {
    id: undefined,
    type: 'text',
    maxlength: undefined,
    help: '',
    error: null,
    placeholder: undefined,
    autocomplete: undefined,
    required: false,
    disabled: false,
  },
)

const model = defineModel<string>({ default: '' })

const id = computed(() => props.id ?? generatedId)
const describedBy = computed(() => {
  const parts: string[] = []
  if (props.help !== '') {
    parts.push(`${id.value}-help`)
  }
  if (props.error !== null && props.error !== '') {
    parts.push(`${id.value}-error`)
  }
  return parts.length > 0 ? parts.join(' ') : undefined
})
</script>

<template>
  <div class="flex flex-col gap-1">
    <label
      class="text-sm font-semibold text-text-2"
      :for="id"
    >{{ label }}</label>

    <input
      :id="id"
      v-model="model"
      class="h-8 w-full border bg-background px-2 text-text placeholder:text-text-4 disabled:opacity-60"
      :class="error ? 'border-error' : 'border-control-border'"
      :type="type"
      :name="id"
      :placeholder="placeholder"
      :maxlength="maxlength"
      :autocomplete="autocomplete"
      :required="required"
      :disabled="disabled"
      :aria-invalid="error ? 'true' : undefined"
      :aria-describedby="describedBy"
    >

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
