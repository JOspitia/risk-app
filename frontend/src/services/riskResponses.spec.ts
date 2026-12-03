import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * Risk response files service.
 *
 * The API emits the canonical English names (`file_name`, `file_path` and
 * `created_at`). The service returns that payload unchanged: there is no
 * renaming layer and no Spanish compatibility alias.
 */
const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn() }))

vi.mock('@/api/client', () => ({
  apiClient: api,
  errorFromResponse: (_body: unknown, status: number) => new Error(`API ${status}`),
}))
vi.mock('@/api/supabase', () => ({
  supabase: {
    auth: { getUser: vi.fn() },
    storage: { from: vi.fn() },
  },
}))

import {
  listPentestResponseFiles,
  listPentestResponses,
  listRiskResponses,
} from '@/services/riskResponses'

/** A response file as the API returns it. */
const RESPONSE_FILE = {
  id: 'file-1',
  file_name: 'acceptance.pdf',
  file_path: 'user/risk/file.pdf',
  size_bytes: 1024,
  created_at: '2026-11-29T10:00:00Z',
}

/** A pentest response file: the same resource with the risk it answers. */
const PENTEST_RESPONSE_FILE = {
  ...RESPONSE_FILE,
  riesgo_id: 'risk-1',
  key: 'R-1',
  title: 'Finding',
}

describe('risk response files service', () => {
  beforeEach(() => {
    vi.resetAllMocks()
  })

  it('returns the risk response files with the canonical English field names', async () => {
    api.GET.mockResolvedValue({ response: { ok: true }, data: { data: [RESPONSE_FILE] } })

    const files = await listRiskResponses('risk-1')

    expect(api.GET).toHaveBeenCalledWith('/api/v1/risks/{risk_id}/responses', {
      params: { path: { risk_id: 'risk-1' } },
    })
    expect(files).toEqual([RESPONSE_FILE])
    expect(files[0]).toMatchObject({
      file_name: 'acceptance.pdf',
      file_path: 'user/risk/file.pdf',
      created_at: '2026-11-29T10:00:00Z',
    })
  })

  it('does not add Spanish compatibility aliases to the response files', async () => {
    api.GET.mockResolvedValue({ response: { ok: true }, data: { data: [RESPONSE_FILE] } })

    const files = await listRiskResponses('risk-1')

    expect(files[0]).not.toHaveProperty('nombre_archivo')
    expect(files[0]).not.toHaveProperty('creado_en')
    expect(files[0]).not.toHaveProperty('ruta_archivo')
  })

  it('returns the pentest response files unchanged', async () => {
    api.GET.mockResolvedValue({
      response: { ok: true },
      data: { data: [PENTEST_RESPONSE_FILE] },
    })

    const files = await listPentestResponseFiles('document-1')

    expect(api.GET).toHaveBeenCalledWith('/api/v1/risks/pentest/{document_id}/response-files', {
      params: { path: { document_id: 'document-1' } },
    })
    expect(files).toEqual([PENTEST_RESPONSE_FILE])
  })

  it('returns the pentest responses unchanged', async () => {
    api.GET.mockResolvedValue({
      response: { ok: true },
      data: { data: [PENTEST_RESPONSE_FILE] },
    })

    const responses = await listPentestResponses('document-1')

    expect(api.GET).toHaveBeenCalledWith('/api/v1/risks/pentest/{document_id}/responses', {
      params: { path: { document_id: 'document-1' } },
    })
    expect(responses).toEqual([PENTEST_RESPONSE_FILE])
    expect(responses[0]).not.toHaveProperty('nombre_archivo')
    expect(responses[0]).not.toHaveProperty('creado_en')
    expect(responses[0]).not.toHaveProperty('ruta_archivo')
  })

  it('returns an empty list when the API sends no data', async () => {
    api.GET.mockResolvedValue({ response: { ok: true }, data: { data: null } })

    await expect(listRiskResponses('risk-1')).resolves.toEqual([])
  })
})
