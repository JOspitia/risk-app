<script setup lang="ts">
/**
 * Interruptor del tema: oscuro o claro.
 *
 * `docs/ARQUITECTURA-FRONTEND.md` seccion 4.5. Es un interruptor con
 * etiqueta, no un boton de icono: el modo es una preferencia que se cambia a
 * proposito, y su estado tiene que verse.
 *
 * El interruptor tiene **perilla circular** (seccion 3.2): un interruptor con
 * perilla cuadrada no se reconoce.
 */
import { useTemaStore } from '@/stores/tema'

const tema = useTemaStore()
</script>

<template>
  <label class="flex cursor-pointer items-center gap-2 text-sm text-texto-3">
    <span>Claro</span>

    <button
      type="button"
      role="switch"
      class="relative h-5 w-9 rounded-full border border-borde-control bg-superficie-2"
      :aria-checked="tema.oscuro"
      aria-label="Modo oscuro"
      @click="tema.alternar()"
    >
      <span
        class="absolute top-0.5 h-4 w-4 rounded-full bg-texto-2 transition-[left] duration-120"
        :class="tema.oscuro ? 'left-4' : 'left-0.5'"
      />
    </button>

    <span>Oscuro</span>
  </label>
</template>
