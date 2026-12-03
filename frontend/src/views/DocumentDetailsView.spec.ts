import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

/**
 * Document details (HU-09).
 *
 * Verify what is **visible**: document status, analysis results (executive
 * summary and risks with confidence and pages), and downloads. Also verify
 * what is **not** visible: the bucket path (CA-14).
 *
 * The API client is mocked to respond by path; no network requests are made.
 */
const apiClient = vi.hoisted(() => ({ GET: vi.fn(), DELETE: vi.fn() }))

vi.mock('@/api/client', () => {
  class ApiError extends Error {
    readonly status: number
    readonly code: string

    constructor(status: number, code: string, detail: string) {
      super(detail)
      this.name = 'ApiError'
      this.status = status
      this.code = code
    }
  }

  return {
    apiClient,
    ApiError,
    errorFromResponse: (error: unknown, status: number) => {
      const envelope = error as
        | { message?: string; errors?: { code: string; detail: string }[] }
        | undefined
      const first = envelope?.errors?.[0]
      const detail =
        first?.detail ??
        envelope?.message ??
        `The API returned status ${status}`
      return new ApiError(status, first?.code ?? 'unknown_error', detail)
    },
  }
})

import DocumentDetailsView from '@/views/DocumentDetailsView.vue'

const ID = 'd1c00000-0000-0000-0000-000000000000'

const DOCUMENT = {
  document_id: ID,
  file_name: 'sample-contract.pdf',
  status: 'completed',
  total_pages: 42,
  error_message: null,
  has_file: true,
  created_at: '2026-11-29T10:00:00Z',
  job: null,
  // The bucket path is not part of the DTO (CA-14). Include it deliberately:
  // the view must ignore it even if someone adds it to the response.
  storage_path: 'organizations/c41a/documents/d1c0/sample-contract.pdf',
  file_path: 'organizations/c41a/documents/d1c0/sample-contract.pdf',
}

const ANALYSIS = {
  document_id: ID,
  total_chunks: 2,
  executive_summary: 'The document contains a relevant security finding.',
  risks: [
    {
      key: 'r-3f9a2c',
      title: 'Unencrypted credential handling',
      description: 'Credentials appear in plaintext in section 4.2.',
      data: { category: 'Security' },
      evidence: {
        pages: [12, 13],
        quote: 'The system stores keys in plaintext.',
      },
      confidence: 'high',
    },
  ],
  summaries: [
    { index: 1, pages: '1-20', summary: 'The first chunk describes the contract subject.' },
  ],
  template_version: 3,
  template_name: 'Vulnerability report v1',
  analyzed_at: '2026-11-29T12:00:00Z',
}

/** Successful API response envelope. */
function envelopeOk(data: unknown): unknown {
  return {
    data: {
      success: true,
      message: 'OK',
      data: data,
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

function envelopeBlocks(chunks: unknown[], total = chunks.length): unknown {
  return {
    data: {
      success: true,
      message: 'Chunks retrieved',
      data: { chunks: chunks },
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
      page: 1,
      size: 20,
      total,
      totalPages: Math.ceil(total / 20),
      hasNext: total > 20,
      hasPrevious: false,
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

/** Error envelope, with the same shape and a null `data` value. */
function envelopeError(message: string, code: string, status: number): unknown {
  return {
    data: undefined,
    error: {
      success: false,
      message: message,
      data: null,
      errors: [{ code: code, detail: message }],
      timestamp: '2026-11-29T12:00:00Z',
    },
    response: new Response(null, { status: status }),
  }
}

/** Effective permissions response requested by the permissions store. */
function envelopePermissions(permissions: string[]): unknown {
  return envelopeOk({ permissions: permissions })
}

/**
 * The label and the value of every `<dt>`/`<dd>` pair the screen draws.
 *
 * The pairs are read from the DOM, not from the text: a label and its value are
 * separate elements, and a reading surface must show them as such.
 */
function labeledFields(root: Element): Record<string, string> {
  const fields: Record<string, string> = {}
  for (const term of Array.from(root.querySelectorAll('dt'))) {
    const value = term.nextElementSibling
    if (value !== null) fields[term.textContent?.trim() ?? ''] = value.textContent?.trim() ?? ''
  }
  return fields
}

describe('DocumentDetailsView', () => {
  let router: Router
  /** Effective session permissions, determined by the backend. */
  let effectivePermissions: string[]
  /** Whether the document can be reanalyzed with the current template (HU-10). */
  let canReanalyze: boolean

  beforeEach(() => {
    effectivePermissions = ['documents.view', 'files.download']
    canReanalyze = false
    apiClient.GET.mockReset()
    apiClient.DELETE.mockReset()
    apiClient.DELETE.mockImplementation(() => envelopeOk(null))
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') return envelopeOk(DOCUMENT)
      if (path === '/api/v1/documents/{document_id}/analysis') return envelopeOk(ANALYSIS)
      if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return envelopeOk({
          document_id: ID,
          can_reanalyze: canReanalyze,
          reason: canReanalyze ? null : 'template_unchanged',
          active_template_id: 'c2a00000-0000-0000-0000-000000000000',
          active_template_version: 2,
          analysis_template_id: 'c1a00000-0000-0000-0000-000000000000',
          analysis_template_version: 1,
        })
      }
      if (path === '/api/v1/documents/{document_id}/chunks') {
        return envelopeBlocks([
          { index: 0, pages: '1-3', summary: 'Chunk summary.', data: [{ key: 'r-3f9a2c' }] },
        ])
      }
      if (path === '/api/v1/documents/{document_id}/download') {
        return envelopeOk({ signed_url: 'https://storage/signed.pdf', expires_in: 3600 })
      }
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        {
          path: '/documents',
          name: 'documents',
          component: { template: '<div />' },
        },
        {
          path: '/documents/:id',
          name: 'document-details',
          component: { template: '<div />' },
        },
        {
          path: '/documents/:id/analysis',
          name: 'document-analysis',
          component: { template: '<div />' },
        },
        {
          path: '/documents/:id/reanalysis',
          name: 'document-reanalysis',
          component: { template: '<div />' },
        },
      ],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  async function mountView(id = ID) {
    setActivePinia(createPinia())
    await router.push(`/documents/${id}`)
    await router.isReady()
    const wrapper = mount(DocumentDetailsView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  it('requests the document and its analysis', async () => {
    await mountView()

    const paths = apiClient.GET.mock.calls.map((c) => c[0])
    expect(paths).toContain('/api/v1/documents/{document_id}')
    expect(paths).toContain('/api/v1/documents/{document_id}/analysis')
  })

  it('shows document status and page count', async () => {
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('sample-contract.pdf')
    expect(wrapper.text()).toContain('Completed')
    expect(wrapper.text()).toContain('42')
    // The status is a readable label, never the key the system stores
    // (section 14 of `docs/FRONTEND-ARCHITECTURE.md`).
    expect(wrapper.text()).not.toContain('completed')
  })

  it('shows the executive summary and risks with confidence and evidence pages', async () => {
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('The document contains a relevant security finding.')
    expect(wrapper.text()).toContain('Unencrypted credential handling')
    expect(wrapper.text()).toContain('Credentials appear in plaintext')
    expect(wrapper.text()).toContain('High')
    expect(wrapper.text()).toContain('12, 13')
    expect(wrapper.text()).toContain('The system stores keys in plaintext.')
  })

  it('states what was analysed before the findings', async () => {
    const wrapper = await mountView()

    // The reader knows the source before judging the result (ADR-83).
    expect(wrapper.text()).toContain('Template')
    expect(wrapper.text()).toContain('Vulnerability report v1 · v3')
    expect(wrapper.text()).toContain('Analysed on')
    expect(wrapper.text()).toContain('2026')
    expect(wrapper.text()).toContain('Sections reviewed')
  })

  it('shows the version alone when the template name is not visible', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') return envelopeOk(DOCUMENT)
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return envelopeOk({ ...ANALYSIS, template_name: null })
      }
      if (path === '/api/v1/documents/{document_id}/chunks') return envelopeBlocks([])
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()

    // The version used is stated even when the name cannot be resolved (EC-06).
    expect(wrapper.text()).toContain('Version 3')
    expect(wrapper.text()).not.toContain('Vulnerability report v1')
  })

  it('shows structured data and the summary for each chunk', async () => {
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Chunk summary.')
    expect(wrapper.text()).toContain('r-3f9a2c')
    const call = apiClient.GET.mock.calls.find(
      (c) => c[0] === '/api/v1/documents/{document_id}/chunks',
    )
    expect(call?.[1]).toEqual({
      params: {
        path: { document_id: ID },
        query: { page: 1, size: 20 },
      },
    })
  })

  it('shows the extracted fields with labels instead of a raw payload dump', async () => {
    const wrapper = await mountView()

    // A reading surface does not show a raw payload: no `<pre>` dump and no
    // quoted JSON keys (section 14 of `docs/FRONTEND-ARCHITECTURE.md`, ADR-79).
    expect(wrapper.findAll('pre')).toHaveLength(0)
    expect(wrapper.text()).not.toContain('"category"')
    expect(wrapper.text()).not.toContain('"key"')
    // The same information, with a readable label per field.
    expect(labeledFields(wrapper.element)).toMatchObject({
      Category: 'Security',
      Key: 'r-3f9a2c',
    })
  })

  it('shows an em dash for an empty value and joins a list with commas', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') return envelopeOk(DOCUMENT)
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return envelopeOk({
          ...ANALYSIS,
          risks: [
            {
              ...ANALYSIS.risks[0],
              data: {
                category: 'Security',
                severity: null,
                cvss_score: '',
                affected_components: ['api', 'web'],
              },
            },
          ],
        })
      }
      if (path === '/api/v1/documents/{document_id}/chunks') return envelopeBlocks([])
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()

    expect(labeledFields(wrapper.element)).toMatchObject({
      Category: 'Security',
      Severity: '—',
      'Cvss score': '—',
      'Affected components': 'api, web',
    })
  })

  it('does not draw the machine-only detail of a block', async () => {
    const wrapper = await mountView()

    // The block index and its page range say how the pipeline split the
    // document; a decision does not need them (section 2, ADR-79).
    expect(wrapper.text()).not.toContain('1-3')
    expect(wrapper.text()).not.toContain('Block')
  })

  it('does not display the bucket path', async () => {
    const wrapper = await mountView()

    expect(wrapper.text()).not.toContain('organizations/c41a')
    expect(wrapper.text()).not.toContain('file_path')
  })

  it('shows status and progress on analysis 404 instead of an empty analysis', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') {
        return envelopeOk({
          ...DOCUMENT,
          status: 'in_progress',
          job: {
            status: 'in_progress',
            progress: 40,
            current_step: 'Analyzing block 7 of 34',
            duration_ms: null,
          },
        })
      }
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return envelopeError('The analysis does not exist yet', 'not_found', 404)
      }
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()

    // The document status and its progress.
    expect(wrapper.text()).toContain('In progress')
    expect(wrapper.text()).toContain('Analyzing block 7 of 34')
    // The status is a readable label, never the key the system stores.
    expect(wrapper.text()).not.toContain('in_progress')
    // And no empty analysis: no findings list and no blank summary.
    expect(wrapper.text()).not.toContain('Findings')
    expect(wrapper.text()).not.toContain('No executive summary')
  })

  it('humanizes a progress step that was stored as a key', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') {
        return envelopeOk({
          ...DOCUMENT,
          status: 'in_progress',
          job: {
            status: 'in_progress',
            progress: 100,
            current_step: 'synthetic_demo_loaded',
            duration_ms: null,
          },
        })
      }
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return envelopeError('The analysis does not exist yet', 'not_found', 404)
      }
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()

    // A raw key is never a label (section 14 of `docs/FRONTEND-ARCHITECTURE.md`).
    expect(wrapper.text()).toContain('Synthetic demo loaded')
    expect(wrapper.text()).not.toContain('synthetic_demo_loaded')
  })

  it('shows the error message for a failed document', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') {
        return envelopeOk({
          ...DOCUMENT,
          status: 'error',
          error_message: 'The analysis failed in the browser.',
        })
      }
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return envelopeError('The analysis does not exist yet', 'not_found', 404)
      }
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Error')
    expect(wrapper.text()).toContain('The analysis failed in the browser.')
  })

  it('navigates to analysis from the analyze button', async () => {
    effectivePermissions = ['documents.view', 'documents.analyze']
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') {
        return envelopeOk({ ...DOCUMENT, status: 'in_progress' })
      }
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return envelopeError('The analysis does not exist yet', 'not_found', 404)
      }
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()
    await wrapper.find('#analyze-from-detail').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('document-analysis')
  })

  it('adds the document to the local queue from the queue button', async () => {
    effectivePermissions = ['documents.view', 'documents.analyze']
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') {
        return envelopeOk({ ...DOCUMENT, status: 'in_progress' })
      }
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return envelopeError('The analysis does not exist yet', 'not_found', 404)
      }
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()
    await wrapper.find('#queue-analysis').trigger('click')
    await flushPromises()

    expect(localStorage.getItem('riskapp.analysis-queue')).toContain(ID)
    expect(router.currentRoute.value.name).toBe('document-analysis')
  })

  it('does not offer analysis for a completed document (HU-10)', async () => {
    effectivePermissions = ['documents.view', 'documents.analyze']

    const wrapper = await mountView()

    expect(wrapper.find('#analyze-from-detail').exists()).toBe(false)
  })

  it('offers reanalysis when the template changed and permission is granted', async () => {
    effectivePermissions = ['documents.view', 'documents.analyze']
    canReanalyze = true

    const wrapper = await mountView()

    expect(wrapper.find('#reanalyze-from-detail').exists()).toBe(true)
  })

  it('does not offer reanalysis when the template has not changed', async () => {
    effectivePermissions = ['documents.view', 'documents.analyze']
    canReanalyze = false

    const wrapper = await mountView()

    expect(wrapper.find('#reanalyze-from-detail').exists()).toBe(false)
  })

  it('does not offer reanalysis without analysis permission', async () => {
    effectivePermissions = ['documents.view']
    canReanalyze = true

    const wrapper = await mountView()

    expect(wrapper.find('#reanalyze-from-detail').exists()).toBe(false)
  })

  it('the reanalysis button opens the reanalysis view', async () => {
    effectivePermissions = ['documents.view', 'documents.analyze']
    canReanalyze = true

    const wrapper = await mountView()
    await wrapper.find('#reanalyze-from-detail').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('document-reanalysis')
    expect(router.currentRoute.value.params['id']).toBe(ID)
  })

  it('does not show the delete action without permission', async () => {
    const wrapper = await mountView()

    expect(wrapper.find('#delete-document').exists()).toBe(false)
  })

  it('confirms the file is also deleted and cannot be recovered', async () => {
    effectivePermissions = ['documents.view', 'documents.delete']

    const wrapper = await mountView()
    await wrapper.find('#delete-document').trigger('click')

    expect(wrapper.get('[role="dialog"]').text()).toContain('original file')
    expect(wrapper.get('[role="dialog"]').text()).toContain('cannot be undone')
    expect(apiClient.DELETE).not.toHaveBeenCalled()
  })

  it('cancels deletion without calling the API', async () => {
    effectivePermissions = ['documents.view', 'documents.delete']

    const wrapper = await mountView()
    await wrapper.find('#delete-document').trigger('click')
    await wrapper.get('[role="dialog"]').get('button:not([aria-label])').trigger('click')

    expect(apiClient.DELETE).not.toHaveBeenCalled()
  })

  it('deletes the document and returns to the list', async () => {
    effectivePermissions = ['documents.view', 'documents.delete']

    const wrapper = await mountView()
    await wrapper.find('#delete-document').trigger('click')
    await wrapper.find('#confirm-delete-document').trigger('click')
    await flushPromises()

    expect(apiClient.DELETE).toHaveBeenCalledWith('/api/v1/documents/{document_id}', {
      params: { path: { document_id: ID } },
    })
    expect(router.currentRoute.value.name).toBe('documents')
  })

  it('shows the deletion error and keeps the detail view open', async () => {
    effectivePermissions = ['documents.view', 'documents.delete']
    apiClient.DELETE.mockImplementation(() =>
      envelopeError('The file could not be deleted', 'unexpected_error', 500),
    )

    const wrapper = await mountView()
    await wrapper.find('#delete-document').trigger('click')
    await wrapper.find('#confirm-delete-document').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('The file could not be deleted')
    expect(router.currentRoute.value.name).toBe('document-details')
  })

  it('requests and opens the signed download URL', async () => {
    const openSpy = vi.spyOn(window, 'open').mockImplementation(() => null)

    const wrapper = await mountView()
    await wrapper.find('#download-document').trigger('click')
    await flushPromises()

    expect(openSpy).toHaveBeenCalledWith(
      'https://storage/signed.pdf',
      '_blank',
      'noopener',
    )
  })

  it('opens the PDF preview inline without triggering a download', async () => {
    const openSpy = vi.spyOn(window, 'open').mockImplementation(() => null)
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') return envelopeOk(DOCUMENT)
      if (path === '/api/v1/documents/{document_id}/analysis') return envelopeOk(ANALYSIS)
      if (path === '/api/v1/documents/{document_id}/download') {
        return envelopeOk({
          signed_url: 'https://storage/signed.pdf?token=temporary&download=',
          expires_in: 3600,
        })
      }
      if (path === '/api/v1/documents/{document_id}/chunks') return envelopeBlocks([])
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()
    await wrapper.find('#preview-document').trigger('click')
    await flushPromises()

    expect(openSpy).toHaveBeenCalledWith(
      'https://storage/signed.pdf?token=temporary',
      '_blank',
      'noopener',
    )
  })

  it('requests a new URL when the signed URL has expired', async () => {
    const openSpy = vi.spyOn(window, 'open').mockImplementation(() => null)
    let attempts = 0
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/documents/{document_id}') return envelopeOk(DOCUMENT)
      if (path === '/api/v1/documents/{document_id}/analysis') return envelopeOk(ANALYSIS)
      if (path === '/api/v1/documents/{document_id}/download') {
        attempts += 1
        if (attempts === 1) {
          return envelopeError('The signed link expired', 'link_expired', 403)
        }
        return envelopeOk({ signed_url: 'https://storage/signed-new.pdf', expires_in: 3600 })
      }
      return envelopeError('Unstubbed route', 'unknown_error', 500)
    })

    const wrapper = await mountView()
    await wrapper.find('#download-document').trigger('click')
    await flushPromises()

    expect(attempts).toBe(2)
    expect(openSpy).toHaveBeenCalledWith(
      'https://storage/signed-new.pdf',
      '_blank',
      'noopener',
    )
  })
})
