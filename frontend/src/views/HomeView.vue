<script setup lang="ts">
/**
 * Attention inbox (home) with the report template (ADR-90).
 *
 * It answers one question: what requires a decision now (section 11.1 of
 * `docs/FRONTEND-ARCHITECTURE.md`). Three blocks, in this order: the report
 * template, the attention list, and nothing else.
 *
 * The indicators are the generic report template: the default layout is the
 * four indicators of ADR-79 plus two generic groupings, and the user arranges
 * them in the studio. The attention list is never replaced: it is the inbox.
 *
 * The studio edits a **copy** of the layout. The canvas shows the value of the
 * copy while the user changes it, and nothing is stored until **Done**.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

import AnalyticsTemplate from '@/components/AnalyticsTemplate.vue'
import AttentionList from '@/components/AttentionList.vue'
import Button from '@/components/Button.vue'
import EmptyState from '@/components/EmptyState.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import Loading from '@/components/Loading.vue'
import MetricCard from '@/components/MetricCard.vue'
import Panel from '@/components/Panel.vue'
import ReportInspector from '@/components/ReportInspector.vue'
import ReportToolbar from '@/components/ReportToolbar.vue'
import type { WidgetResult } from '@/services/metrics'
import { getRiskSummary } from '@/services/risks'
import type { RiskSummary } from '@/services/risks'
import {
  MAX_WIDGETS,
  cloneWidget,
  emptyWidget,
  widgetKey,
  type ReportWidget,
} from '@/shared/metrics'
import { useMetricsWorkspaceStore } from '@/stores/metricsWorkspace'
import { usePermissionsStore } from '@/stores/permissions'

/** How long the studio waits before it asks for the value of the draft. */
const PREVIEW_DELAY = 300

const permissions = usePermissionsStore()
const workspace = useMetricsWorkspaceStore()
const summary = ref<RiskSummary | null>(null)
const loading = ref(true)
const error = ref('')

/** Whether the home is in studio mode. */
const editing = ref(false)
/** The layout being edited. It is a copy: the stored one changes only on save. */
const draft = ref<ReportWidget[]>([])
/** The previous drafts, so the user can undo. */
const history = ref<ReportWidget[][]>([])
/** The key of the widget the inspector shows. */
const selectedKey = ref<string | null>(null)
/**
 * Whether the inspector panel is open.
 *
 * The studio opens with the canvas alone: the panel takes a fixed column, so
 * opening it is a decision of the user, not the first thing they see. It opens
 * when they select a widget, and the toolbar opens and closes it.
 */
const inspectorOpen = ref(false)
/** The panel, to bring it into view when it opens out of sight. */
const inspectorRef = ref<{ $el: unknown } | null>(null)
let previewTimer: ReturnType<typeof setTimeout> | null = null

const canViewPortfolio = computed(() => permissions.has('documents.view'))

/**
 * Whether the home shows its default indicators.
 *
 * The template is an addition to the home, never a requirement: when it cannot
 * be loaded, the four indicators of ADR-79 are read from the summary, and the
 * attention list stays. The screen is never blank.
 */
const showDefaultIndicators = computed(() => workspace.failed)

/** The widgets the canvas draws: the draft in the studio, the stored ones otherwise. */
const canvasWidgets = computed<ReportWidget[]>(() =>
  editing.value ? draft.value : workspace.widgets,
)

/** Whether the draft differs from the stored layout. */
const dirty = computed(
  () => editing.value && JSON.stringify(draft.value) !== JSON.stringify(workspace.widgets),
)

const selectedWidget = computed<ReportWidget | null>(
  () => draft.value.find((widget) => widgetKey(widget) === selectedKey.value) ?? null,
)

const selectedResult = computed<WidgetResult | null>(
  () => workspace.results.find((result) => widgetKey(result.widget) === selectedKey.value) ?? null,
)

/** Whether the inspector is drawn: only in the studio, and only when it is open. */
const inspectorVisible = computed(() => editing.value && inspectorOpen.value)

async function loadSummary(): Promise<void> {
  if (!canViewPortfolio.value) {
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    summary.value = await getRiskSummary()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load the portfolio.'
  } finally {
    loading.value = false
  }
}

/** Ask for the value of the draft, once the user stops changing it. */
function schedulePreview(): void {
  if (previewTimer !== null) clearTimeout(previewTimer)
  previewTimer = setTimeout(() => {
    previewTimer = null
    void workspace.preview(draft.value)
  }, PREVIEW_DELAY)
}

/** Enter the studio with a copy of the stored layout. */
function startEditing(): void {
  draft.value = workspace.widgets.map(cloneWidget)
  history.value = []
  selectedKey.value = null
  inspectorOpen.value = false
  editing.value = true
  schedulePreview()
}

/** Leave the studio without storing anything. */
async function stopEditing(): Promise<void> {
  editing.value = false
  draft.value = []
  history.value = []
  selectedKey.value = null
  inspectorOpen.value = false
  await workspace.refresh()
}

/** Replace the draft, keeping the previous one so it can be undone. */
function applyDraft(next: ReportWidget[]): void {
  history.value.push(draft.value.map(cloneWidget))
  draft.value = next
  schedulePreview()
}

/** The inspector changed the selected widget. */
function onInspectorUpdate(next: ReportWidget): void {
  const index = draft.value.findIndex((widget) => widgetKey(widget) === selectedKey.value)
  if (index === -1) return
  const widgets = draft.value.map(cloneWidget)
  widgets[index] = next
  applyDraft(widgets)
  selectedKey.value = widgetKey(next)
}

/** The canvas changed the order, the size, or the widgets of the draft. */
function onCanvasUpdate(next: ReportWidget[]): void {
  applyDraft(next)
}

/** The user selects a widget: the inspector opens with it. */
function onCanvasSelect(key: string): void {
  selectedKey.value = key
  inspectorOpen.value = true
  // On a phone the panel is under the canvas, so it opens out of sight: it
  // scrolls into view. On a wide screen the panel is beside the canvas and
  // already visible, and `nearest` leaves the scroll alone.
  void nextTick(() => {
    const element = inspectorRef.value?.$el
    if (element instanceof HTMLElement && typeof element.scrollIntoView === 'function') {
      element.scrollIntoView({ block: 'nearest' })
    }
  })
}

/** The user closes the inspector panel. */
function closeInspector(): void {
  inspectorOpen.value = false
}

/** The toolbar opens or closes the inspector panel. */
function toggleInspector(): void {
  inspectorOpen.value = !inspectorOpen.value
}

/** Add a widget to the draft: a grouped chart, or a single number. */
function addWidget(kind: 'chart' | 'kpi'): void {
  if (draft.value.length >= MAX_WIDGETS) return
  const widget = emptyWidget()
  if (kind === 'chart') {
    widget.dimension = 'status'
    widget.visual.type = 'bar'
    widget.width = 2
    widget.height = 2
  } else {
    widget.visual.type = 'kpi'
    widget.width = 1
    widget.height = 1
  }
  applyDraft([...draft.value.map(cloneWidget), widget])
  selectedKey.value = widgetKey(widget)
}

/** The user chooses the palette of the whole report. */
function onTheme(palette: string): void {
  applyDraft(
    draft.value.map((widget) => {
      const next = cloneWidget(widget)
      next.visual.palette = palette
      return next
    }),
  )
}

/** Undo the last change of the draft. */
function undo(): void {
  const previous = history.value.pop()
  if (previous === undefined) return
  draft.value = previous
  selectedKey.value = null
  schedulePreview()
}

/** Restore the default design of the report, and keep editing it. */
async function restoreDesign(): Promise<void> {
  if (!(await workspace.reset())) return
  draft.value = workspace.widgets.map(cloneWidget)
  history.value = []
  selectedKey.value = null
}

/** Store the draft and leave the studio. */
async function saveDraft(): Promise<void> {
  if (draft.value.length === 0) return
  if (await workspace.save(draft.value)) {
    editing.value = false
    draft.value = []
    history.value = []
    selectedKey.value = null
    inspectorOpen.value = false
  }
}

/** Open or close the rows behind the number of a widget, of one of its groups. */
function onDrill(widget: ReportWidget, bucket: string): void {
  const group = bucket.trim() === '' ? null : bucket
  if (workspace.drilledKey === widgetKey(widget) && workspace.drilledBucket === group) {
    workspace.closeRows()
    return
  }
  void workspace.openRows(widget, bucket)
}

onBeforeUnmount(() => {
  if (previewTimer !== null) clearTimeout(previewTimer)
})

onMounted(async () => {
  await permissions.load()
  await loadSummary()
  if (canViewPortfolio.value) {
    await workspace.load()
  }
})
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-border pb-4">
      <h1 class="text-xl font-semibold text-text">
        Attention
      </h1>
      <p class="mt-1 text-sm text-text-3">
        What requires a decision now.
      </p>
    </header>

    <InlineNotice
      v-if="error"
      tone="error"
      :message="error"
    />
    <Button
      v-if="error"
      variant="secondary"
      @click="loadSummary"
    >
      Retry
    </Button>
    <Loading v-if="loading" />
    <template v-else-if="canViewPortfolio && summary">
      <section
        v-if="!showDefaultIndicators"
        class="space-y-3"
        aria-label="Indicators"
      >
        <div class="flex items-center justify-between gap-2">
          <h2 class="text-lg font-semibold text-text">
            Indicators
          </h2>
          <Button
            v-if="!editing"
            variant="secondary"
            @click="startEditing"
          >
            Customize
          </Button>
        </div>

        <InlineNotice
          v-if="workspace.error"
          tone="error"
          :message="workspace.error"
        />

        <ReportToolbar
          v-if="editing"
          :dirty="dirty"
          :saving="workspace.saving"
          :inspector-open="inspectorOpen"
          @add-chart="addWidget('chart')"
          @add-kpi="addWidget('kpi')"
          @theme="onTheme"
          @reset="restoreDesign"
          @undo="undo"
          @toggle-inspector="toggleInspector"
          @save="saveDraft"
          @cancel="stopEditing"
        />

        <!--
          Two columns on a wide screen: the canvas takes the rest of the width
          and the inspector a fixed one. Under the large breakpoint the
          inspector is a full-width panel under the canvas, so a phone never
          loses the width of its charts.
        -->
        <div
          :class="
            inspectorVisible
              ? 'grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px] lg:items-start'
              : 'block'
          "
        >
          <div class="min-w-0">
            <AnalyticsTemplate
              :widgets="canvasWidgets"
              :results="workspace.results"
              :selected-key="selectedKey"
              :editable="editing"
              :drilled-key="workspace.drilledKey"
              :drilled-bucket="workspace.drilledBucket"
              :rows="workspace.rows"
              :rows-loading="workspace.rowsLoading"
              :rows-truncated="workspace.rowsTruncated"
              @select="onCanvasSelect"
              @update:widgets="onCanvasUpdate"
              @drill="onDrill"
            />
          </div>
          <ReportInspector
            v-if="inspectorVisible"
            ref="inspectorRef"
            class="lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto"
            :widget="selectedWidget"
            :result="selectedResult"
            @update="onInspectorUpdate"
            @close="closeInspector"
          />
        </div>
      </section>

      <section
        v-else
        class="grid grid-cols-2 gap-3 xl:grid-cols-4"
        aria-label="Current status indicators"
      >
        <MetricCard
          label="Open vulnerabilities"
          :value="summary.open"
          description="Current status"
        />
        <MetricCard
          label="Overdue"
          :value="summary.overdue"
          description="Target date has passed"
        />
        <MetricCard
          label="Pending follow-ups"
          :value="summary.pending_follow_ups"
          description="No follow-up recorded this month"
        />
        <MetricCard
          label="Active acceptances"
          :value="summary.current_acceptances"
          description="Decision is still valid"
        />
      </section>

      <Panel title="Needs attention">
        <AttentionList :items="summary.requiring_attention" />
      </Panel>
    </template>
    <EmptyState
      v-else-if="!canViewPortfolio"
      title="Portfolio access is unavailable"
    />
    <EmptyState
      v-else
      title="No portfolio summary available"
    />
  </div>
</template>
