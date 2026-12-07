<script setup lang="ts">
/**
 * The table with its header, its rows, and its empty state (section 10 of
 * `docs/FRONTEND-ARCHITECTURE.md`).
 *
 * **The frame belongs to the component**: the table draws its own border and
 * background, so a table that lives inside a `Panel` asks for the bare
 * variant (`bare`), because the panel already draws that frame.
 */
withDefaults(
  defineProps<{
    /** The accessible name of the table. */
    accessibleTitle: string
    /** Whether the data is being loaded. */
    loading?: boolean
    /** The table is inside a container that already draws the frame. */
    bare?: boolean
  }>(),
  { loading: false, bare: false },
)
</script>

<template>
  <div
    class="overflow-x-auto"
    :class="bare ? '' : 'border border-border bg-surface'"
  >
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
