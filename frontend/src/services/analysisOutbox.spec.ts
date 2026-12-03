import { Blob as NodeBlob } from 'node:buffer'
import { IDBFactory } from 'fake-indexeddb'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ post: vi.fn() }))

vi.mock('@/api/client', () => ({
  apiClient: { POST: api.post },
  errorFromResponse: vi.fn(() => new Error('Submission failed')),
}))

import {
  deleteOfflinePackage,
  deletePendingResult,
  getOfflinePackage,
  getPendingResult,
  listPendingResults,
  saveOfflinePackage,
  savePendingResult,
  syncPendingResults,
} from '@/services/analysisOutbox'
import type { AnalysisResult } from '@/services/analysisPipeline'

const RESULT = {
  plantillaId: 'template-1',
  plantillaVersion: 3,
  resumenEjecutivo: 'Summary',
  risks: [],
  bloques: [],
} satisfies AnalysisResult

describe('analysis outbox', () => {
  beforeEach(() => {
    vi.stubGlobal('indexedDB', new IDBFactory())
    vi.stubGlobal('Blob', NodeBlob)
    api.post.mockReset()
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('persists pending results across database connections and scopes them to the user', async () => {
    await savePendingResult('user-a', 'document-1', RESULT)
    await savePendingResult('user-b', 'document-1', { ...RESULT, resumenEjecutivo: 'Other user' })

    expect(await getPendingResult('user-a', 'document-1')).toMatchObject({
      userId: 'user-a',
      documentId: 'document-1',
      result: RESULT,
    })
    expect((await listPendingResults('user-a')).map((item) => item.userId)).toEqual(['user-a'])
    expect(await getPendingResult('user-a', 'document-missing')).toBeNull()
  })

  it('persists the PDF, template, and model settings needed by offline analysis', async () => {
    const pdf = new Blob(['private pdf bytes'], { type: 'application/pdf' })
    await saveOfflinePackage(
      'user-a',
      'document-1',
      pdf,
      { templateId: 'template-1', version: 3, instruction: 'Extract risks', schema: { type: 'object' } },
      { key: 'local-model', contextWindow: 4096, temperature: 0.1, overlapPages: 1 },
    )

    const saved = await getOfflinePackage('user-a', 'document-1')
    expect(saved?.pdf.type).toBe('application/pdf')
    expect(await saved?.pdf.text()).toBe('private pdf bytes')
    expect(saved?.template.version).toBe(3)
    expect(saved?.model.key).toBe('local-model')
    expect(await getOfflinePackage('user-b', 'document-1')).toBeNull()

    await deleteOfflinePackage('user-a', 'document-1')
    expect(await getOfflinePackage('user-a', 'document-1')).toBeNull()
  })

  it('removes a pending result by user and document key', async () => {
    await savePendingResult('user-a', 'document-1', RESULT)
    await deletePendingResult('user-a', 'document-1')

    expect(await listPendingResults('user-a')).toEqual([])
  })

  it('sends pending results when online and removes both local records after acceptance', async () => {
    await savePendingResult('user-a', 'document-1', RESULT)
    await saveOfflinePackage(
      'user-a', 'document-1', new NodeBlob(['pdf'], { type: 'application/pdf' }),
      { templateId: 'template-1', version: 3, instruction: 'Extract', schema: {} },
      { key: 'local-model', contextWindow: 4096, temperature: 0.1, overlapPages: 1 },
    )
    api.post.mockResolvedValue({ response: { ok: true, status: 201 }, data: { data: {} } })

    await syncPendingResults('user-a')

    expect(api.post).toHaveBeenCalledOnce()
    expect(api.post.mock.calls[0]?.[0]).toBe('/api/v1/documents/{document_id}/analysis')
    expect(await getPendingResult('user-a', 'document-1')).toBeNull()
    expect(await getOfflinePackage('user-a', 'document-1')).toBeNull()
  })

  it('retains the queued result when the server rejects it', async () => {
    await savePendingResult('user-a', 'document-1', RESULT)
    api.post.mockResolvedValue({
      response: { ok: false, status: 422 },
      error: { errors: [] },
    })

    await syncPendingResults('user-a')

    expect(await getPendingResult('user-a', 'document-1')).not.toBeNull()
  })
})
