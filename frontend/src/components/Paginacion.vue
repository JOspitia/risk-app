<script setup lang="ts">
const props = defineProps<{ pagina: number; total: number; tamano: number }>()
const emit = defineEmits<{ cambiar: [pagina: number] }>()
const paginas = () => Math.max(1, Math.ceil(props.total / props.tamano))
</script>

<template>
  <nav
    class="flex items-center justify-end gap-3 text-sm text-texto-2"
    aria-label="Pagination"
  >
    <span>Pagina {{ pagina }} de {{ paginas() }}</span>
    <button
      type="button"
      class="h-8 border border-borde-control px-2 text-texto disabled:opacity-60"
      :disabled="pagina <= 1"
      @click="emit('cambiar', pagina - 1)"
    >
      Anterior
    </button>
    <button
      type="button"
      class="h-8 border border-borde-control px-2 text-texto disabled:opacity-60"
      :disabled="pagina >= paginas()"
      @click="emit('cambiar', pagina + 1)"
    >
      Siguiente
    </button>
  </nav>
</template>
