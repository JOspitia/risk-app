import { defineStore } from 'pinia'
import { ref } from 'vue'

import {
  getDashboardLayout,
  queryMetrics,
  resetDashboardLayout,
  saveDashboardLayout,
} from '@/services/metrics'
import type { MetricResult, MetricWidget, MetricWidgetInput } from '@/services/metrics'

/**
 * The metrics workspace of the home (ADR-88).
 *
 * The store holds the layout of the user and the value of every widget. The
 * layout lives in the database, per user: it is not a preference of the
 * browser, so the workspace is the same on any device.
 *
 * The backend owns the meaning of every metric. This store asks, stores the
 * answer, and reports the error; it never computes a count.
 */
export const useMetricsWorkspaceStore = defineStore('metricsWorkspace', () => {
  /** The widgets of the layout, in the order the user arranged them. */
  const widgets = ref<MetricWidget[]>([])
  /** The value of every widget, in the same order. */
  const results = ref<MetricResult[]>([])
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
      const layout = await getDashboardLayout()
      if (layout !== null) {
        widgets.value = layout.widgets
        isDefault.value = layout.is_default
      }
      await refresh()
    } catch (failure) {
      failed.value = true
      error.value = message(failure, 'Could not load the metrics workspace.')
    } finally {
      loading.value = false
    }
  }

  /** Store the layout the user arranged and refresh its value. */
  async function save(next: MetricWidgetInput[]): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      const layout = await saveDashboardLayout(next)
      if (layout !== null) {
        widgets.value = layout.widgets
        isDefault.value = layout.is_default
      }
      await refresh()
      return true
    } catch (failure) {
      error.value = message(failure, 'Could not save the metrics workspace.')
      return false
    } finally {
      saving.value = false
    }
  }

  /** Restore the default layout of the home. */
  async function reset(): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      const layout = await resetDashboardLayout()
      if (layout !== null) {
        widgets.value = layout.widgets
        isDefault.value = layout.is_default
      }
      await refresh()
      return true
    } catch (failure) {
      error.value = message(failure, 'Could not restore the default workspace.')
      return false
    } finally {
      saving.value = false
    }
  }

  return {
    widgets,
    results,
    isDefault,
    loading,
    saving,
    failed,
    error,
    load,
    refresh,
    save,
    reset,
  }
})

/** The widget as the API expects it. */
function toInput(widget: MetricWidget): MetricWidgetInput {
  return {
    metric: widget.metric,
    dimension: widget.dimension,
    scope: widget.scope,
    period_days: widget.period_days,
    threshold_days: widget.threshold_days,
    service: widget.service,
  }
}
