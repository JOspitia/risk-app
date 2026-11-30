<script setup lang="ts">
defineProps<{ etiqueta: string; valor: number; descripcion: string }>()
</script>

<template>
  <article class="border border-borde bg-superficie p-4">
    <p class="text-sm text-texto-3">
      {{ etiqueta }}
    </p>
    <p class="mt-1 text-2xl font-semibold tabular-nums text-texto">
      {{ valor }}
    </p>
    <p class="mt-1 text-xs text-texto-3">
      {{ descripcion }}
    </p>
  </article>
</template>
