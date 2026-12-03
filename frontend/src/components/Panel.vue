<script setup lang="ts">
/**
 * Panel.
 *
 * Content container: 1-pixel border, `--color-surface` background, and
 * 20-pixel padding. When present, the title uses `--text-lg` at weight 600
 * with a bottom border; actions are aligned to the right (section 10 of
 * `docs/FRONTEND-ARCHITECTURE.md`).
 *
 * **Square corners**: a panel contains information, and information containers
 * are not rounded (section 3.2).
 *
 * **The content scrolls sideways when it does not fit** (ADR-81): a table keeps
 * its columns and the panel keeps its title, instead of pushing the page.
 */
withDefaults(
  defineProps<{
    /** Panel title. Without one, the panel contains only its content. */
    title?: string
  }>(),
  {
    title: '',
  },
)
</script>

<template>
  <section class="border border-border bg-surface">
    <header
      v-if="title !== ''"
      class="flex items-center justify-between gap-4 border-b border-border px-4 py-2"
    >
      <h2 class="text-lg font-semibold text-text">
        {{ title }}
      </h2>
      <slot name="actions" />
    </header>

    <!--
      The content scrolls sideways when it does not fit, instead of pushing the
      page: a table keeps its columns and the panel keeps its title (ADR-81).
    -->
    <div class="overflow-x-auto p-4">
      <slot />
    </div>
  </section>
</template>
