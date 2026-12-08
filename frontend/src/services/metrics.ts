import { apiClient, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'
import type { ReportWidget } from '@/shared/metrics'

export type { ReportWidget }

export type WidgetVisual = components['schemas']['WidgetVisualResource']
export type WidgetResult = components['schemas']['WidgetResultResource']
export type ReportLayout = components['schemas']['ReportLayoutResource']
export type ReportWidgetInput = components['schemas']['ReportWidgetRequest']
export type WidgetRows = components['schemas']['WidgetRowsResource']
export type WidgetRow = components['schemas']['WidgetRowResource']

/** Ask the backend for the value of every widget of the report. */
export async function queryMetrics(widgets: ReportWidgetInput[]): Promise<WidgetResult[]> {
  const result = await apiClient.POST('/api/v1/dashboard/metrics', {
    body: { widgets },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data?.widgets ?? []
}

/**
 * Ask the backend for the rows behind the number of a widget.
 *
 * `bucket` is the group of the chart the user pressed; without it the answer
 * is every row the widget counts.
 */
export async function queryWidgetRows(
  widget: ReportWidgetInput,
  limit = 50,
  bucket: string | null = null,
): Promise<WidgetRows> {
  const result = await apiClient.POST('/api/v1/dashboard/widgets/data', {
    body: { widget, limit, bucket },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return (
    result.data?.data ?? {
      rows: [],
      truncated: false,
    }
  )
}

/** Read the layout of the report of the user. */
export async function getReportLayout(): Promise<ReportLayout | null> {
  const result = await apiClient.GET('/api/v1/dashboard/layout')
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}

/** Store the layout of the report of the user. */
export async function saveReportLayout(widgets: ReportWidgetInput[]): Promise<ReportLayout | null> {
  const result = await apiClient.PUT('/api/v1/dashboard/layout', {
    body: { widgets },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}

/** Restore the default layout of the report of the user. */
export async function resetReportLayout(): Promise<ReportLayout | null> {
  const result = await apiClient.POST('/api/v1/dashboard/layout/reset')
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}
