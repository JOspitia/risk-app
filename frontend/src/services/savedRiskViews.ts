import { apiClient, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'

export type SavedRiskViewFilters = components['schemas']['SavedRiskViewFilters']
type SavedRiskView = components['schemas']['SavedRiskViewResource']
type SavedRiskViewWrite = components['schemas']['WriteSavedRiskViewRequest']

export async function listSavedRiskViews(page: number, signal: AbortSignal) {
  const result = await apiClient.GET('/api/v1/risks/saved-views', {
    params: { query: { page } },
    signal,
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  if (!result.data?.data) throw new Error('The saved views response was empty.')
  return {
    items: result.data.data,
    page: result.data.page,
    total: result.data.total,
    size: result.data.size,
  }
}

export async function createSavedRiskView(body: SavedRiskViewWrite, signal: AbortSignal): Promise<SavedRiskView> {
  const result = await apiClient.POST('/api/v1/risks/saved-views', { body, signal })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  if (!result.data?.data) throw new Error('The saved view response was empty.')
  return result.data.data
}

export async function updateSavedRiskView(id: string, body: SavedRiskViewWrite, signal: AbortSignal): Promise<SavedRiskView> {
  const result = await apiClient.PUT('/api/v1/risks/saved-views/{view_id}', {
    params: { path: { view_id: id } },
    body,
    signal,
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  if (!result.data?.data) throw new Error('The saved view response was empty.')
  return result.data.data
}
