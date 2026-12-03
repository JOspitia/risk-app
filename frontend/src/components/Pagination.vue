<script setup lang="ts">
const props = defineProps<{ page: number; total: number; size: number }>()
const emit = defineEmits<{ change: [page: number] }>()
const totalPages = () => Math.max(1, Math.ceil(props.total / props.size))
</script>

<template>
  <nav
    class="flex items-center justify-end gap-3 text-sm text-text-2"
    aria-label="Pagination"
  >
    <span>Page {{ page }} of {{ totalPages() }}</span>
    <button
      type="button"
      class="h-8 border border-control-border px-2 text-text disabled:opacity-60"
      :disabled="page <= 1"
      @click="emit('change', page - 1)"
    >
      Previous
    </button>
    <button
      type="button"
      class="h-8 border border-control-border px-2 text-text disabled:opacity-60"
      :disabled="page >= totalPages()"
      @click="emit('change', page + 1)"
    >
      Next
    </button>
  </nav>
</template>
