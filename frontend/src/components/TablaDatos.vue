<script setup lang="ts">
withDefaults(
  defineProps<{
    tituloAccesible: string
    cargando?: boolean
  }>(),
  { cargando: false },
)
</script>

<template>
  <div class="overflow-x-auto border border-borde bg-superficie">
    <p
      v-if="cargando"
      class="p-4 text-sm text-texto-3"
      role="status"
    >
      Loading data...
    </p>
    <table
      v-else
      class="w-full border-collapse text-left text-sm"
    >
      <caption class="sr-only">
        {{ tituloAccesible }}
      </caption>
      <slot />
    </table>
  </div>
</template>
