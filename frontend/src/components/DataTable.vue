<script setup lang="ts">
withDefaults(
  defineProps<{
    accessibleTitle: string
    loading?: boolean
  }>(),
  { loading: false },
)
</script>

<template>
  <div class="overflow-x-auto border border-border bg-surface">
    <p
      v-if="loading"
      class="p-4 text-sm text-text-3"
      role="status"
    >
      Loading data...
    </p>
    <table
      v-else
      class="w-full border-collapse text-left text-sm"
    >
      <caption class="sr-only">
        {{ accessibleTitle }}
      </caption>
      <slot />
    </table>
  </div>
</template>
