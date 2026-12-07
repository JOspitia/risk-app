<script setup lang="ts">
/**
 * The metrics workspace of the home (ADR-88).
 *
 * It shows the widgets the user arranged, and the action that opens the
 * configuration. The default layout is the four indicators of ADR-79, and the
 * attention list stays below: the workspace replaces the indicator block, not
 * the inbox.
 */
import Button from '@/components/Button.vue'
import MetricWidget from '@/components/MetricWidget.vue'
import type { MetricResult } from '@/services/metrics'
import { widgetKey } from '@/shared/metrics'

defineProps<{
  /** The value of every widget, in the order of the layout. */
  results: MetricResult[]
  /** Whether the user may arrange the workspace. */
  configurable: boolean
}>()

const emit = defineEmits<{
  /** The user asks to arrange the workspace. */
  configure: []
}>()
</script>

<template>
  <section
    class="space-y-3"
    aria-label="Metrics workspace"
  >
    <div class="flex items-center justify-between gap-2">
      <h2 class="text-lg font-semibold text-text">
        Indicators
      </h2>
      <Button
        v-if="configurable"
        variant="secondary"
        @click="emit('configure')"
      >
        Customize
      </Button>
    </div>
    <div
      v-if="results.length > 0"
      class="grid grid-cols-2 gap-3 xl:grid-cols-4"
    >
      <MetricWidget
        v-for="result in results"
        :key="widgetKey(result.widget)"
        :result="result"
      />
    </div>
  </section>
</template>
