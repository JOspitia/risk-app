<script setup lang="ts">
/**
 * The configuration of the metrics workspace (ADR-88).
 *
 * The user chooses the metric, the way the findings are grouped, the scope,
 * the period and the threshold of every widget, and the order of the widgets.
 *
 * The dialog never counts anything: it edits the layout, and the home asks
 * the backend for the value of every widget.
 */
import { computed, ref, watch } from 'vue'

import Button from '@/components/Button.vue'
import Dialog from '@/components/Dialog.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import SelectField from '@/components/SelectField.vue'
import TextField from '@/components/TextField.vue'
import type { MetricWidget, MetricWidgetInput } from '@/services/metrics'
import {
  DIMENSION_LABELS,
  DIMENSIONS,
  MAX_WIDGETS,
  METRICS,
  PERIODS,
  SCOPE_LABELS,
  SCOPES,
  emptyWidget,
  metricLabel,
} from '@/shared/metrics'

const props = withDefaults(
  defineProps<{
    /** Whether the dialog is open. */
    open: boolean
    /** The layout of the user, as the home holds it. */
    widgets: MetricWidget[]
    /** Whether the layout is being saved. */
    saving?: boolean
    /** Error message of the last save. */
    error?: string | null
  }>(),
  {
    saving: false,
    error: null,
  },
)

const emit = defineEmits<{
  /** The user closes the dialog without saving. */
  close: []
  /** The user asks to store the drafted layout. */
  save: [MetricWidgetInput[]]
  /** The user asks to restore the default layout. */
  reset: []
}>()

/** The layout being edited. It is a copy: the stored one changes only on save. */
const draft = ref<MetricWidget[]>([])

watch(
  () => props.open,
  (open) => {
    if (open) {
      draft.value = props.widgets.map((widget) => ({ ...widget }))
    }
  },
  { immediate: true },
)

const metricOptions = computed(() =>
  METRICS.map((metric) => ({ value: metric, text: metricLabel(metric) })),
)
const dimensionOptions = computed(() =>
  DIMENSIONS.map((dimension) => ({
    value: dimension,
    text: dimension === 'none' ? 'No grouping' : DIMENSION_LABELS[dimension] ?? dimension,
  })),
)
const scopeOptions = computed(() =>
  SCOPES.map((scope) => ({ value: scope, text: SCOPE_LABELS[scope] ?? scope })),
)
const periodOptions = computed(() =>
  PERIODS.map((period) => ({
    value: String(period),
    text: period === 0 ? 'All time' : `Last ${period} days`,
  })),
)
const thresholdOptions = [
  { value: '0', text: 'Any target date' },
  { value: '7', text: 'Passed 7 days ago' },
  { value: '15', text: 'Passed 15 days ago' },
  { value: '30', text: 'Passed 30 days ago' },
]

const canAdd = computed(() => draft.value.length < MAX_WIDGETS)

function addWidget(): void {
  if (!canAdd.value) return
  draft.value.push(emptyWidget())
}

function removeWidget(index: number): void {
  draft.value.splice(index, 1)
}

function moveWidget(index: number, offset: number): void {
  const target = index + offset
  if (target < 0 || target >= draft.value.length) return
  const widgets = draft.value
  const current = widgets[index]
  const moved = widgets[target]
  if (current === undefined || moved === undefined) return
  widgets[index] = moved
  widgets[target] = current
}

function updateNumber(
  index: number,
  field: 'period_days' | 'threshold_days',
  value: string,
): void {
  const widget = draft.value[index]
  if (widget === undefined) return
  widget[field] = Number(value)
}

function updateService(index: number, value: string): void {
  const widget = draft.value[index]
  if (widget === undefined) return
  widget.service = value === '' ? null : value
}

function save(): void {
  if (draft.value.length === 0) return
  emit(
    'save',
    draft.value.map((widget) => ({
      metric: widget.metric,
      dimension: widget.dimension,
      scope: widget.scope,
      period_days: widget.period_days,
      threshold_days: widget.threshold_days,
      service: widget.service,
    })),
  )
}
</script>

<template>
  <Dialog
    :open="open"
    title="Customize indicators"
    width="wide"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <InlineNotice
        v-if="error"
        tone="error"
        :message="error"
      />

      <p class="text-sm text-text-3">
        Every widget counts the findings of your organization, of your
        responsibility, or of one service. The indicators of the home are the
        default layout.
      </p>

      <ol class="space-y-3">
        <li
          v-for="(widget, index) in draft"
          :key="index"
          class="border border-border bg-surface p-3"
        >
          <div class="flex items-center justify-between gap-2">
            <p class="text-sm font-semibold text-text">
              Widget {{ index + 1 }}
            </p>
            <div class="flex items-center gap-2">
              <Button
                variant="ghost"
                :disabled="index === 0"
                @click="moveWidget(index, -1)"
              >
                Move up
              </Button>
              <Button
                variant="ghost"
                :disabled="index === draft.length - 1"
                @click="moveWidget(index, 1)"
              >
                Move down
              </Button>
              <Button
                variant="ghost"
                :disabled="draft.length === 1"
                @click="removeWidget(index)"
              >
                Remove
              </Button>
            </div>
          </div>

          <div class="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
            <SelectField
              label="Metric"
              :options="metricOptions"
              :model-value="widget.metric"
              @update:model-value="(value: string) => (widget.metric = value)"
            />
            <SelectField
              label="Group by"
              :options="dimensionOptions"
              :model-value="widget.dimension"
              @update:model-value="(value: string) => (widget.dimension = value)"
            />
            <SelectField
              label="Scope"
              :options="scopeOptions"
              :model-value="widget.scope"
              @update:model-value="(value: string) => (widget.scope = value)"
            />
            <SelectField
              label="Period"
              :options="periodOptions"
              :model-value="String(widget.period_days)"
              @update:model-value="(value: string) => updateNumber(index, 'period_days', value)"
            />
            <SelectField
              label="Target date"
              :options="thresholdOptions"
              :model-value="String(widget.threshold_days)"
              @update:model-value="(value: string) => updateNumber(index, 'threshold_days', value)"
            />
            <TextField
              label="Service (optional)"
              :model-value="widget.service ?? ''"
              placeholder="All services"
              @update:model-value="(value: string) => updateService(index, value)"
            />
          </div>
        </li>
      </ol>

      <Button
        variant="secondary"
        :disabled="!canAdd"
        @click="addWidget"
      >
        Add widget
      </Button>

      <div class="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
        <Button
          variant="ghost"
          :disabled="saving"
          @click="emit('reset')"
        >
          Restore the default
        </Button>
        <div class="flex items-center gap-2">
          <Button
            variant="secondary"
            :disabled="saving"
            @click="emit('close')"
          >
            Cancel
          </Button>
          <Button
            variant="primary"
            :disabled="saving || draft.length === 0"
            @click="save"
          >
            Save
          </Button>
        </div>
      </div>
    </div>
  </Dialog>
</template>
