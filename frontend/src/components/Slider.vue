<script setup lang="ts">
/**
 * Slider.
 *
 * A numeric control with a range: the model's **temperature**, **context
 * window**, and **overlap** (HU-04).
 *
 * Implements section 10.1 of `docs/FRONTEND-ARCHITECTURE.md`: label above,
 * 32 px control, and help and error messages below.
 *
 * - The label is associated with the control through `for` and `id`.
 * - The value uses `--font-mono` with tabular numerals: it is data, not
 *   running text.
 * - **Square corners**: this is a system control, not a consumer control.
 * - Errors are **always visible** when present, not only after the control
 *   loses focus.
 */
import { computed, useId } from 'vue'

const props = withDefaults(
  defineProps<{
    /** Control identifier. One is generated when omitted. */
    id?: string | undefined
    /** Label text. */
    label: string
    /** Lowest value in the range. */
    min: number
    /** Highest value in the range. */
    max: number
    /** Amount the value changes with each step. */
    step?: number
    /** Help text displayed below the control. */
    help?: string
    /** Error message. When present, the control is marked and the message is shown. */
    error?: string | null
    /** Whether the control is disabled. */
    disabled?: boolean
    /**
     * How to display the value. The number is shown when this function is omitted.
     *
     * This is a function rather than fixed text because the formatting depends
     * on the control: the context window is shown in tokens and temperature to
     * two decimal places.
     */
    formatValue?: ((valor: number) => string) | undefined
  }>(),
  {
    id: undefined,
    step: 1,
    help: '',
    error: null,
    disabled: false,
    formatValue: undefined,
  },
)

const modelo = defineModel<number>({ required: true })

const idGenerado = useId()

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
const textoDelValor = computed(() =>
  props.formatValue === undefined ? String(modelo.value) : props.formatValue(modelo.value),
)
</script>

<template>
  <div class="flex flex-col gap-1">
    <div class="flex items-baseline justify-between gap-2">
      <label
        class="text-sm font-semibold text-text-2"
        :for="id"
      >{{ label }}</label>

      <span class="font-mono text-sm tabular-nums text-text-3">{{ textoDelValor }}</span>
    </div>

    <input
      :id="id"
      v-model.number="modelo"
      type="range"
      class="h-8 w-full accent-primary disabled:opacity-60"
      :min="min"
      :max="max"
      :step="step"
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
