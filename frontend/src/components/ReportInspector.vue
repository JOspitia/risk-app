<script setup lang="ts">
/**
 * The inspector of the report studio (S4, S12).
 *
 * The side panel that replaces the modal of stacked forms: the user selects a
 * widget on the canvas and edits it here, in three tabs.
 *
 * - **Visualizations**: one click changes the chart type of the widget.
 * - **Data**: the data wells — metric, group by, scope, period, target date,
 *   service, order, and the filters of the widget.
 * - **Format**: the accordions — title, background and opacity, border and
 *   corner radius, palette, and data labels.
 *
 * The panel **never mutates the widget it receives**: every change is a copy
 * emitted through `update`, so the studio decides what to store.
 *
 * The color rules are the ones the backend applies
 * (`backend/app/domain/services/report_rules.py`): a color the domain would
 * reject is never emitted, and the field says why.
 */
import { computed, ref, useId, watch } from 'vue'

import Button from '@/components/Button.vue'
import EmptyState from '@/components/EmptyState.vue'
import SelectField from '@/components/SelectField.vue'
import TextField from '@/components/TextField.vue'
import type { WidgetResult } from '@/services/metrics'
import {
  CHART_TYPES,
  CHART_TYPE_LABELS,
  DIMENSIONS,
  DIMENSION_LABELS,
  FILTER_FIELDS,
  FILTER_FIELD_LABELS,
  MAX_FILTER_VALUES,
  METRICS,
  PALETTES,
  PALETTE_LABELS,
  PERIODS,
  SCOPES,
  SCOPE_LABELS,
  SORTS,
  SORT_LABELS,
  cloneWidget,
  metricLabel,
  type ReportWidget,
} from '@/shared/metrics'

const props = defineProps<{
  /** The selected widget, or `null` when nothing is selected. */
  widget: ReportWidget | null
  /** The value the backend answered for the selected widget. */
  result: WidgetResult | null
}>()

const emit = defineEmits<{
  /** The widget with the change applied. */
  update: [ReportWidget]
  /** The user closes the panel. */
  close: []
}>()

const uid = useId()

/* ------------------------------------------------------------------ tabs */

const TABS = [
  { id: 'visualizations', label: 'Visualizations' },
  { id: 'data', label: 'Data' },
  { id: 'format', label: 'Format' },
] as const

type TabId = (typeof TABS)[number]['id']

/** The open tab. It stays open when the selection changes. */
const activeTab = ref<TabId>('visualizations')

const tabElements = ref<Record<string, HTMLButtonElement | null>>({})

function setTabElement(id: string, element: unknown): void {
  tabElements.value[id] = element instanceof HTMLButtonElement ? element : null
}

function tabId(id: TabId): string {
  return `${uid}-tab-${id}`
}

function panelId(id: TabId): string {
  return `${uid}-panel-${id}`
}

/** The keyboard behaviour of a tablist: arrows move, Home and End jump. */
function onTabKeydown(event: KeyboardEvent, index: number): void {
  const last = TABS.length - 1
  let next: number
  if (event.key === 'ArrowRight') next = index === last ? 0 : index + 1
  else if (event.key === 'ArrowLeft') next = index === 0 ? last : index - 1
  else if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = last
  else return

  event.preventDefault()
  const tab = TABS[next]
  if (tab === undefined) return
  activeTab.value = tab.id
  tabElements.value[tab.id]?.focus()
}

/* --------------------------------------------------------------- changes */

/** Emit a copy of the widget with one change applied. */
function patch(change: (draft: ReportWidget) => void): void {
  if (props.widget === null) return
  const draft = cloneWidget(props.widget)
  change(draft)
  emit('update', draft)
}

function setChartType(type: string): void {
  patch((draft) => {
    draft.visual.type = type
  })
}

function setMetric(value: string): void {
  patch((draft) => {
    draft.metric = value
  })
}

function setDimension(value: string): void {
  patch((draft) => {
    draft.dimension = value
  })
}

function setScope(value: string): void {
  patch((draft) => {
    draft.scope = value
  })
}

function setPeriod(value: string): void {
  patch((draft) => {
    draft.period_days = Number(value)
  })
}

function setThreshold(value: string): void {
  patch((draft) => {
    draft.threshold_days = Number(value)
  })
}

function setService(value: string): void {
  patch((draft) => {
    draft.service = value.trim() === '' ? null : value
  })
}

function setSort(value: string): void {
  patch((draft) => {
    draft.sort = value
  })
}

function setPalette(value: string): void {
  patch((draft) => {
    draft.visual.palette = value
  })
}

function setTitle(value: string): void {
  patch((draft) => {
    draft.visual.title = value.trim() === '' ? null : value
  })
}

function setShowTitle(value: boolean): void {
  patch((draft) => {
    draft.visual.show_title = value
  })
}

function setShowLabels(value: boolean): void {
  patch((draft) => {
    draft.visual.show_labels = value
  })
}

function toggleBorderSide(side: string, checked: boolean): void {
  patch((draft) => {
    const sides = BORDER_SIDES.filter((candidate) => {
      if (candidate === side) return checked
      return draft.visual.border_sides.includes(candidate)
    })
    draft.visual.border_sides = sides
  })
}

/* ---------------------------------------------------------------- colors */

const HEX_COLOR = /^#[0-9a-f]{3}(?:[0-9a-f]{3}(?:[0-9a-f]{2})?)?$/i
const RGB_COLOR = /^rgb\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*\)$/i
const RGBA_COLOR =
  /^rgba\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*\)$/i

const MAX_COLOR_CHANNEL = 255
const MAX_COLOR_ALPHA = 1

/** The color rule of the domain: a hexadecimal or RGB notation in range. */
function isValidColor(value: string): boolean {
  if (HEX_COLOR.test(value)) return true

  const rgb = RGB_COLOR.exec(value)
  if (rgb !== null) {
    return rgb.slice(1).every((channel) => Number(channel) <= MAX_COLOR_CHANNEL)
  }

  const rgba = RGBA_COLOR.exec(value)
  if (rgba === null) return false
  const channels = rgba.slice(1)
  const alpha = channels[3]
  if (alpha === undefined) return false
  return (
    channels.slice(0, 3).every((channel) => Number(channel) <= MAX_COLOR_CHANNEL) &&
    Number(alpha) <= MAX_COLOR_ALPHA
  )
}

const COLOR_ERROR = 'Enter a color in hexadecimal, for example #2a6fd4.'

type ColorField = 'title_color' | 'background' | 'border_color'

const COLOR_FIELDS: ColorField[] = ['title_color', 'background', 'border_color']

const colorDrafts = ref<Record<ColorField, string>>({
  title_color: '',
  background: '',
  border_color: '',
})

const colorErrors = ref<Record<ColorField, string | null>>({
  title_color: null,
  background: null,
  border_color: null,
})

function onColorInput(field: ColorField, value: string): void {
  colorDrafts.value[field] = value
  const color = value.trim()
  if (color === '') {
    colorErrors.value[field] = null
    patch((draft) => {
      draft.visual[field] = null
    })
    return
  }
  if (!isValidColor(color)) {
    colorErrors.value[field] = COLOR_ERROR
    return
  }
  colorErrors.value[field] = null
  patch((draft) => {
    draft.visual[field] = color
  })
}

/* ---------------------------------------------------------------- numbers */

type NumberField = 'opacity' | 'border_width' | 'border_radius'

const NUMBER_LIMITS: Record<NumberField, { min: number; max: number; name: string }> = {
  opacity: { min: 0, max: 100, name: 'The opacity' },
  border_width: { min: 0, max: 4, name: 'The border width' },
  border_radius: { min: 0, max: 2, name: 'The corner radius' },
}

const NUMBER_FIELDS: NumberField[] = ['opacity', 'border_width', 'border_radius']

const numberDrafts = ref<Record<NumberField, string>>({
  opacity: '',
  border_width: '',
  border_radius: '',
})

const numberErrors = ref<Record<NumberField, string | null>>({
  opacity: null,
  border_width: null,
  border_radius: null,
})

function onNumberInput(field: NumberField, value: string): void {
  numberDrafts.value[field] = value
  const limits = NUMBER_LIMITS[field]
  const text = value.trim()
  if (text === '') {
    numberErrors.value[field] = null
    patch((draft) => {
      draft.visual[field] = null
    })
    return
  }
  const parsed = Number(text)
  if (!Number.isInteger(parsed) || parsed < limits.min || parsed > limits.max) {
    numberErrors.value[field] = `${limits.name} must be between ${limits.min} and ${limits.max}.`
    return
  }
  numberErrors.value[field] = null
  patch((draft) => {
    draft.visual[field] = parsed
  })
}

/* ---------------------------------------------------------------- filters */

const BORDER_SIDES = ['top', 'right', 'bottom', 'left'] as const

const BORDER_SIDE_LABELS: Record<string, string> = {
  top: 'Top',
  right: 'Right',
  bottom: 'Bottom',
  left: 'Left',
}

/** The values the backend already answered in the buckets of this widget. */
const knownValues = computed<string[]>(() => {
  const buckets = props.result?.buckets ?? []
  const values: string[] = []
  for (const bucket of buckets) {
    const value = bucket.bucket.trim()
    if (value !== '' && !values.includes(value)) values.push(value)
  }
  return values
})

const filterDrafts = ref<Record<string, string>>({})
const knownDrafts = ref<Record<string, string>>({})
const filterErrors = ref<Record<string, string | null>>({})

function filterValues(field: string): string[] {
  return props.widget?.filters[field] ?? []
}

function knownOptions(field: string): { value: string; text: string }[] {
  const chosen = filterValues(field)
  return knownValues.value
    .filter((value) => !chosen.includes(value))
    .map((value) => ({ value, text: value }))
}

function addFilterValue(field: string, rawValue: string): void {
  const value = rawValue.trim()
  if (props.widget === null || value === '') return
  const current = filterValues(field)
  if (current.includes(value)) return
  if (current.length >= MAX_FILTER_VALUES) {
    filterErrors.value[field] = `A filter accepts at most ${MAX_FILTER_VALUES} values.`
    return
  }
  filterErrors.value[field] = null
  patch((draft) => {
    draft.filters = { ...draft.filters, [field]: [...current, value] }
  })
}

function removeFilterValue(field: string, value: string): void {
  filterErrors.value[field] = null
  patch((draft) => {
    const remaining = (draft.filters[field] ?? []).filter((candidate) => candidate !== value)
    const filters = { ...draft.filters }
    if (remaining.length === 0) delete filters[field]
    else filters[field] = remaining
    draft.filters = filters
  })
}

function onKnownValue(field: string, value: string): void {
  knownDrafts.value[field] = ''
  addFilterValue(field, value)
}

function onFreeValue(field: string): void {
  const value = filterDrafts.value[field] ?? ''
  addFilterValue(field, value)
  filterDrafts.value[field] = ''
}

/* ------------------------------------------------------------- accordions */

const SECTIONS = [
  { id: 'title', label: 'Title' },
  { id: 'background', label: 'Background and opacity' },
  { id: 'border', label: 'Border and corner radius' },
  { id: 'palette', label: 'Chart palette' },
  { id: 'labels', label: 'Data labels' },
] as const

type SectionId = (typeof SECTIONS)[number]['id']

const openSections = ref<Record<SectionId, boolean>>({
  title: true,
  background: false,
  border: false,
  palette: false,
  labels: false,
})

function toggleSection(id: SectionId): void {
  openSections.value[id] = !openSections.value[id]
}

function sectionButtonId(id: SectionId): string {
  return `${uid}-section-${id}`
}

function sectionPanelId(id: SectionId): string {
  return `${uid}-section-panel-${id}`
}

/* ------------------------------------------------------------- selection */

/** The drafts follow the selected widget: a new selection starts clean. */
watch(
  () => props.widget,
  (widget) => {
    for (const field of COLOR_FIELDS) {
      colorDrafts.value[field] = widget?.visual[field] ?? ''
      colorErrors.value[field] = null
    }
    for (const field of NUMBER_FIELDS) {
      const value = widget?.visual[field] ?? null
      numberDrafts.value[field] = value === null ? '' : String(value)
      numberErrors.value[field] = null
    }
    filterDrafts.value = {}
    knownDrafts.value = {}
    filterErrors.value = {}
  },
  { immediate: true },
)

/* ---------------------------------------------------------------- options */

const metricOptions = METRICS.map((metric) => ({ value: metric, text: metricLabel(metric) }))

const dimensionOptions = DIMENSIONS.map((dimension) => ({
  value: dimension,
  text: dimension === 'none' ? 'No grouping' : (DIMENSION_LABELS[dimension] ?? dimension),
}))

const scopeOptions = SCOPES.map((scope) => ({ value: scope, text: SCOPE_LABELS[scope] ?? scope }))

const periodOptions = PERIODS.map((period) => ({
  value: String(period),
  text: period === 0 ? 'All time' : `Last ${period} days`,
}))

const thresholdOptions = [
  { value: '0', text: 'Any target date' },
  { value: '7', text: 'Passed 7 days ago' },
  { value: '15', text: 'Passed 15 days ago' },
  { value: '30', text: 'Passed 30 days ago' },
]

const sortOptions = SORTS.map((sort) => ({ value: sort, text: SORT_LABELS[sort] ?? sort }))

const paletteOptions = PALETTES.map((palette) => ({
  value: palette,
  text: PALETTE_LABELS[palette] ?? palette,
}))

/** The icon of every chart type: monochrome, 20 px, 1.5 px stroke. */
const CHART_ICONS: Record<string, string[]> = {
  kpi: ['M4 5h16v14H4z', 'M8 10h8', 'M8 14h5'],
  bar: ['M4 20h16', 'M7 20V11', 'M12 20V5', 'M17 20v-6'],
  bar_horizontal: ['M4 7h11', 'M4 12h16', 'M4 17h7'],
  bar_stacked: ['M4 20h16', 'M7 20V9', 'M7 14h5', 'M12 20V5', 'M12 12h5', 'M17 20V9'],
  donut: ['M21 12a9 9 0 1 1-18 0a9 9 0 0 1 18 0', 'M15 12a3 3 0 1 1-6 0a3 3 0 0 1 6 0'],
  line: ['M4 20h16', 'M4 16l5-6 4 3 7-8'],
  area: ['M4 20h16', 'M4 16l5-6 4 3 7-8v11H4z'],
  heatmap: [
    'M4 4h5v5H4z',
    'M10 4h5v5h-5z',
    'M16 4h4v5h-4z',
    'M4 10h5v5H4z',
    'M10 10h5v5h-5z',
    'M16 10h4v5h-4z',
    'M4 16h5v4H4z',
    'M10 16h5v4h-5z',
    'M16 16h4v4h-4z',
  ],
  table: ['M4 5h16v14H4z', 'M4 10h16', 'M4 15h16', 'M10 5v14'],
}

const TAB_ICONS: Record<TabId, string[]> = {
  visualizations: ['M4 20h16', 'M7 20V11', 'M12 20V5', 'M17 20v-6'],
  data: ['M4 5h16v14H4z', 'M4 10h16', 'M10 5v14'],
  format: ['M4 8h16', 'M4 16h16', 'M9 5v6', 'M15 13v6'],
}
</script>

<template>
  <aside
    class="flex w-full flex-col border-t border-border bg-surface lg:w-[340px] lg:border-l lg:border-t-0"
    aria-label="Widget inspector"
  >
    <div class="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
      <h2 class="text-lg font-semibold text-text">
        Inspector
      </h2>
      <button
        type="button"
        class="inline-flex h-8 items-center gap-1 border border-control-border bg-surface-2 px-2 text-sm text-text hover:bg-surface-3"
        aria-label="Close the inspector"
        @click="emit('close')"
      >
        <svg
          class="h-4 w-4"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          aria-hidden="true"
        >
          <path d="M6 6l12 12" />
          <path d="M18 6L6 18" />
        </svg>
        Close
      </button>
    </div>

    <EmptyState
      v-if="props.widget === null"
      class="px-4"
      title="No widget selected"
      text="Select a widget on the canvas to change its chart type, its data, and its format."
    />

    <template v-else>
      <div
        class="flex border-b border-border"
        role="tablist"
        aria-label="Inspector sections"
      >
        <button
          v-for="(tab, index) in TABS"
          :id="tabId(tab.id)"
          :key="tab.id"
          :ref="(element) => setTabElement(tab.id, element)"
          type="button"
          role="tab"
          class="flex h-8 flex-1 items-center justify-center gap-1 border-b-2 px-2 text-sm font-medium"
          :class="
            activeTab === tab.id
              ? 'border-primary bg-primary-subtle text-text'
              : 'border-transparent text-text-3 hover:bg-surface-2'
          "
          :aria-selected="activeTab === tab.id ? 'true' : 'false'"
          :aria-controls="panelId(tab.id)"
          :tabindex="activeTab === tab.id ? 0 : -1"
          @click="activeTab = tab.id"
          @keydown="onTabKeydown($event, index)"
        >
          <svg
            class="h-4 w-4"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            aria-hidden="true"
          >
            <path
              v-for="line in TAB_ICONS[tab.id]"
              :key="line"
              :d="line"
            />
          </svg>
          {{ tab.label }}
        </button>
      </div>

      <!-- Visualizations: one click changes the chart type. -->
      <div
        v-if="activeTab === 'visualizations'"
        :id="panelId('visualizations')"
        role="tabpanel"
        :aria-labelledby="tabId('visualizations')"
        class="flex flex-col gap-3 p-4"
      >
        <p class="text-xs text-text-3">
          The chart type changes; the data configuration of the widget stays.
        </p>

        <div
          class="grid grid-cols-4 gap-2"
          role="group"
          aria-label="Chart type"
        >
          <button
            v-for="type in CHART_TYPES"
            :key="type"
            type="button"
            class="flex h-8 items-center justify-center border"
            :class="
              props.widget.visual.type === type
                ? 'border-primary bg-primary-subtle text-text'
                : 'border-control-border bg-surface-2 text-text-2 hover:bg-surface-3'
            "
            :aria-pressed="props.widget.visual.type === type ? 'true' : 'false'"
            :aria-label="CHART_TYPE_LABELS[type] ?? type"
            :title="CHART_TYPE_LABELS[type] ?? type"
            @click="setChartType(type)"
          >
            <svg
              class="h-4 w-4"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.5"
              aria-hidden="true"
            >
              <path
                v-for="line in CHART_ICONS[type] ?? []"
                :key="line"
                :d="line"
              />
            </svg>
          </button>
        </div>
      </div>

      <!-- Data: the wells of the widget. -->
      <div
        v-else-if="activeTab === 'data'"
        :id="panelId('data')"
        role="tabpanel"
        :aria-labelledby="tabId('data')"
        class="flex flex-col gap-4 p-4"
      >
        <SelectField
          label="Metric"
          :options="metricOptions"
          :model-value="props.widget.metric"
          @update:model-value="setMetric"
        />
        <SelectField
          label="Group by"
          :options="dimensionOptions"
          :model-value="props.widget.dimension"
          @update:model-value="setDimension"
        />
        <SelectField
          label="Scope"
          :options="scopeOptions"
          :model-value="props.widget.scope"
          @update:model-value="setScope"
        />
        <SelectField
          label="Period"
          :options="periodOptions"
          :model-value="String(props.widget.period_days)"
          @update:model-value="setPeriod"
        />
        <SelectField
          label="Target date"
          :options="thresholdOptions"
          :model-value="String(props.widget.threshold_days)"
          @update:model-value="setThreshold"
        />
        <TextField
          label="Service"
          :model-value="props.widget.service ?? ''"
          placeholder="All services"
          @update:model-value="setService"
        />
        <SelectField
          label="Order"
          :options="sortOptions"
          :model-value="props.widget.sort"
          @update:model-value="setSort"
        />

        <div class="flex flex-col gap-4 border-t border-border pt-4">
          <p class="text-sm font-semibold text-text-2">
            Filters
          </p>

          <div
            v-for="field in FILTER_FIELDS"
            :key="field"
            class="flex flex-col gap-2 border border-border p-3"
          >
            <p class="text-sm font-semibold text-text-2">
              {{ FILTER_FIELD_LABELS[field] ?? field }}
            </p>

            <ul
              v-if="filterValues(field).length > 0"
              class="flex flex-col gap-1"
            >
              <li
                v-for="value in filterValues(field)"
                :key="value"
                class="flex items-center justify-between gap-2 border border-border bg-surface-2 px-2 py-1 text-sm text-text-2"
              >
                <span class="min-w-0 break-words">{{ value }}</span>
                <button
                  type="button"
                  class="inline-flex h-8 items-center px-2 text-sm text-link hover:bg-surface-3"
                  :aria-label="`Remove ${value} from the ${FILTER_FIELD_LABELS[field] ?? field} filter`"
                  @click="removeFilterValue(field, value)"
                >
                  Remove
                </button>
              </li>
            </ul>
            <p
              v-else
              class="text-xs text-text-3"
            >
              No value: the widget counts every {{ FILTER_FIELD_LABELS[field] ?? field }}.
            </p>

            <SelectField
              label="Known values"
              :options="knownOptions(field)"
              placeholder="Add a value the widget already shows"
              :model-value="knownDrafts[field] ?? ''"
              :error="filterErrors[field] ?? null"
              @update:model-value="(value: string) => onKnownValue(field, value)"
            />

            <div class="flex items-end gap-2">
              <TextField
                class="min-w-0 flex-1"
                label="Other value"
                :model-value="filterDrafts[field] ?? ''"
                placeholder="Write a value"
                @update:model-value="(value: string) => (filterDrafts[field] = value)"
              />
              <Button
                variant="secondary"
                @click="onFreeValue(field)"
              >
                Add
              </Button>
            </div>
          </div>
        </div>
      </div>

      <!-- Format: the accordions of the style. -->
      <div
        v-else
        :id="panelId('format')"
        role="tabpanel"
        :aria-labelledby="tabId('format')"
        class="flex flex-col p-4"
      >
        <div
          v-for="section in SECTIONS"
          :key="section.id"
          class="border-b border-border"
        >
          <button
            :id="sectionButtonId(section.id)"
            type="button"
            class="flex h-8 w-full items-center justify-between gap-2 text-left text-sm font-semibold text-text-2"
            :aria-expanded="openSections[section.id] ? 'true' : 'false'"
            :aria-controls="sectionPanelId(section.id)"
            @click="toggleSection(section.id)"
          >
            {{ section.label }}
            <span
              class="text-text-3"
              aria-hidden="true"
            >{{ openSections[section.id] ? '−' : '+' }}</span>
          </button>

          <div
            v-show="openSections[section.id]"
            :id="sectionPanelId(section.id)"
            role="region"
            :aria-labelledby="sectionButtonId(section.id)"
            class="flex flex-col gap-3 pb-4"
          >
            <template v-if="section.id === 'title'">
              <TextField
                label="Title text"
                :model-value="props.widget.visual.title ?? ''"
                placeholder="The metric, when it is empty"
                @update:model-value="setTitle"
              />
              <label
                class="flex h-8 items-center gap-2 text-sm text-text-2"
                :for="`${uid}-show-title`"
              >
                <input
                  :id="`${uid}-show-title`"
                  type="checkbox"
                  class="h-4 w-4 accent-primary"
                  :checked="props.widget.visual.show_title"
                  @change="setShowTitle(($event.target as HTMLInputElement).checked)"
                >
                Show the title
              </label>
              <TextField
                label="Title color"
                :model-value="colorDrafts.title_color"
                :error="colorErrors.title_color"
                placeholder="#2a6fd4"
                help="A hexadecimal color. Leave it empty to use the color of the mode."
                @update:model-value="(value: string) => onColorInput('title_color', value)"
              />
            </template>

            <template v-else-if="section.id === 'background'">
              <TextField
                label="Background color"
                :model-value="colorDrafts.background"
                :error="colorErrors.background"
                placeholder="#15223a"
                help="A hexadecimal color. Leave it empty to use the surface of the mode."
                @update:model-value="(value: string) => onColorInput('background', value)"
              />
              <TextField
                label="Opacity"
                :model-value="numberDrafts.opacity"
                :error="numberErrors.opacity"
                placeholder="100"
                help="A percentage between 0 and 100."
                @update:model-value="(value: string) => onNumberInput('opacity', value)"
              />
            </template>

            <template v-else-if="section.id === 'border'">
              <TextField
                label="Border color"
                :model-value="colorDrafts.border_color"
                :error="colorErrors.border_color"
                placeholder="#26364f"
                help="A hexadecimal color. Leave it empty to use the border of the mode."
                @update:model-value="(value: string) => onColorInput('border_color', value)"
              />
              <TextField
                label="Border width"
                :model-value="numberDrafts.border_width"
                :error="numberErrors.border_width"
                placeholder="1"
                help="A number of pixels between 0 and 4."
                @update:model-value="(value: string) => onNumberInput('border_width', value)"
              />
              <TextField
                label="Corner radius"
                :model-value="numberDrafts.border_radius"
                :error="numberErrors.border_radius"
                placeholder="0"
                help="A number of pixels between 0 and 2."
                @update:model-value="(value: string) => onNumberInput('border_radius', value)"
              />
              <fieldset class="flex flex-col gap-1">
                <legend class="text-sm font-semibold text-text-2">
                  Visible sides
                </legend>
                <label
                  v-for="side in BORDER_SIDES"
                  :key="side"
                  class="flex h-8 items-center gap-2 text-sm text-text-2"
                  :for="`${uid}-side-${side}`"
                >
                  <input
                    :id="`${uid}-side-${side}`"
                    type="checkbox"
                    class="h-4 w-4 accent-primary"
                    :checked="props.widget.visual.border_sides.includes(side)"
                    @change="toggleBorderSide(side, ($event.target as HTMLInputElement).checked)"
                  >
                  {{ BORDER_SIDE_LABELS[side] ?? side }}
                </label>
              </fieldset>
            </template>

            <template v-else-if="section.id === 'palette'">
              <SelectField
                label="Palette"
                :options="paletteOptions"
                :model-value="props.widget.visual.palette"
                @update:model-value="setPalette"
              />
            </template>

            <template v-else>
              <label
                class="flex h-8 items-center gap-2 text-sm text-text-2"
                :for="`${uid}-show-labels`"
              >
                <input
                  :id="`${uid}-show-labels`"
                  type="checkbox"
                  class="h-4 w-4 accent-primary"
                  :checked="props.widget.visual.show_labels"
                  @change="setShowLabels(($event.target as HTMLInputElement).checked)"
                >
                Show the value of every group
              </label>
            </template>
          </div>
        </div>
      </div>
    </template>
  </aside>
</template>
