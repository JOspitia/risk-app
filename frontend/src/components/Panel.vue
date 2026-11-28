<script setup lang="ts">
/**
 * Panel.
 *
 * Contenedor de contenido: borde de 1 pixel, fondo `--color-superficie` y
 * padding de 16 px. El titulo, si lo hay, va en `--text-lg` 600 con un borde
 * inferior, y las acciones a la derecha (seccion 10 de
 * `docs/ARQUITECTURA-FRONTEND.md`).
 *
 * **Esquina recta**: un panel contiene informacion, y la informacion no se
 * redondea (seccion 3.2).
 */
withDefaults(
  defineProps<{
    /** Titulo del panel. Sin titulo, el panel es solo el contenido. */
    titulo?: string
  }>(),
  {
    titulo: '',
  },
)
</script>

<template>
  <section class="border border-borde bg-superficie">
    <header
      v-if="titulo !== ''"
      class="flex items-center justify-between gap-4 border-b border-borde px-4 py-2"
    >
      <h2 class="text-lg font-semibold text-texto">
        {{ titulo }}
      </h2>
      <slot name="acciones" />
    </header>

    <div class="p-4">
      <slot />
    </div>
  </section>
</template>
