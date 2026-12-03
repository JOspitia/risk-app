<script setup lang="ts">
withDefaults(
  defineProps<{
    header?: boolean
    alignment?: 'izquierda' | 'derecha' | 'centro'
  }>(),
  { header: false, alignment: 'izquierda' },
)

const alineaciones = {
  izquierda: 'text-left',
  derecha: 'text-right tabular-nums',
  centro: 'text-center',
}
</script>

<template>
  <th
    v-if="header"
    scope="col"
    class="px-3 py-2 text-xs font-medium text-text-3"
    :class="alineaciones[alignment]"
  >
    <slot />
  </th>
  <td
    v-else
    class="px-3 py-3 text-sm text-text-2"
    :class="alineaciones[alignment]"
  >
    <slot />
  </td>
</template>
