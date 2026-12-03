import { apiClient, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'

type RiskApi = components['schemas']['app__adapters__http__schemas__risks__RiesgoResource']

export type Risk = RiskApi
export type RiskDetails = components['schemas']['RiesgoDetalleResource']
export type RiskSummary = components['schemas']['ResumenRiesgosResource']
export type RiskHistory = components['schemas']['HistorialRiesgoResource']
export type RiskManagementChanges = components['schemas']['GestionRiesgoRequest']
export type PentestFollowUp = components['schemas']['SeguimientoPentestListadoResource']
export type PentestData = {
  service: string
  serviceVersion: string
  evaluationName: string
  defaultOwnerName: string
  defaultOwnerEmail: string
  reportDate?: string | null
  dueDate?: string | null
}
export type UpdatedPentest = {
  documentId: string
  service: string
  serviceVersion: string
  evaluationName: string
  defaultOwnerName: string
  defaultOwnerEmail: string
  reportDate: string | null
  dueDate: string | null
}

export type RiskFilters = {
  page?: number
  size?: number
  search?: string
  status?: string
  service?: string
  serviceVersion?: string
  documentId?: string
}

export async function listRisks(filters: RiskFilters = {}) {
  const { search, service, serviceVersion, documentId, ...pagination } = filters
  const query = {
    ...pagination,
    ...(search !== undefined ? { search } : {}),
    ...(service !== undefined ? { service } : {}),
    ...(serviceVersion !== undefined ? { service_version: serviceVersion } : {}),
    ...(documentId !== undefined ? { document_id: documentId } : {}),
  }
  const result = await apiClient.GET('/api/v1/risks', { params: { query } })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return {
    items: result.data?.data ?? [],
    page: result.data?.page ?? 1,
    size: result.data?.size ?? filters.size ?? 20,
    total: result.data?.total ?? 0,
  }
}

export async function getRiskSummary(): Promise<RiskSummary | null> {
  const result = await apiClient.GET('/api/v1/risks/summary')
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}

export async function listFollowUpRisks(): Promise<Risk[]> {
  const result = await apiClient.GET('/api/v1/risks/follow-ups')
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? []
}

export async function listAcceptedRisks(): Promise<Risk[]> {
  const result = await apiClient.GET('/api/v1/risks/acceptances')
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? []
}

export async function getRisk(riskId: string): Promise<RiskDetails | null> {
  const result = await apiClient.GET('/api/v1/risks/{risk_id}', {
    params: { path: { risk_id: riskId } },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}

export async function updateRisk(
  riskId: string,
  changes: RiskManagementChanges,
): Promise<Risk | null> {
  const result = await apiClient.PUT('/api/v1/risks/{risk_id}', {
    params: { path: { risk_id: riskId } },
    body: changes,
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}

export async function updatePentest(
  documentId: string,
  changes: PentestData,
): Promise<UpdatedPentest | null> {
  const result = await apiClient.PUT('/api/v1/risks/pentest/{document_id}', {
    params: { path: { document_id: documentId } },
    body: {
      service: changes.service,
      service_version: changes.serviceVersion,
      evaluation_name: changes.evaluationName,
      default_owner_name: changes.defaultOwnerName,
      default_owner_email: changes.defaultOwnerEmail,
      ...(changes.reportDate !== undefined ? { report_date: changes.reportDate } : {}),
      ...(changes.dueDate !== undefined ? { due_date: changes.dueDate } : {}),
    },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  const data = result.data?.data
  return data ? {
    documentId: data.document_id,
    service: data.service,
    serviceVersion: data.service_version,
    evaluationName: data.evaluation_name,
    defaultOwnerName: data.default_owner_name,
    defaultOwnerEmail: data.default_owner_email,
    reportDate: data.report_date,
    dueDate: data.due_date,
  } : null
}

export async function addRiskFollowUp(
  riskId: string,
  note: string,
): Promise<RiskHistory | null> {
  const result = await apiClient.POST('/api/v1/risks/{risk_id}/follow-ups', {
    params: { path: { risk_id: riskId } },
    body: { note },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? null
}

export async function addPentestFollowUp(
  documentId: string,
  riskIds: string[],
  note: string,
  recipients: string[],
): Promise<string> {
  const result = await apiClient.POST('/api/v1/risks/follow-ups/pentest', {
    body: { document_id: documentId, risk_ids: riskIds, note, recipients },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data?.email_status ?? 'not_requested'
}

export async function listPentestFollowUps(documentId?: string): Promise<PentestFollowUp[]> {
  const result = await apiClient.GET('/api/v1/risks/follow-ups/pentest', {
    params: { query: documentId ? { document_id: documentId } : {} },
  })
  if (!result.response.ok) throw errorFromResponse(result.error, result.response.status)
  return result.data?.data ?? []
}
