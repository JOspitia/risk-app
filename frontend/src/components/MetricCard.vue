<script setup lang="ts">
defineProps<{ label: string; value: number; description: string }>()
</script>

<template>
  <article class="border border-border bg-surface p-4">
    <p class="text-sm text-text-3">
      {{ label }}
    </p>
    <p class="mt-1 text-2xl font-semibold tabular-nums text-text">
      {{ value }}
    </p>
    <p class="mt-1 text-xs text-text-3">
      {{ description }}
    </p>
  </article>
</template>
