<script setup lang="ts">
/**
 * Dropdown list.
 *
 * Implements section 10.1 of `docs/FRONTEND-ARCHITECTURE.md`: **the same
 * structure as `TextField`**, with a label above, a 32 px field, and help
 * and error messages below.
 *
 * - **Square corners.** This component does not support a radius option.
 * - Focus is provided by the global `:focus-visible` ring.
 * - The label is associated through `for` and `id`. When hidden
 *   (`ocultar-label`), it remains in the DOM and is only visually hidden.
 *   This allows a selector in a table row, where a visible label would break
 *   the grid.
 */
import { computed, useId } from 'vue'

type SelectOption = { value: string; text: string }

const generatedId = useId()

const props = withDefaults(
  defineProps<{
    /**
     * Field identifier. One is generated when omitted.
     *
     * Explicit `| undefined` is required because the project uses
     * `exactOptionalPropertyTypes`.
     */
    id?: string | undefined
    /** Label text. Always visible unless hidden. */
    label: string
    /** Dropdown options. */
     options: SelectOption[]
    /** Help text displayed below the field. */
    help?: string
    /** Error message. When present, the field is marked and the message shown. */
    error?: string | null
    /** Text for the empty option. No empty option is shown when omitted. */
    placeholder?: string | undefined
    /** Whether the field is required. */
    required?: boolean
    /** Whether the field is disabled. */
    disabled?: boolean
    /** Hide the label visually while keeping it associated for screen readers. */
    hideLabel?: boolean
  }>(),
  {
    id: undefined,
    help: '',
    error: null,
    placeholder: undefined,
    required: false,
    disabled: false,
    hideLabel: false,
  },
)

const model = defineModel<string>({ default: '' })

const id = computed(() => props.id ?? generatedId)
const describedBy = computed(() => {
  const describedByIds: string[] = []
  if (props.help !== '') {
    describedByIds.push(`${id.value}-help`)
  }
  if (props.error !== null && props.error !== '') {
    describedByIds.push(`${id.value}-error`)
  }
  return describedByIds.length > 0 ? describedByIds.join(' ') : undefined
})
</script>

<template>
  <div class="flex flex-col gap-1">
    <label
      :class="hideLabel ? 'sr-only' : 'text-sm font-semibold text-text-2'"
      :for="id"
    >{{ label }}</label>

    <select
      :id="id"
      v-model="model"
      class="h-8 w-full border bg-background px-2 text-text disabled:opacity-60"
      :class="error ? 'border-error' : 'border-control-border'"
      :required="required"
      :disabled="disabled"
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
        v-for="option in options"
        :key="option.value"
        :value="option.value"
      >
        {{ option.text }}
      </option>
    </select>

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
