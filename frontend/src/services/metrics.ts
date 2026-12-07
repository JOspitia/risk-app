import { apiClient, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'
import type { MetricWidget } from '@/shared/metrics'

export type { MetricWidget }

export type MetricBucket = components['schemas']['MetricBucketResource']
export type MetricResult = components['schemas']['MetricResultResource']
export type DashboardLayout = components['schemas']['DashboardLayoutResource']
export type MetricWidgetInput = components['schemas']['MetricWidgetRequest']

/** Ask the backend for the value of every widget of the workspace. */
export async function queryMetrics(widgets: MetricWidgetInput[]): Promise<MetricResult[]> {
  const result = await apiClient.POST('/api/v1/dashboard/metrics', {
    body: { widgets },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data?.widgets ?? []
}

/** Read the layout of the home of the user. */
export async function getDashboardLayout(): Promise<DashboardLayout | null> {
  const result = await apiClient.GET('/api/v1/dashboard/layout')
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}

/** Store the layout of the home of the user. */
export async function saveDashboardLayout(
  widgets: MetricWidgetInput[],
): Promise<DashboardLayout | null> {
  const result = await apiClient.PUT('/api/v1/dashboard/layout', {
    body: { widgets },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}

/** Restore the default layout of the home of the user. */
export async function resetDashboardLayout(): Promise<DashboardLayout | null> {
  const result = await apiClient.POST('/api/v1/dashboard/layout/reset')
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}
