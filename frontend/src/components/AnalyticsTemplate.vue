<script setup lang="ts">
/**
 * The generic canvas of a report (ADR-90).
 *
 * The component receives the widget configuration and the values by props. It
 * draws the grid, the studio controls, and the rows opened by a drill-down;
 * it never computes a count and knows nothing about the data source.
 *
 * Every widget and every empty cell of the studio is placed on an explicit
 * row and column of the **same** grid, so the guide of the studio can never be
 * taller than the canvas: nothing is positioned over the block that follows it.
 * The number of columns follows the viewport (four, two, or one), and a widget
 * that does not fit in the columns of a phone takes the whole row.
 */
import { computed, ref, type CSSProperties } from 'vue'

import MetricWidget from '@/components/MetricWidget.vue'
import ReportDataTable from '@/components/ReportDataTable.vue'
import type { WidgetResult, WidgetRow } from '@/services/metrics'
import { useCanvasColumns } from '@/shared/grid'
import { MAX_WIDGETS, cloneWidget, widgetKey, type ReportWidget } from '@/shared/metrics'

type MenuAction =
  | 'open'
  | 'close'
  | 'move-up'
  | 'move-down'
  | 'duplicate'
  | 'delete'

/** One widget, on the row and the column where the grid places it. */
type Placed = {
  index: number
  widget: ReportWidget
  row: number
  column: number
  width: number
  height: number
}

/** One empty cell of the studio: where a widget could still be dropped. */
type GuideCell = { row: number; column: number }

const props = defineProps<{
  /** The widget configuration, in the order of the canvas. */
  widgets: ReportWidget[]
  /** The value the API answered for the widgets. */
  results: WidgetResult[]
  /** The key of the selected widget, when the studio has one. */
  selectedKey: string | null
  /** Whether the canvas is in studio mode. */
  editable: boolean
  /** The key of the widget whose rows are open. */
  drilledKey: string | null
  /** The group of the drilled widget whose rows are open, when it has one. */
  drilledBucket: string | null
  /** The rows behind the drilled number. */
  rows: WidgetRow[]
  /** Whether the rows are being loaded. */
  rowsLoading: boolean
  /** Whether the API cut the rows. */
  rowsTruncated: boolean
}>()

const emit = defineEmits<{
  /** The user selects a widget in the studio. */
  select: [key: string]
  /** The studio changed the order, the size, or the widgets of the canvas. */
  'update:widgets': [widgets: ReportWidget[]]
  /** The user opens the rows behind the number of one widget, of one group. */
  drill: [widget: ReportWidget, bucket: string]
}>()

const draggedIndex = ref<number | null>(null)

/** The columns the viewport offers: four, two, or one. */
const columns = useCanvasColumns()

const gridStyle = computed<CSSProperties>(() => ({
  gridTemplateColumns: `repeat(${columns.value}, minmax(0, 1fr))`,
  gridAutoRows: 'minmax(160px, auto)',
}))

/**
 * Where every widget lands, and which cells stay empty.
 *
 * The walk is the one a grid does: a widget starts on the first free block of
 * its size, from the place of the previous one onwards, so the order of the
 * canvas never changes. A widget wider than the columns of the viewport takes
 * the whole row instead of overflowing it, and two widgets never share a cell.
 */
const layout = computed(() => {
  const placed: Placed[] = []
  const occupied = new Set<string>()
  let row = 0
  let column = 0
  let rows = 1

  function fits(fromRow: number, fromColumn: number, width: number, height: number): boolean {
    for (let taken = fromRow; taken < fromRow + height; taken += 1) {
      for (let cell = fromColumn; cell < fromColumn + width; cell += 1) {
        if (occupied.has(`${taken}:${cell}`)) return false
      }
    }
    return true
  }

  props.widgets.forEach((widget, index) => {
    const width = Math.min(columns.value, Math.max(1, widget.width))
    const height = Math.max(1, widget.height)
    if (column + width > columns.value) {
      row += 1
      column = 0
    }
    while (!fits(row, column, width, height)) {
      column += 1
      if (column + width > columns.value) {
        row += 1
        column = 0
      }
    }
    placed.push({ index, widget, row, column, width, height })
    for (let taken = row; taken < row + height; taken += 1) {
      for (let cell = column; cell < column + width; cell += 1) {
        occupied.add(`${taken}:${cell}`)
      }
    }
    rows = Math.max(rows, row + height)
    column += width
  })

  return { placed, occupied, rows }
})

/** The cells of the studio no widget covers. */
const guideCells = computed<GuideCell[]>(() => {
  const cells: GuideCell[] = []
  for (let row = 0; row < layout.value.rows; row += 1) {
    for (let column = 0; column < columns.value; column += 1) {
      if (!layout.value.occupied.has(`${row}:${column}`)) cells.push({ row, column })
    }
  }
  return cells
})

function placedStyle(item: Placed): CSSProperties {
  return {
    gridColumn: `${item.column + 1} / span ${item.width}`,
    gridRow: `${item.row + 1} / span ${item.height}`,
  }
}

function guideStyle(cell: GuideCell): CSSProperties {
  return {
    gridColumn: `${cell.column + 1} / span 1`,
    gridRow: `${cell.row + 1} / span 1`,
  }
}

/** A generic name for the regions of the canvas; the widget owns its title. */
function regionLabel(widget: ReportWidget, index: number): string {
  const title = widget.visual.title?.trim()
  return title === undefined || title === '' ? `Widget ${index + 1}` : title
}

const selectedLabel = computed(() => {
  if (props.selectedKey === null) return ''
  const index = props.widgets.findIndex((widget) => widgetKey(widget) === props.selectedKey)
  const widget = props.widgets[index]
  return widget === undefined ? '' : `${regionLabel(widget, index)} selected.`
})

const drilledTitle = computed(() => {
  if (props.drilledKey === null) return ''
  const index = props.widgets.findIndex((widget) => widgetKey(widget) === props.drilledKey)
  const widget = props.widgets[index]
  if (widget === undefined) return ''
  const title = regionLabel(widget, index)
  const bucket = props.drilledBucket?.trim() ?? ''
  return bucket === '' ? title : `${title} · ${bucket}`
})

function resultFor(widget: ReportWidget): WidgetResult | null {
  const key = widgetKey(widget)
  return props.results.find((result) => widgetKey(result.widget) === key) ?? null
}

function copyWidgets(): ReportWidget[] {
  return props.widgets.map(cloneWidget)
}

function moveWidget(index: number, offset: number): void {
  const target = index + offset
  if (target < 0 || target >= props.widgets.length) return
  const widgets = copyWidgets()
  const current = widgets[index]
  const moved = widgets[target]
  if (current === undefined || moved === undefined) return
  widgets[index] = moved
  widgets[target] = current
  emit('update:widgets', widgets)
}

function duplicateWidget(index: number): void {
  const widget = props.widgets[index]
  if (widget === undefined || props.widgets.length >= MAX_WIDGETS) return
  const widgets = copyWidgets()
  widgets.splice(index + 1, 0, cloneWidget(widget))
  emit('update:widgets', widgets)
}

function deleteWidget(index: number): void {
  if (props.widgets[index] === undefined) return
  const widgets = copyWidgets()
  widgets.splice(index, 1)
  emit('update:widgets', widgets)
}

function resizeWidget(index: number, size: { width: number; height: number }): void {
  const widget = props.widgets[index]
  if (widget === undefined) return
  const widgets = copyWidgets()
  const resized = widgets[index]
  if (resized === undefined) return
  resized.width = size.width
  resized.height = size.height
  emit('update:widgets', widgets)
}

function onMenu(index: number, action: MenuAction): void {
  if (action === 'move-up') moveWidget(index, -1)
  else if (action === 'move-down') moveWidget(index, 1)
  else if (action === 'duplicate') duplicateWidget(index)
  else if (action === 'delete') deleteWidget(index)
}

function onDragStart(event: DragEvent, index: number): void {
  if (!props.editable) return
  draggedIndex.value = index
  event.dataTransfer?.setData('text/plain', String(index))
  if (event.dataTransfer !== null && event.dataTransfer !== undefined) {
    event.dataTransfer.effectAllowed = 'move'
  }
  const widget = props.widgets[index]
  if (widget !== undefined) emit('select', widgetKey(widget))
}

function onDrop(index: number): void {
  const source = draggedIndex.value
  draggedIndex.value = null
  if (!props.editable || source === null || source === index) return
  const widgets = copyWidgets()
  const moved = widgets.splice(source, 1)[0]
  if (moved === undefined) return
  widgets.splice(index, 0, moved)
  emit('update:widgets', widgets)
}

function onDragEnd(): void {
  draggedIndex.value = null
}
</script>

<template>
  <section aria-label="Report template">
    <div
      class="grid gap-4"
      :style="gridStyle"
      role="region"
      aria-label="Report canvas"
    >
      <div
        v-if="editable"
        data-studio-grid
        class="pointer-events-none contents"
        aria-hidden="true"
      >
        <div
          v-for="cell in guideCells"
          :key="`${cell.row}-${cell.column}`"
          class="border border-dashed border-border"
          :style="guideStyle(cell)"
        />
      </div>

      <div
        v-for="item in layout.placed"
        :key="`${widgetKey(item.widget)}-${item.index}`"
        :data-widget-index="item.index"
        :data-grid-width="item.width"
        :data-grid-height="item.height"
        :data-grid-column="item.column"
        :data-grid-row="item.row"
        :data-drilled="drilledKey !== null && widgetKey(item.widget) === drilledKey"
        class="min-w-0"
        :class="draggedIndex === item.index ? 'opacity-60' : ''"
        :style="placedStyle(item)"
        :draggable="editable"
        @dragstart="onDragStart($event, item.index)"
        @dragover.prevent
        @drop.prevent="onDrop(item.index)"
        @dragend="onDragEnd"
      >
        <MetricWidget
          :widget="item.widget"
          :result="resultFor(item.widget)"
          :selected="selectedKey === widgetKey(item.widget)"
          :editable="editable"
          @select="emit('select', widgetKey(item.widget))"
          @menu="onMenu(item.index, $event)"
          @resize="resizeWidget(item.index, $event)"
          @drill="emit('drill', item.widget, $event)"
        >
          <!-- Inside the card, so the row grows with it: a line below the card
               overflows the cell and the card of the next row covers it. -->
          <p
            v-if="drilledKey !== null && widgetKey(item.widget) === drilledKey"
            class="mt-2 text-xs text-primary-text"
          >
            Underlying data open
            <template v-if="drilledBucket !== null && drilledBucket.trim() !== ''">
              · {{ drilledBucket }}
            </template>
          </p>
        </MetricWidget>
      </div>
    </div>

    <p
      class="sr-only"
      role="status"
      aria-live="polite"
    >
      {{ selectedLabel }}
    </p>

    <div
      v-if="drilledKey !== null && drilledTitle !== ''"
      class="mt-6"
    >
      <ReportDataTable
        :rows="rows"
        :loading="rowsLoading"
        :truncated="rowsTruncated"
        :title="drilledTitle"
      />
    </div>
  </section>
</template>
