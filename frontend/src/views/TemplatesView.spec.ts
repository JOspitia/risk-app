import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

/**
 * Template list (HU-11).
 *
 * The API client is mocked to respond by path; no network requests are made.
 * The in-memory router still verifies navigation to the correct path.
 */
const apiClient = vi.hoisted(() => ({ GET: vi.fn() }))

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
        first?.detail ?? envelope?.message ?? `The API returned status ${status}`
      return new ApiError(status, first?.code ?? 'unexpected_error', detail)
    },
  }
})

import TemplatesView from '@/views/TemplatesView.vue'

const TEMPLATE = {
  template_id: '9f0c0000-0000-0000-0000-000000000000',
  name: 'Credit risk v1',
  version: 2,
  active: true,
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  is_system: false,
  instruction: 'Extract the risk fields.',
  schema: { type: 'object', properties: {} },
}

const SYSTEM_TEMPLATE = {
  template_id: '1a2b0000-0000-0000-0000-000000000000',
  name: 'Generic v1',
  version: 1,
  active: true,
  organization_id: null,
  is_system: true,
  instruction: 'Extract the risk fields.',
  schema: { type: 'object', properties: {} },
}

/** API response with its envelope. */
function envelope(resource: unknown): unknown {
  return {
    data: {
      success: true,
      message: 'Templates retrieved',
      data: resource,
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

/** API error response. */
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
  return envelope({ permissions: permissions })
}

describe('TemplatesView', () => {
  let router: Router
  /** Effective session permissions, determined by the backend. */
  let effectivePermissions: string[]
  /** Templates returned by the API. */
  let templates: unknown[]

  beforeEach(() => {
    effectivePermissions = ['templates.view']
    templates = [TEMPLATE, SYSTEM_TEMPLATE]
    apiClient.GET.mockReset()
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      if (path === '/api/v1/templates') return envelope(templates)
      return envelopeError('Unstubbed route', 'unknown', 500)
    })

    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/templates', name: 'templates', component: { template: '<div />' } },
        {
          path: '/templates/:id',
          name: 'edit-template',
          component: { template: '<div />' },
        },
      ],
    })
  })

  async function mountView() {
    setActivePinia(createPinia())
    await router.push('/templates')
    await router.isReady()
    const wrapper = mount(TemplatesView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  it('lists templates with their version and status', async () => {
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Credit risk v1')
    expect(wrapper.text()).toContain('Generic v1')
    expect(wrapper.text()).toContain('2')
    expect(wrapper.text()).toContain('Active')
  })

  it('distinguishes the system template from the organization template', async () => {
    const wrapper = await mountView()

    // The system template has a label; the organization template does not.
    expect(wrapper.text()).toContain('System')
    const systemTemplateRow = wrapper
      .findAll('tr')
      .find((row) => row.text().includes('Generic v1'))
    expect(systemTemplateRow?.text()).toContain('System')

    const organizationTemplateRow = wrapper
      .findAll('tr')
      .find((row) => row.text().includes('Credit risk v1'))
    expect(organizationTemplateRow?.text()).not.toContain('System')
  })

  it('does not offer editing for system templates', async () => {
    effectivePermissions = ['templates.view', 'templates.edit']

    const wrapper = await mountView()

    expect(wrapper.find(`a[href="/templates/${TEMPLATE.template_id}"]`).exists()).toBe(true)
    expect(wrapper.find(`a[href="/templates/${SYSTEM_TEMPLATE.template_id}"]`).exists()).toBe(
      false,
    )
  })

  it('does not offer editing without the edit permission', async () => {
    const wrapper = await mountView()

    expect(wrapper.find(`a[href="/templates/${TEMPLATE.template_id}"]`).exists()).toBe(false)
  })

  it('navigates to the editor from the create button', async () => {
    effectivePermissions = ['templates.view', 'templates.edit']

    const wrapper = await mountView()

    const createLink = wrapper.find('a[href="/templates/new"]')
    expect(createLink.exists()).toBe(true)
    expect(createLink.text()).toContain('Create template')
  })

  it('shows an empty state rather than an error when there are no templates', async () => {
    templates = []

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('No templates yet')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('displays API errors in the view', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/permissions') return envelopePermissions(effectivePermissions)
      return envelopeError('Could not retrieve the template list', 'unexpected_error', 500)
    })

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Could not retrieve the template list')
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })
})
