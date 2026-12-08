import { defineStore } from 'pinia'
import { ref } from 'vue'

import {
  getReportLayout,
  queryMetrics,
  queryWidgetRows,
  resetReportLayout,
  saveReportLayout,
} from '@/services/metrics'
import type { ReportWidgetInput, WidgetResult, WidgetRows } from '@/services/metrics'
import { widgetKey } from '@/shared/metrics'
import type { ReportWidget } from '@/shared/metrics'

/**
 * The report template of the home (ADR-90).
 *
 * The store holds the layout of the user, the value of every widget, and the
 * rows behind the number the user drilled into. The layout lives in the
 * database, per user: it is not a preference of the browser, so the report is
 * the same on any device.
 *
 * The backend owns the meaning of every metric and every visual. This store
 * asks, stores the answer, and reports the error; it never computes a count.
 */
export const useMetricsWorkspaceStore = defineStore('metricsWorkspace', () => {
  /** The widgets of the layout, in the order the user arranged them. */
  const widgets = ref<ReportWidget[]>([])
  /** The value of every widget, in the same order. */
  const results = ref<WidgetResult[]>([])
  /** Whether the layout is the default one. */
  const isDefault = ref(true)
  const loading = ref(false)
  const saving = ref(false)
  /**
   * Whether the workspace could not be loaded.
   *
   * The home then keeps its default indicators, so the screen is never blank
   * and the attention list is always there.
   */
  const failed = ref(false)
  /** Error message, displayed by the page. */
  const error = ref<string | null>(null)
  /** The widget whose rows are open, identified by its key. */
  const drilledKey = ref<string | null>(null)
  /** The group of that widget whose rows are open, when the user pressed one. */
  const drilledBucket = ref<string | null>(null)
  /** The rows behind the number of the widget the user drilled into. */
  const rows = ref<WidgetRows['rows']>([])
  /** Whether the rows are being loaded. */
  const rowsLoading = ref(false)
  /** Whether the rows were cut by the limit of the request. */
  const rowsTruncated = ref(false)

  function message(failure: unknown, fallback: string): string {
    return failure instanceof Error ? failure.message : fallback
  }

  /** Ask the backend for the value of the current layout. */
  async function refresh(): Promise<void> {
    if (widgets.value.length === 0) {
      results.value = []
      return
    }
    const answers = await queryMetrics(widgets.value.map(toInput))
    results.value = answers
  }

  /** Load the layout of the user and the value of its widgets. */
  async function load(): Promise<void> {
    loading.value = true
    error.value = null
    failed.value = false
    try {
      const layout = await getReportLayout()
      if (layout !== null) {
        widgets.value = layout.widgets as ReportWidget[]
        isDefault.value = layout.is_default
      }
      await refresh()
    } catch (failure) {
      failed.value = true
      error.value = message(failure, 'Could not load the report template.')
    } finally {
      loading.value = false
    }
  }

  /**
   * Ask the backend for the value of a drafted layout, without storing it.
   *
   * The studio edits a copy of the layout, and the canvas shows the value of
   * the copy while the user changes it: the preview is what makes the editing
   * live. Nothing is persisted until the user is done.
   */
  async function preview(next: ReportWidget[]): Promise<void> {
    if (next.length === 0) {
      results.value = []
      return
    }
    try {
      results.value = await queryMetrics(next.map(toInput))
    } catch (failure) {
      error.value = message(failure, 'Could not calculate the value of the widgets.')
    }
  }

  /** Store the layout the user arranged and refresh its value. */
  async function save(next: ReportWidget[]): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      const layout = await saveReportLayout(next.map(toInput))
      if (layout !== null) {
        widgets.value = layout.widgets as ReportWidget[]
        isDefault.value = layout.is_default
      }
      await refresh()
      return true
    } catch (failure) {
      error.value = message(failure, 'Could not save the report template.')
      return false
    } finally {
      saving.value = false
    }
  }

  /** Restore the default layout of the report. */
  async function reset(): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      const layout = await resetReportLayout()
      if (layout !== null) {
        widgets.value = layout.widgets as ReportWidget[]
        isDefault.value = layout.is_default
      }
      await refresh()
      return true
    } catch (failure) {
      error.value = message(failure, 'Could not restore the default report template.')
      return false
    } finally {
      saving.value = false
    }
  }

  /**
   * Open the rows behind the number of a widget, of one of its groups.
   *
   * The drill-down is conservative: it opens the rows of the widget the user
   * clicked, and only the rows of the group they pressed, never a filter for
   * the whole report. A widget that groups nothing opens every row it counts.
   */
  async function openRows(widget: ReportWidget, bucket = ''): Promise<void> {
    const group = bucket.trim() === '' ? null : bucket
    drilledKey.value = widgetKey(widget)
    drilledBucket.value = group
    rowsLoading.value = true
    rows.value = []
    rowsTruncated.value = false
    try {
      const answer = await queryWidgetRows(toInput(widget), 50, group)
      rows.value = answer.rows
      rowsTruncated.value = answer.truncated
    } catch (failure) {
      error.value = message(failure, 'Could not load the data behind the number.')
      rows.value = []
    } finally {
      rowsLoading.value = false
    }
  }

  /** Close the rows behind a number. */
  function closeRows(): void {
    drilledKey.value = null
    drilledBucket.value = null
    rows.value = []
    rowsTruncated.value = false
  }

  return {
    widgets,
    results,
    isDefault,
    loading,
    saving,
    failed,
    error,
    drilledKey,
    drilledBucket,
    rows,
    rowsLoading,
    rowsTruncated,
    load,
    refresh,
    preview,
    save,
    reset,
    openRows,
    closeRows,
  }
})

/** The widget as the API expects it. */
function toInput(widget: ReportWidget): ReportWidgetInput {
  return {
    metric: widget.metric,
    dimension: widget.dimension,
    scope: widget.scope,
    period_days: widget.period_days,
    threshold_days: widget.threshold_days,
    service: widget.service,
    visual: {
      type: widget.visual.type,
      palette: widget.visual.palette,
      title: widget.visual.title,
      show_title: widget.visual.show_title,
      background: widget.visual.background,
      opacity: widget.visual.opacity,
      border_color: widget.visual.border_color,
      border_width: widget.visual.border_width,
      border_sides: [...widget.visual.border_sides],
      border_radius: widget.visual.border_radius,
      title_color: widget.visual.title_color,
      show_labels: widget.visual.show_labels,
    },
    filters: Object.fromEntries(
      Object.entries(widget.filters).map(([field, values]) => [field, [...values]]),
    ),
    sort: widget.sort,
    width: widget.width,
    height: widget.height,
  }
}
