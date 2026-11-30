<script setup lang="ts">
withDefaults(
  defineProps<{
    encabezado?: boolean
    alineacion?: 'izquierda' | 'derecha' | 'centro'
  }>(),
  { encabezado: false, alineacion: 'izquierda' },
)

const alineaciones = {
  izquierda: 'text-left',
  derecha: 'text-right tabular-nums',
  centro: 'text-center',
}
</script>

<template>
  <th
    v-if="encabezado"
    scope="col"
    class="px-3 py-2 text-xs font-medium text-texto-3"
    :class="alineaciones[alineacion]"
  >
    <slot />
  </th>
  <td
    v-else
    class="px-3 py-3 text-sm text-texto-2"
    :class="alineaciones[alineacion]"
  >
    <slot />
  </td>
</template>
