<script setup lang="ts">
/**
 * The catalog of chart types of the report template (ADR-90).
 *
 * One component draws the value of a widget with the type its visual asks for:
 * a number, a column, a horizontal bar, a stacked column, a donut, a line, an
 * area, a heatmap, or a summary table. The component decides nothing about the
 * data: it receives the groups with their counts and draws them.
 *
 * It obeys the design system (section 10.4 of `docs/FRONTEND-ARCHITECTURE.md`):
 * **square corners** on the marks unless the visual asks for at most 2 px,
 * **no animation** (a bar that grows is decoration, not information), the
 * palette of the current mode, and a 1 px line for the grid.
 *
 * **Every value is published as text.** The canvas is not read by a screen
 * reader, so each chart keeps a table that only a screen reader sees, and the
 * heatmap and the table publish their numbers on the screen. The number is
 * never carried by the mark alone.
 *
 * **Every action has a keyboard equivalent.** A click on a mark emits `drill`
 * with the name of its group; the same group is reachable with a button, so
 * the drill-down does not need a pointer.
 */
import { computed } from 'vue'
import { Bar, Doughnut, Line } from 'vue-chartjs'
import {
  ArcElement,
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
  type ActiveElement,
  type ChartData,
  type ChartEvent,
  type ChartOptions,
  type Plugin,
  type TooltipItem,
} from 'chart.js'

import { useThemeStore } from '@/stores/theme'
import { defaultVisual, type WidgetVisual } from '@/shared/metrics'
import {
  axisColors,
  chartColors,
  chartConfig,
  formatNumber,
  formatShare,
  markRadius,
  rampColor,
  rampInk,
  shortLabel,
  type ChartMode,
} from '@/shared/charts'

// Only what the catalog draws: a bar, a line, an area, a doughnut, and the
// scales, the legend, the tooltip and the filler they need.
ChartJS.register(
  BarElement,
  LineElement,
  PointElement,
  ArcElement,
  CategoryScale,
  LinearScale,
  Filler,
  Tooltip,
  Legend,
)

const props = defineProps<{
  /** The groups of the metric, with their count. */
  buckets: { bucket: string; count: number }[]
  /** The total of the metric. The sum of the groups when it is not given. */
  total?: number
  /** The visual of the widget: its type, its palette, and its overrides. */
  visual?: WidgetVisual
  /** The name of the metric, for the screen readers. */
  label?: string
}>()

const emit = defineEmits<{ drill: [label: string] }>()

const theme = useThemeStore()

/** The mode the chart is drawn in. Read here so it is drawn again when it changes. */
const mode = computed<ChartMode>(() => (theme.isDark ? 'dark' : 'light'))

/**
 * The visual a widget uses when it carries none: the horizontal bar the
 * grouped widget has always drawn.
 */
const FALLBACK_VISUAL: WidgetVisual = { ...defaultVisual(), type: 'bar_horizontal' }

const visual = computed<WidgetVisual>(() => props.visual ?? FALLBACK_VISUAL)
const config = computed(() => chartConfig(visual.value))
const ink = computed(() => axisColors(mode.value))

const total = computed(() =>
  props.total ?? props.buckets.reduce((sum, bucket) => sum + bucket.count, 0),
)
const maxCount = computed(() =>
  props.buckets.reduce((highest, bucket) => Math.max(highest, bucket.count), 0),
)
const caption = computed(() => props.label ?? 'Groups of the metric')
const names = computed(() => props.buckets.map((bucket) => bucket.bucket))
const labels = computed(() => props.buckets.map((bucket) => shortLabel(bucket.bucket)))
const colors = computed(() =>
  chartColors(visual.value.palette, mode.value, props.buckets.length),
)
const radius = computed(() => markRadius(visual.value))

/** The name of the group a mark belongs to, from its position in the chart. */
function nameAt(datasetIndex: number, index: number): string {
  const position = config.value.stacked ? datasetIndex : index
  return names.value[position] ?? ''
}

/** A click on a mark drills into its group. */
function onChartClick(_event: ChartEvent, elements: ActiveElement[]): void {
  const first = elements[0]
  if (first === undefined) return
  const name = nameAt(first.datasetIndex, first.index)
  if (name !== '') emit('drill', name)
}

/** The name of the group of a tooltip, in full. */
function tooltipTitle(items: TooltipItem<'bar' | 'line' | 'doughnut'>[]): string {
  const first = items[0]
  if (first === undefined) return ''
  return nameAt(first.datasetIndex, first.dataIndex)
}

/** The count of a tooltip, as text. */
function tooltipLabel(context: TooltipItem<'bar' | 'line' | 'doughnut'>): string {
  const value = context.parsed
  if (typeof value === 'number') return formatNumber(value)
  const raw = context.dataset.data[context.dataIndex]
  return formatNumber(typeof raw === 'number' ? raw : 0)
}

/**
 * The count drawn on every mark when the visual asks for data labels.
 *
 * It is a plugin of the chart instance, not a global one: it exists only while
 * the widget asks for the labels.
 */
function valueLabels<T extends 'bar' | 'line' | 'doughnut'>(color: string): Plugin<T> {
  return {
    id: 'value-labels',
    afterDatasetsDraw(chart) {
      const context = chart.ctx
      context.save()
      context.font = '600 10px sans-serif'
      context.fillStyle = color
      context.textAlign = 'center'
      context.textBaseline = 'middle'
      chart.data.datasets.forEach((dataset, datasetIndex) => {
        const meta = chart.getDatasetMeta(datasetIndex)
        meta.data.forEach((element, index) => {
          const raw = dataset.data[index]
          if (typeof raw !== 'number') return
          const position = element.tooltipPosition(true)
          if (position.x === null || position.y === null) return
          context.fillText(formatNumber(raw), position.x, position.y)
        })
      })
      context.restore()
    },
  }
}

const barData = computed<ChartData<'bar'>>(() => {
  if (config.value.stacked) {
    // One column, one segment per group: the stacked type answers "how is the
    // total made of its groups".
    return {
      labels: [''],
      datasets: props.buckets.map((bucket, index) => ({
        label: shortLabel(bucket.bucket),
        data: [bucket.count],
        backgroundColor: colors.value[index] ?? '',
        borderRadius: radius.value,
        borderSkipped: false,
        barPercentage: 0.72,
        categoryPercentage: 0.82,
      })),
    }
  }
  return {
    labels: labels.value,
    datasets: [
      {
        data: props.buckets.map((bucket) => bucket.count),
        backgroundColor: colors.value,
        borderRadius: radius.value,
        borderSkipped: false,
        barPercentage: 0.72,
        categoryPercentage: 0.82,
      },
    ],
  }
})

const barOptions = computed<ChartOptions<'bar'>>(() => {
  const line = ink.value.grid
  const stacked = config.value.stacked
  const horizontal = config.value.horizontal
  return {
    indexAxis: horizontal ? 'y' : 'x',
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    onClick: onChartClick,
    plugins: {
      legend: {
        display: stacked,
        labels: { color: ink.value.label, boxWidth: 10, font: { size: 10 } },
      },
      tooltip: {
        displayColors: false,
        callbacks: { title: tooltipTitle, label: tooltipLabel },
      },
    },
    scales: {
      x: {
        stacked,
        beginAtZero: true,
        grid: { color: line, drawTicks: false },
        border: { color: line },
        ticks: { color: ink.value.tick, precision: 0 },
      },
      y: {
        stacked,
        beginAtZero: true,
        grid: { display: !horizontal, color: line, drawTicks: false },
        border: { color: line },
        afterFit: (scale: { width: number }) => {
          // The axis of the names keeps a fixed width, so a long name does not
          // eat the chart.
          if (horizontal) scale.width = 96
        },
        ticks: {
          color: ink.value.label,
          autoSkip: false,
          font: { size: 10 },
          crossAlign: 'near',
        },
      },
    },
  }
})

/**
 * The surface under the line of an area: the subtle blue of the mode.
 *
 * It is a solid token of the ramp, never a translucent color: the design
 * system draws depth with 1 px lines, not with transparency.
 */
const areaFill = computed(() => rampColor(mode.value, 0))

const lineData = computed<ChartData<'line'>>(() => ({
  labels: labels.value,
  datasets: [
    {
      data: props.buckets.map((bucket) => bucket.count),
      borderColor: colors.value[0] ?? '',
      backgroundColor: config.value.fill ? areaFill.value : (colors.value[0] ?? ''),
      borderWidth: 2,
      pointRadius: 3,
      pointHoverRadius: 3,
      pointBackgroundColor: colors.value[0] ?? '',
      tension: 0,
      fill: config.value.fill,
    },
  ],
}))

const lineOptions = computed<ChartOptions<'line'>>(() => {
  const line = ink.value.grid
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    onClick: onChartClick,
    plugins: {
      legend: { display: false },
      tooltip: {
        displayColors: false,
        callbacks: { title: tooltipTitle, label: tooltipLabel },
      },
    },
    scales: {
      x: {
        grid: { color: line, drawTicks: false },
        border: { color: line },
        ticks: { color: ink.value.label, autoSkip: false, font: { size: 10 } },
      },
      y: {
        beginAtZero: true,
        grid: { color: line, drawTicks: false },
        border: { color: line },
        ticks: { color: ink.value.tick, precision: 0 },
      },
    },
  }
})

const donutData = computed<ChartData<'doughnut'>>(() => ({
  labels: labels.value,
  datasets: [
    {
      data: props.buckets.map((bucket) => bucket.count),
      backgroundColor: colors.value,
      borderColor: ink.value.surface,
      borderWidth: 1,
      borderRadius: radius.value,
    },
  ],
}))

const donutOptions = computed<ChartOptions<'doughnut'>>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  cutout: '60%',
  onClick: onChartClick,
  plugins: {
    legend: {
      position: 'right',
      labels: { color: ink.value.label, boxWidth: 10, font: { size: 10 } },
    },
    tooltip: {
      displayColors: false,
      callbacks: { title: tooltipTitle, label: tooltipLabel },
    },
  },
}))

const barPlugins = computed<Plugin<'bar'>[]>(() =>
  visual.value.show_labels ? [valueLabels<'bar'>(ink.value.label)] : [],
)
const linePlugins = computed<Plugin<'line'>[]>(() =>
  visual.value.show_labels ? [valueLabels<'line'>(ink.value.label)] : [],
)
const donutPlugins = computed<Plugin<'doughnut'>[]>(() =>
  visual.value.show_labels ? [valueLabels<'doughnut'>(ink.value.surface)] : [],
)

/**
 * The height follows the number of bars, so no bar is thinner than a line. An
 * area is drawn taller: it is the chart that takes the whole width of a board,
 * and a wide chart needs height to read as a profile.
 */
const height = computed(() => {
  if (config.value.horizontal) return Math.max(96, props.buckets.length * 30)
  return config.value.fill ? 300 : 220
})

/** The context of the number of a KPI: how many groups, and the largest one. */
const kpiContext = computed(() => {
  if (props.buckets.length === 0) return 'No groups to show'
  const groups = props.buckets.length === 1 ? '1 group' : `${props.buckets.length} groups`
  const largest = props.buckets.reduce((best, bucket) =>
    bucket.count > best.count ? bucket : best,
  )
  return `${groups} · Largest: ${largest.bucket} (${formatNumber(largest.count)})`
})

/** The color of a cell of the heatmap, from the palette of the widget. */
function cellColor(index: number): string {
  const bucket = props.buckets[index]
  if (bucket === undefined) return ''
  if (visual.value.palette === 'sequential') {
    return rampColor(mode.value, maxCount.value === 0 ? 0 : bucket.count / maxCount.value)
  }
  return colors.value[index] ?? ''
}

/** The text color that reads on a cell of the heatmap. */
function cellInk(index: number): string {
  const bucket = props.buckets[index]
  if (bucket === undefined) return ink.value.label
  if (visual.value.palette === 'sequential') {
    return rampInk(mode.value, maxCount.value === 0 ? 0 : bucket.count / maxCount.value)
  }
  // The action blue and the semantic colors carry white text (section 4.4).
  return '#ffffff'
}
</script>

<template>
  <figure class="mt-3">
    <!-- The number of a KPI, with the context that makes it readable. -->
    <div v-if="config.kind === 'kpi'">
      <p class="text-2xl font-semibold tabular-nums text-text">
        {{ formatNumber(total) }}
      </p>
      <p class="mt-1 text-xs text-text-3">
        {{ kpiContext }}
      </p>
    </div>

    <!-- The summary table: the groups, their counts, and their share. -->
    <table
      v-else-if="config.kind === 'table'"
      class="w-full border-collapse text-sm"
    >
      <caption class="sr-only">
        {{ caption }}
      </caption>
      <thead>
        <tr class="border-b border-border text-left text-xs text-text-3">
          <th scope="col" class="py-2 font-semibold">
            Group
          </th>
          <th scope="col" class="py-2 text-right font-semibold">
            Count
          </th>
          <th scope="col" class="py-2 text-right font-semibold">
            Share
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="bucket in buckets"
          :key="bucket.bucket"
          class="border-b border-border"
          @click="emit('drill', bucket.bucket)"
        >
          <th scope="row" class="py-2 text-left font-normal text-text-2">
            <button
              type="button"
              class="text-left underline-offset-2 hover:underline"
              @click.stop="emit('drill', bucket.bucket)"
            >
              {{ bucket.bucket }}
            </button>
          </th>
          <td class="py-2 text-right tabular-nums text-text-2">
            {{ formatNumber(bucket.count) }}
          </td>
          <td class="py-2 text-right tabular-nums text-text-3">
            {{ formatShare(bucket.count, total) }}
          </td>
        </tr>
      </tbody>
    </table>

    <!-- The heatmap: one cell per group, colored by its intensity. -->
    <div
      v-else-if="config.kind === 'heatmap'"
      class="grid grid-cols-2 gap-1 sm:grid-cols-3"
      role="group"
      :aria-label="caption"
    >
      <button
        v-for="(bucket, index) in buckets"
        :key="bucket.bucket"
        type="button"
        class="border border-border p-2 text-left text-xs"
        :style="{ backgroundColor: cellColor(index), color: cellInk(index) }"
        @click="emit('drill', bucket.bucket)"
      >
        <span class="block truncate">{{ shortLabel(bucket.bucket) }}</span>
        <span class="block tabular-nums">{{ formatNumber(bucket.count) }}</span>
      </button>
    </div>

    <!-- The charts of Chart.js, with the table that publishes every value. -->
    <template v-else>
      <div :style="{ height: `${height}px` }">
        <Bar
          v-if="config.type === 'bar'"
          :data="barData"
          :options="barOptions"
          :plugins="barPlugins"
          role="img"
          :aria-label="caption"
        />
        <Line
          v-else-if="config.type === 'line'"
          :data="lineData"
          :options="lineOptions"
          :plugins="linePlugins"
          role="img"
          :aria-label="caption"
        />
        <Doughnut
          v-else
          :data="donutData"
          :options="donutOptions"
          :plugins="donutPlugins"
          role="img"
          :aria-label="caption"
        />
      </div>
      <table class="sr-only">
        <caption>
          {{ caption }}
        </caption>
        <thead>
          <tr>
            <th scope="col">
              Group
            </th>
            <th scope="col">
              Count
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="bucket in buckets"
            :key="bucket.bucket"
          >
            <th scope="row">
              <button
                type="button"
                class="sr-only focus:not-sr-only"
                @click="emit('drill', bucket.bucket)"
              >
                {{ bucket.bucket }}
              </button>
            </th>
            <td>
              {{ formatNumber(bucket.count) }}
            </td>
          </tr>
        </tbody>
      </table>
    </template>
  </figure>
</template>
