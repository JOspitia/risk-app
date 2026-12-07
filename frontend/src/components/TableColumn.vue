<script setup lang="ts">
/**
 * Table column.
 *
 * The **one** cell of a table (section 10 of
 * `docs/FRONTEND-ARCHITECTURE.md`): the column header, the row header, the
 * grouped heading of a section of rows, and the data cell.
 *
 * A table in the document list and a table in the user panel are the same
 * component, not two similar ones (principle 4 of section 2). That is why
 * the cell is drawn here and not in the screens: the alignment, the label
 * style, and the borders are decided once.
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    /** The cell is the header of a column. */
    header?: boolean
    /**
     * The header carries its own content.
     *
     * A column label is drawn in the uppercase style of the table header; a
     * header with its own content (a role name, for example) is not.
     */
    plain?: boolean
    /** The scope of a header cell: a column or a row. */
    scope?: 'col' | 'row'
    /** The alignment of the content. */
    alignment?: 'left' | 'right' | 'center'
    /** The number of columns the cell spans. */
    colspan?: number | undefined
    /** The role of the cell in the row. */
    variant?: 'cell' | 'group' | 'section'
  }>(),
  {
    header: false,
    plain: false,
    scope: 'col',
    alignment: 'left',
    colspan: undefined,
    variant: 'cell',
  },
)

const alignments = {
  left: 'text-left',
  right: 'text-right tabular-nums',
  center: 'text-center',
}

const alignment = computed(() => alignments[props.alignment])
</script>

<template>
  <!-- The column header: the band of the table header. -->
  <th
    v-if="header"
    scope="col"
    :colspan="colspan"
    class="border-b border-border bg-surface-2 px-3 py-2 text-left"
    :class="alignment"
  >
    <span
      v-if="!plain"
      class="text-xs uppercase tracking-wide text-text-3"
    ><slot /></span>
    <slot v-else />
  </th>

  <!-- The row header: the first cell of a row, read as its label. -->
  <th
    v-else-if="scope === 'row'"
    scope="row"
    :colspan="colspan"
    class="border-b border-border px-3 py-3 text-left text-sm font-normal text-text-2"
  >
    <slot />
  </th>

  <!-- The heading of a group of rows. -->
  <th
    v-else-if="variant === 'group'"
    :colspan="colspan"
    class="border-b border-border bg-surface-2 px-3 py-2 text-left font-semibold text-text"
  >
    <slot />
  </th>

  <!-- The heading of a section inside a group of rows. -->
  <th
    v-else-if="variant === 'section'"
    :colspan="colspan"
    class="border-b border-border px-4 py-1.5 text-left font-medium text-text-2"
  >
    <slot />
  </th>

  <!-- The data cell. -->
  <td
    v-else
    :colspan="colspan"
    class="border-b border-border px-3 py-3 text-sm text-text-2"
    :class="alignment"
  >
    <slot />
  </td>
</template>
