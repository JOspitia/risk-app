<script setup lang="ts">
/**
 * Toolbar.
 *
 * A row of filters and actions. It wraps instead of overflowing, so a narrow
 * screen keeps every action reachable. The dense variant tightens the gap for
 * a toolbar that carries many actions, like the one of the report studio.
 */
withDefaults(defineProps<{ dense?: boolean }>(), { dense: false })
</script>

<template>
  <div
    class="flex flex-wrap items-end border-b border-border bg-surface px-4 py-3"
    :class="dense ? 'gap-2' : 'gap-3'"
  >
    <slot />
  </div>
</template>
