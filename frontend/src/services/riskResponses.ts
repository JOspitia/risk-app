import { apiClient, errorFromResponse } from '@/api/client'
import { supabase } from '@/api/supabase'
import type { components } from '@/api/types'

type RiskResponseApi = components['schemas']['RespuestaRiesgoResource']
type PentestResponseApi = components['schemas']['RespuestaPentestResource']
export type RiskResponse = Omit<RiskResponseApi, 'file_name' | 'created_at'> & { nombre_archivo: string; creado_en: string; ruta_archivo: string }
export type PentestResponse = Omit<PentestResponseApi, 'file_name' | 'created_at'> & { nombre_archivo: string; creado_en: string; ruta_archivo: string }

function mapResponse(response: RiskResponseApi): RiskResponse {
  return { ...response, nombre_archivo: response.file_name, creado_en: response.created_at, ruta_archivo: response.file_path }
}

function mapPentestResponse(response: PentestResponseApi): PentestResponse {
  return { ...response, nombre_archivo: response.file_name, creado_en: response.created_at, ruta_archivo: response.file_path }
}

export async function uploadRiskResponse(riskId: string, file: File): Promise<void> {
  if (file.type !== 'application/pdf' || file.size < 1 || file.size > 50 * 1024 * 1024) {
    throw new Error('Choose a PDF file up to 50 MB.')
  }
  const signature = new Uint8Array(await file.slice(0, 5).arrayBuffer())
  if (new TextDecoder().decode(signature) !== '%PDF-') {
    throw new Error('The selected file is not a valid PDF.')
  }
  const authSession = await supabase.auth.getUser()
  if (authSession.error || !authSession.data.user) throw new Error('Your session has expired. Sign in again.')
  const objectId = crypto.randomUUID()
  const storagePath = `${authSession.data.user.id}/${riskId}/${objectId}.pdf`
  const upload = await supabase.storage.from('responses').upload(storagePath, file, {
    contentType: 'application/pdf',
    upsert: false,
  })
  if (upload.error) throw new Error('The response PDF could not be uploaded to private storage.')
  const registration = await apiClient.POST('/api/v1/risks/{risk_id}/responses', {
    params: { path: { risk_id: riskId } },
    body: { file_path: storagePath, file_name: file.name, size_bytes: file.size },
  })
  if (!registration.response.ok) throw errorFromResponse(registration.error, registration.response.status)
}

export async function listRiskResponses(riskId: string): Promise<RiskResponse[]> {
  const response = await apiClient.GET('/api/v1/risks/{risk_id}/responses', {
    params: { path: { risk_id: riskId } },
  })
  if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
  return response.data?.data?.map(mapResponse) ?? []
}

export async function uploadPentestResponse(documentId: string, file: File): Promise<void> {
  if (file.type !== 'application/pdf' || file.size < 1 || file.size > 50 * 1024 * 1024) {
    throw new Error('Choose a PDF file up to 50 MB.')
  }
  const signature = new Uint8Array(await file.slice(0, 5).arrayBuffer())
  if (new TextDecoder().decode(signature) !== '%PDF-') {
    throw new Error('The selected file is not a valid PDF.')
  }
  const authSession = await supabase.auth.getUser()
  if (authSession.error || !authSession.data.user) throw new Error('Your session has expired. Sign in again.')
  const storagePath = `${authSession.data.user.id}/pentest/${documentId}/${crypto.randomUUID()}.pdf`
  const upload = await supabase.storage.from('responses').upload(storagePath, file, {
    contentType: 'application/pdf',
    upsert: false,
  })
  if (upload.error) throw new Error('The response PDF could not be uploaded to private storage.')
  const registration = await apiClient.POST('/api/v1/risks/pentest/{document_id}/response-files', {
    params: { path: { document_id: documentId } },
    body: { file_path: storagePath, file_name: file.name, size_bytes: file.size },
  })
  if (!registration.response.ok) throw errorFromResponse(registration.error, registration.response.status)
}

export async function listPentestResponseFiles(documentId: string): Promise<RiskResponse[]> {
  const response = await apiClient.GET('/api/v1/risks/pentest/{document_id}/response-files', {
    params: { path: { document_id: documentId } },
  })
  if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
  return response.data?.data?.map(mapResponse) ?? []
}

export async function listPentestResponses(documentId: string): Promise<PentestResponse[]> {
  const response = await apiClient.GET('/api/v1/risks/pentest/{document_id}/responses', {
    params: { path: { document_id: documentId } },
  })
  if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
  return response.data?.data?.map(mapPentestResponse) ?? []
}

export async function openRiskResponse(storagePath: string): Promise<string> {
  const result = await supabase.storage.from('responses').createSignedUrl(storagePath, 3600)
  if (result.error || !result.data.signedUrl) {
    throw new Error('Could not create a private link for this response PDF.')
  }
  return result.data.signedUrl
}
