<script setup lang="ts">
/**
 * One widget of the metrics workspace (ADR-88).
 *
 * Two shapes, from the same component:
 *
 * - **A single number**, when the widget has no grouping: the total, like
 *   the indicators of the home (ADR-79).
 * - **A breakdown**, when the widget groups the findings: the total and the
 *   chart of the groups (ADR-89). The chart carries the shape; the exact
 *   count of every group is in the tooltip and in the table that only a
 *   screen reader sees, so the number is never carried by the bar alone.
 */
import { computed } from 'vue'

import MetricCard from '@/components/MetricCard.vue'
import MetricChart from '@/components/MetricChart.vue'
import type { MetricResult } from '@/services/metrics'
import { widgetDescription, widgetLabel } from '@/shared/metrics'

const props = defineProps<{ result: MetricResult }>()

const grouped = computed(() => props.result.widget.dimension !== 'none')
const label = computed(() => widgetLabel(props.result.widget))
const description = computed(() => widgetDescription(props.result.widget))
</script>

<template>
  <MetricCard
    v-if="!grouped"
    :label="label"
    :value="result.total"
    :description="description"
  />
  <article
    v-else
    class="border border-border bg-surface p-4"
  >
    <p class="text-sm text-text-3">
      {{ label }}
    </p>
    <p class="mt-1 text-2xl font-semibold tabular-nums text-text">
      {{ result.total }}
    </p>
    <p class="mt-1 text-xs text-text-3">
      {{ description }}
    </p>
    <MetricChart
      :buckets="result.buckets"
      :label="label"
    />
    <p
      v-if="result.truncated"
      class="mt-2 text-xs text-text-3"
    >
      Only the first groups are shown.
    </p>
  </article>
</template>
