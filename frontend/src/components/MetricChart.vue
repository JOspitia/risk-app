<script setup lang="ts">
/**
 * The chart of a grouped metric (ADR-89).
 *
 * One horizontal bar per bucket, because the bucket names are long: a service
 * name, an owner, a version.
 *
 * The chart is a canvas, so every value is published twice: in the tooltip
 * for the pointer, and in a table that only a screen reader sees. The number
 * is never carried by the bar alone.
 *
 * It obeys the design system: **square corners**, **no animation** (a bar
 * that grows is decoration, not information), the palette of the current
 * mode, and a 1 px line for the grid.
 */
import { computed } from 'vue'
import { Bar } from 'vue-chartjs'
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  LinearScale,
  Tooltip,
  type TooltipItem,
} from 'chart.js'

import { useThemeStore } from '@/stores/theme'

ChartJS.register(BarElement, CategoryScale, LinearScale, Tooltip)

const props = defineProps<{
  /** The buckets of the metric, with their count. */
  buckets: { bucket: string; count: number }[]
  /** The name of the metric, for the screen readers. */
  label: string
}>()

const theme = useThemeStore()

/** A token of the palette of the current mode, with a fallback for the tests. */
function color(token: string, fallback: string): string {
  if (typeof document === 'undefined') return fallback
  const value = getComputedStyle(document.documentElement).getPropertyValue(token).trim()
  return value === '' ? fallback : value
}

/** The longest name the axis shows. The full name stays in the tooltip and in the table. */
const MAX_LABEL = 16

function shortLabel(name: string): string {
  return name.length > MAX_LABEL ? `${name.slice(0, MAX_LABEL - 1)}…` : name
}

const data = computed(() => {
  // The mode is read here so the chart is drawn again when it changes.
  void theme.isDark
  return {
    labels: props.buckets.map((bucket) => shortLabel(bucket.bucket)),
    datasets: [
      {
        data: props.buckets.map((bucket) => bucket.count),
        backgroundColor: color('--color-primary', '#2563eb'),
        borderRadius: 0,
        borderSkipped: false,
        barPercentage: 0.72,
        categoryPercentage: 0.82,
      },
    ],
  }
})

const options = computed(() => {
  void theme.isDark
  const line = color('--color-border', '#e2e8f0')
  return {
    indexAxis: 'y' as const,
    responsive: true,
    maintainAspectRatio: false,
    animation: false as const,
    plugins: {
      legend: { display: false },
      tooltip: {
        displayColors: false,
        callbacks: {
          title: (items: TooltipItem<'bar'>[]) => {
            const first = items[0]
            return first === undefined ? '' : (props.buckets[first.dataIndex]?.bucket ?? '')
          },
          label: (context: TooltipItem<'bar'>) => `${context.parsed.x}`,
        },
      },
    },
    scales: {
      x: {
        beginAtZero: true,
        grid: { color: line, drawTicks: false },
        border: { color: line },
        ticks: { color: color('--color-text-3', '#64748b'), precision: 0 },
      },
      y: {
        grid: { display: false },
        border: { color: line },
        afterFit: (scale: { width: number }) => {
          // The axis keeps a fixed width, so a long name does not eat the chart.
          scale.width = 96
        },
        ticks: {
          color: color('--color-text-2', '#334155'),
          autoSkip: false,
          font: { size: 10 },
          crossAlign: 'near' as const,
        },
      },
    },
  }
})

/** The height follows the number of bars, so no bar is thinner than a line. */
const height = computed(() => Math.max(96, props.buckets.length * 30))
</script>

<template>
  <figure class="mt-3">
    <div :style="{ height: `${height}px` }">
      <Bar
        :data="data"
        :options="options"
        role="img"
        :aria-label="label"
      />
    </div>
    <table class="sr-only">
      <caption>
        {{ label }}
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
            {{ bucket.bucket }}
          </th>
          <td>
            {{ bucket.count }}
          </td>
        </tr>
      </tbody>
    </table>
  </figure>
</template>
