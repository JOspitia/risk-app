<script setup lang="ts">
withDefaults(
  defineProps<{
    header?: boolean
    alignment?: 'left' | 'right' | 'center'
  }>(),
  { header: false, alignment: 'left' },
)

const alignments = {
  left: 'text-left',
  right: 'text-right tabular-nums',
  center: 'text-center',
}
</script>

<template>
  <th
    v-if="header"
    scope="col"
    class="px-3 py-2 text-xs font-medium text-text-3"
    :class="alignments[alignment]"
  >
    <slot />
  </th>
  <td
    v-else
    class="px-3 py-3 text-sm text-text-2"
    :class="alignments[alignment]"
  >
    <slot />
  </td>
</template>
