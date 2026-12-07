<script setup lang="ts">
/**
 * Panel heading.
 *
 * Section 10 of `docs/FRONTEND-ARCHITECTURE.md`: `--text-lg` at weight 600,
 * a bottom border, and the actions on the right.
 *
 * It is the heading of `Panel`, extracted as a component of its own so that
 * every panel heading is drawn the same way and no screen draws its own.
 */
</script>

<template>
  <header class="flex items-center justify-between gap-4 border-b border-border px-4 py-2">
    <h2 class="text-lg font-semibold text-text">
      <slot />
    </h2>
    <slot name="actions" />
  </header>
</template>
