<script setup lang="ts">
/**
 * One widget of the metrics workspace (ADR-88).
 *
 * Two shapes, from the same component:
 *
 * - **A single number**, when the widget has no dimension: the total, like
 *   the indicators of the home (ADR-79).
 * - **A breakdown**, when the widget groups the findings: a bar and the count
 *   of every bucket. The count is always visible next to the bar: the bar is
 *   a visual aid, never the value itself (section 13 of
 *   `docs/FRONTEND-ARCHITECTURE.md`).
 */
import { computed } from 'vue'

import MetricCard from '@/components/MetricCard.vue'
import ProgressBar from '@/components/ProgressBar.vue'
import type { MetricResult } from '@/services/metrics'
import { widgetDescription, widgetLabel } from '@/shared/metrics'

const props = defineProps<{ result: MetricResult }>()

const grouped = computed(() => props.result.widget.dimension !== 'none')
const maximum = computed(() =>
  Math.max(...props.result.buckets.map((bucket) => bucket.count), 1),
)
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
    <ul class="mt-3 space-y-2">
      <li
        v-for="bucket in result.buckets"
        :key="bucket.bucket"
      >
        <div class="flex items-baseline justify-between gap-2">
          <span class="truncate text-xs text-text-2">
            {{ bucket.bucket }}
          </span>
          <span class="text-xs tabular-nums text-text">
            {{ bucket.count }}
          </span>
        </div>
        <ProgressBar
          class="mt-1"
          :percentage="(bucket.count / maximum) * 100"
          :label="`${bucket.bucket}: ${bucket.count}`"
        />
      </li>
    </ul>
    <p
      v-if="result.truncated"
      class="mt-2 text-xs text-text-3"
    >
      Only the first groups are shown.
    </p>
  </article>
</template>
