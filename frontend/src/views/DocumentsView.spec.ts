import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

/**
 * Document list (HU-09).
 *
 * Verify visible rows and statuses, URL-based filters, pagination, empty
 * state, and error handling.
 *
 * The API client is mocked to respond by path; no network requests are made.
 * The in-memory router still verifies URL-based filters (CA-13).
 */
const apiClient = vi.hoisted(() => ({ GET: vi.fn() }))
const TEMPLATE_OPTION = {
  template_id: '9f0c0000-0000-0000-0000-000000000000',
  name: 'Vulnerability findings',
  version: 1,
  active: true,
  is_system: false,
  analyses: 2,
}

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
      return new ApiError(status, first?.code ?? 'error_desconocido', detail)
    },
  }
})

import DocumentsView from '@/views/DocumentsView.vue'

const DOCUMENT = {
  document_id: 'd1c00000-0000-0000-0000-000000000000',
  file_name: 'sample-contract.pdf',
  status: 'completed',
  total_pages: 42,
  error_message: null,
  has_file: true,
  created_at: '2026-11-29T10:00:00Z',
  // The bucket path is not part of the DTO (CA-14). Include it deliberately:
  // the view must ignore it even if someone adds it to the response.
  storage_path: 'organizations/c41a/documents/d1c0/sample-contract.pdf',
}

/** API envelope with pagination metadata (SKILL.md 8). */
function envelopeListado(
  documentos: unknown[],
  metadatos: Record<string, unknown> = {},
): unknown {
  return {
    data: {
      success: true,
      message: 'Documents retrieved',
      data: { documents: documentos },
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
      page: 1,
      size: 20,
      total: documentos.length,
      totalPages: 1,
      hasNext: false,
      hasPrevious: false,
      ...metadatos,
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

function envelopeOpcionesTemplate(): unknown {
  return {
    data: {
      success: true,
      message: 'Template options retrieved',
      data: [TEMPLATE_OPTION],
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

/** Error envelope with the same shape and a null `data` value. */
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
function envelopePermisos(permissions: string[]): unknown {
  return {
    data: {
      success: true,
      message: 'Permissions retrieved',
      data: { permissions: permissions },
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

describe('DocumentsView', () => {
  let router: Router
  /** Effective session permissions, determined by the backend. */
  let permissionsEfectivos: string[]

  beforeEach(() => {
    permissionsEfectivos = []
    apiClient.GET.mockReset()
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermisos(permissionsEfectivos)
      if (path === '/api/v1/templates/filter-options') return envelopeOpcionesTemplate()
      if (path === '/api/v1/documents') return envelopeListado([DOCUMENT])
      return envelopeError('Unstubbed API route', 'unknown_error', 500)
    })

    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/documents', name: 'documents', component: { template: '<div />' } },
        { path: '/risks', name: 'risks', component: { template: '<div />' } },
        { path: '/documents/new', name: 'new-document', component: { template: '<div />' } },
        {
          path: '/documents/:id',
          name: 'document-details',
          component: { template: '<div />' },
        },
      ],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  async function montar(path = '/documents') {
    // Una session de pinia por montaje: los permissions son de la session y no se
    // cachean entre una pantalla y otra.
    setActivePinia(createPinia())
    await router.push(path)
    await router.isReady()
    const wrapper = mount(DocumentsView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  /** Most recent list request and its parameters. */
  function llamadaAlListado(): { path: string; options: unknown } | undefined {
    const llamadas = apiClient.GET.mock.calls.filter((c) => c[0] === '/api/v1/documents')
    const llamada = llamadas[llamadas.length - 1]
    if (llamada === undefined) return undefined
    return { path: llamada[0] as string,options: llamada[1] }
  }

  it('requests documents using URL filters and pagination', async () => {
    await montar('/documents?status=completed&scope=organization&page=2&size=20')

    expect(llamadaAlListado()?.options).toEqual({
      params: {
        query: {
          page: 2,
          size: 20,
          status: 'completed',
          scope: 'organization',
        },
      },
    })
  })

  it('renders rows with document name, status, and page count', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).toContain('sample-contract.pdf')
    expect(wrapper.text()).toContain('Completed')
    expect(wrapper.text()).toContain('42')
    // The status badge of the row reads the `status` field of the API.
    expect(wrapper.findAll('td')[0]?.text()).toBe('Completed')
  })

  it('does not offer analysis for a document whose PDF is not archived', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermisos(permissionsEfectivos)
      if (path === '/api/v1/templates/filter-options') return envelopeOpcionesTemplate()
      if (path === '/api/v1/documents') return envelopeListado([{ ...DOCUMENT, has_file: false }])
      return envelopeError('Unstubbed API route', 'unknown_error', 500)
    })

    const wrapper = await montar()

    expect(wrapper.findAll('a').some((link) => link.text().includes('Extract / reanalyze'))).toBe(false)
    expect(wrapper.text()).toContain('Archive the PDF before analysis')
  })

  it('links each row to its document details', async () => {
    const wrapper = await montar()

    const enlace = wrapper.find(`a[href="/documents/${DOCUMENT.document_id}"]`)
    expect(enlace.exists()).toBe(true)
  })

  it('View findings opens the pentest using the document_id query parameter', async () => {
    const wrapper = await montar()

    const enlace = wrapper.find(`a[href="/risks?document_id=${DOCUMENT.document_id}"]`)
    expect(enlace.exists()).toBe(true)
  })

  it('writes filter changes to the URL and reloads the list', async () => {
    const wrapper = await montar()

    await wrapper.find('#filter-status').setValue('error')
    await flushPromises()

    expect(router.currentRoute.value.query['status']).toBe('error')
    expect(llamadaAlListado()?.options).toEqual({
      params: {
        query: {
          page: 1,
          size: 20,
          status: 'error',
          scope: 'organization',
        },
      },
    })
  })

  it('writes the template filter to the URL and requests it from the API', async () => {
    const wrapper = await montar()

    await wrapper.find('#filter-template').setValue(TEMPLATE_OPTION.template_id)
    await flushPromises()

    expect(router.currentRoute.value.query['template']).toBe(
      '9f0c0000-0000-0000-0000-000000000000',
    )
    expect(llamadaAlListado()?.options).toEqual({
      params: {
        query: {
          page: 1,
          size: 20,
          status: 'todos',
          scope: 'organization',
          template_id: '9f0c0000-0000-0000-0000-000000000000',
        },
      },
    })
  })

  it('shows the template name and version instead of its UUID', async () => {
    const wrapper = await montar()

    expect(wrapper.find('#filter-template').text()).toContain('Vulnerability findings · v1')
    expect(wrapper.find('#filter-template').text()).not.toContain(TEMPLATE_OPTION.template_id)
    expect(wrapper.text()).not.toContain('No analyses are associated')
  })

  it('opens the signed PDF in an in-app preview dialog', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermisos(permissionsEfectivos)
      if (path === '/api/v1/templates/filter-options') return envelopeOpcionesTemplate()
      if (path === '/api/v1/documents') return envelopeListado([DOCUMENT])
      if (path === '/api/v1/documents/{document_id}/download') {
        return {
          data: { data: { signed_url: 'https://storage.example/report.pdf?download=report.pdf' } },
          error: undefined,
          response: new Response(null, { status: 200 }),
        }
      }
      return envelopeError('Unstubbed API route', 'unknown_error', 500)
    })

    const wrapper = await montar()
    await wrapper.get('button').trigger('click')
    await flushPromises()

    const preview = wrapper.get('iframe')
    expect(preview.attributes('src')).toBe('https://storage.example/report.pdf')
    expect(preview.attributes('title')).toContain('sample-contract.pdf')
  })

  it('ignores a template filter that is not a UUID', async () => {
    await montar('/documents?template=12')

    expect(router.currentRoute.value.query['template']).toBe('12')
    expect(llamadaAlListado()?.options).toEqual({
      params: {
        query: {
          page: 1,
          size: 20,
          status: 'todos',
          scope: 'organization',
        },
      },
    })
  })

  it('offers organization scope only when the user has permission', async () => {
    const wrapper = await montar()

    const options = wrapper
      .find('#filter-scope')
      .findAll('option')
      .map((opcion) => opcion.text())

    expect(options).not.toContain('Organization')
  })

  it('offers organization scope when the user has permission', async () => {
    permissionsEfectivos = ['analyses.view_all']

    const wrapper = await montar()

    const options = wrapper
      .find('#filter-scope')
      .findAll('option')
      .map((opcion) => opcion.text())

    expect(options).toContain('Organization')
  })

  it('shows an empty state instead of an error when there are no documents', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermisos(permissionsEfectivos)
      if (path === '/api/v1/templates/filter-options') return envelopeOpcionesTemplate()
      if (path === '/api/v1/documents') return envelopeListado([])
      return envelopeError('Unstubbed API route', 'unknown_error', 500)
    })

    const wrapper = await montar()

    expect(wrapper.text()).toContain('No documents yet')
    expect(wrapper.text()).toContain('Analyzing documents requires the documents.analyze permission.')
    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(false)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('offers the analysis action when the permission is granted', async () => {
    permissionsEfectivos = ['documents.analyze']

    const wrapper = await montar()

    expect(wrapper.find('a[href="/documents/new"]').text()).toContain('Upload report')
    expect(wrapper.text()).not.toContain('Analyzing documents requires the documents.analyze permission.')
  })

  it('shows an empty list rather than an error beyond the last page', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermisos(permissionsEfectivos)
      if (path === '/api/v1/templates/filter-options') return envelopeOpcionesTemplate()
      if (path === '/api/v1/documents') {
        return envelopeListado([], {
          page: 5,
          total: 47,
          totalPages: 3,
          hasNext: false,
          hasPrevious: true,
        })
      }
      return envelopeError('Unstubbed API route', 'unknown_error', 500)
    })

    const wrapper = await montar('/documents?page=5')

    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('No documents on this page')
  })

  it('uses API metadata for pagination', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermisos(permissionsEfectivos)
      if (path === '/api/v1/documents') {
        return envelopeListado([DOCUMENT], {
          page: 1,
          total: 47,
          totalPages: 3,
          hasNext: true,
          hasPrevious: false,
        })
      }
      return envelopeError('Unstubbed API route', 'unknown_error', 500)
    })

    const wrapper = await montar()

    expect(wrapper.text()).toContain('Page 1 of 3')
    expect(wrapper.text()).toContain('47')

    await wrapper.find('#next-page').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query['page']).toBe('2')
  })

  it('displays API errors in the view', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermisos(permissionsEfectivos)
      if (path === '/api/v1/documents') {
         return envelopeError('The documents.view permission is required', 'prohibido', 403)
      }
      return envelopeError('Unstubbed API route', 'unknown_error', 500)
    })

    const wrapper = await montar()

    expect(wrapper.text()).toContain('The documents.view permission is required')
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })

  it('offers document upload when the user can analyze', async () => {
    permissionsEfectivos = ['documents.analyze']

    const wrapper = await montar()

    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(true)
  })

  it('does not offer document upload without analysis permission', async () => {
    const wrapper = await montar()

    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(false)
  })

  it('does not display the bucket path in the list', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).not.toContain('organizations/c41a')
    expect(wrapper.text()).not.toContain('storage_path')
  })
})
