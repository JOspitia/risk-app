<script setup lang="ts">
/**
 * Estado vacio.
 *
 * Icono de 24 px en `--color-texto-4`, el titulo de lo que falta y que se
 * puede hacer a continuacion (seccion 10 de `docs/ARQUITECTURA-FRONTEND.md`).
 *
 * El texto va **a la izquierda**: no se centra texto que no sea un titulo
 * (seccion 5.2).
 */
withDefaults(
  defineProps<{
    /** Lo que no hay. */
    titulo: string
    /** Que se puede hacer a continuacion. */
    texto?: string
  }>(),
  {
    texto: '',
  },
)
</script>

<template>
  <div class="flex flex-col items-start gap-2 py-4">
    <svg
      class="h-6 w-6 text-texto-4"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.5"
      aria-hidden="true"
    >
      <path d="M4 4h16v16H4z" />
      <path d="M8 9h8" />
      <path d="M8 13h5" />
    </svg>

    <p class="text-base font-semibold text-texto-2">
      {{ titulo }}
    </p>

    <p
      v-if="texto !== ''"
      class="max-w-lg text-sm text-texto-3"
    >
      {{ texto }}
    </p>

    <slot />
  </div>
</template>
