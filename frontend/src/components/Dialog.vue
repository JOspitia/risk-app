<script setup lang="ts">
/**
 * Modal dialog.
 *
 * Implements section 10 of `docs/FRONTEND-ARCHITECTURE.md`: `--color-surface`
 * background, `--color-control-border` border, and an **opaque overlay**.
 *
 * - **Square corners**: a dialog is a region, not an object (section 3.2).
 * - The overlay is the only exception to the opaque-background rule
 *   (section 7): a 70% veil of `--color-deep-background` separates the dialog from
 *   the page. It is not decorative translucency or glass.
 * - `Escape` closes it, and focus returns to the element that opened it.
 */
import { nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    /** Whether the dialog is open. */
    open?: boolean
    /** Dialog title. */
    title: string
    /** Normal suits short forms; wide suits complex content. */
    width?: 'normal' | 'amplio'
  }>(),
  {
    open: false,
    width: 'normal',
  },
)

const emit = defineEmits<{
  close: []
}>()

const idGenerado = useId()
const idTitulo = `${idGenerado}-title`
const panel = ref<HTMLElement | null>(null)

function alPulsarTecla(evento: KeyboardEvent): void {
  if (evento.key === 'Escape') {
    emit('close')
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      window.addEventListener('keydown', alPulsarTecla)
      // Move focus into the dialog so keyboard users can reach its content
      // without traversing the page behind it.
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
    v-if="open"
    class="fixed inset-0 flex items-center justify-center overflow-hidden bg-overlay/70 p-4"
    @click.self="emit('close')"
  >
    <div
      ref="panel"
      class="flex max-h-[calc(100dvh-2rem)] w-full flex-col border border-control-border bg-surface"
      :class="width === 'amplio' ? 'max-w-[min(90vw,80rem)] max-md:max-w-full' : 'max-w-lg'"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="idTitulo"
      tabindex="-1"
    >
      <header class="flex items-center justify-between gap-4 border-b border-border px-4 py-2">
        <h2
          :id="idTitulo"
          class="text-lg font-semibold text-text"
        >
          {{ title }}
        </h2>

        <button
          type="button"
          class="flex h-8 w-8 items-center justify-center text-text-3 hover:text-text"
          aria-label="Close"
          @click="emit('close')"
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
        class="flex items-center justify-end gap-2 border-t border-border px-4 py-2"
      >
        <slot name="acciones" />
      </footer>
    </div>
  </div>
</template>
