import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

/**
 * Template editor (HU-11).
 *
 * The API client is mocked to respond by path; no network requests are made.
 */
const apiClient = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), PUT: vi.fn() }))

vi.mock('@/api/client', () => {
  class ApiError extends Error {
    readonly status: number
    readonly code: string
    readonly detail: string

    constructor(status: number, code: string, detail: string) {
      super(detail)
      this.name = 'ApiError'
      this.status = status
      this.code = code
      this.detail = detail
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

import TemplateEditorView from '@/views/TemplateEditorView.vue'

const TEMPLATE_ID = '9f0c0000-0000-0000-0000-000000000000'

const SCHEMA = {
  type: 'object',
  properties: { amount: { type: ['number', 'null'] } },
  required: [],
  additionalProperties: false,
}

const ACTIVE_VERSION = {
  version: 2,
  active: true,
  instruction: 'Extract the risk fields from the document.',
  schema: SCHEMA,
  created_at: '2026-11-29T10:00:00Z',
  analyses: 3,
}

const PREVIOUS_VERSION = {
  version: 1,
  active: false,
  instruction: 'The first version instruction.',
  schema: SCHEMA,
  created_at: '2026-11-28T10:00:00Z',
  analyses: 7,
}

const DETAIL = {
  template_id: TEMPLATE_ID,
  name: 'Credit risk v1',
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  is_system: false,
  version: 2,
  instruction: ACTIVE_VERSION.instruction,
  schema: SCHEMA,
  versions: [ACTIVE_VERSION, PREVIOUS_VERSION],
}

const INACTIVE_DETAIL = {
  template_id: TEMPLATE_ID,
  name: 'Credit risk v1',
  version: 3,
  active: false,
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  is_system: false,
  versions: [
    {
      ...ACTIVE_VERSION,
      version: 3,
      active: false,
      instruction: 'Instruction from the latest inactive version.',
      schema: { type: 'object', properties: { code: { type: 'string' } } },
    },
    PREVIOUS_VERSION,
  ],
}

/** API response with its envelope. */
function envelope(resource: unknown): unknown {
  return {
    data: {
      success: true,
      message: 'Template retrieved',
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

describe('TemplateEditorView', () => {
  let router: Router

  beforeEach(() => {
    apiClient.GET.mockReset()
    apiClient.POST.mockReset()
    apiClient.PUT.mockReset()
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/templates/{template_id}') return envelope(DETAIL)
      return envelopeError('Unstubbed route', 'unknown', 500)
    })
    apiClient.POST.mockResolvedValue(envelope(DETAIL) as never)
    apiClient.PUT.mockResolvedValue(envelope(DETAIL) as never)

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

  async function mountView(path: string) {
    setActivePinia(createPinia())
    await router.push(path)
    await router.isReady()
    const wrapper = mount(TemplateEditorView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  it('requests a name, instruction, and schema on creation', async () => {
    const wrapper = await mountView('/templates/new')

    await wrapper.find('#name').setValue('Credit risk v1')
    await wrapper.find('#instruction').setValue('Extract the risk fields.')
    await wrapper.find('#schema').setValue('{"type":"object","properties":{}}')
    await wrapper.find('#save-template').trigger('click')
    await flushPromises()

    expect(apiClient.POST).toHaveBeenCalledWith('/api/v1/templates', {
      body: {
        name: 'Credit risk v1',
        instruction: 'Extract the risk fields.',
        schema: { type: 'object', properties: {} },
      },
    })
  })

  it('does not send the name when editing', async () => {
    const wrapper = await mountView(`/templates/${TEMPLATE_ID}`)

    await wrapper.find('#instruction').setValue('Another instruction.')
    await wrapper.find('#save-template').trigger('click')
    await flushPromises()

    expect(apiClient.PUT).toHaveBeenCalledWith('/api/v1/templates/{template_id}', {
      params: { path: { template_id: TEMPLATE_ID } },
      body: {
        instruction: 'Another instruction.',
        schema: SCHEMA,
      },
    })
    // The name identifies the template and cannot be changed (S2).
    expect(vi.mocked(apiClient.PUT).mock.calls[0]?.[1]).not.toHaveProperty('body.name')
  })

  it('shows the latest version instruction and schema even when inactive', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/templates/{template_id}') return envelope(INACTIVE_DETAIL)
      return envelopeError('Unstubbed route', 'unknown', 500)
    })

    const wrapper = await mountView(`/templates/${TEMPLATE_ID}`)

    expect(wrapper.find('#instruction').element).toHaveProperty(
      'value',
      'Instruction from the latest inactive version.',
    )
    expect(wrapper.find('#schema').element).toHaveProperty(
      'value',
      JSON.stringify({ type: 'object', properties: { code: { type: 'string' } } }, null, 2),
    )
    expect(wrapper.text()).toContain('No active version')
  })

  it('shows the name as read-only text when editing', async () => {
    const wrapper = await mountView(`/templates/${TEMPLATE_ID}`)

    expect(wrapper.find('#name').exists()).toBe(false)
    expect(wrapper.text()).toContain('Credit risk v1')
  })

  it('does not call the API for invalid JSON and shows a field error', async () => {
    const wrapper = await mountView('/templates/new')

    await wrapper.find('#name').setValue('Credit risk v1')
    await wrapper.find('#instruction').setValue('Extract the risk fields.')
    await wrapper.find('#schema').setValue('{this is not json')
    await wrapper.find('#save-template').trigger('click')
    await flushPromises()

    expect(apiClient.POST).not.toHaveBeenCalled()
    const error = wrapper.find('#schema-error')
    expect(error.exists()).toBe(true)
    expect(error.attributes('role')).toBe('alert')
    expect(wrapper.find('#schema').attributes('aria-invalid')).toBe('true')
  })

  it('shows a backend 422 on the schema field', async () => {
    apiClient.POST.mockResolvedValue(
      envelopeError(
        'The schema uses oneOf, which the model does not support',
        'invalid_template_schema',
        422,
      ) as never,
    )

    const wrapper = await mountView('/templates/new')

    await wrapper.find('#name').setValue('Credit risk v1')
    await wrapper.find('#instruction').setValue('Extract the risk fields.')
    await wrapper.find('#schema').setValue('{"type":"object"}')
    await wrapper.find('#save-template').trigger('click')
    await flushPromises()

    const error = wrapper.find('#schema-error')
    expect(error.exists()).toBe(true)
    expect(error.text()).toContain('oneOf')
  })

  it('shows errors unrelated to the schema in the view notice', async () => {
    apiClient.POST.mockResolvedValue(
      envelopeError('The organization does not have permission to edit', 'forbidden', 403) as never,
    )

    const wrapper = await mountView('/templates/new')

    await wrapper.find('#name').setValue('Credit risk v1')
    await wrapper.find('#instruction').setValue('Extract the risk fields.')
    await wrapper.find('#schema').setValue('{"type":"object"}')
    await wrapper.find('#save-template').trigger('click')
    await flushPromises()

    expect(wrapper.find('#schema-error').exists()).toBe(false)
    expect(wrapper.text()).toContain('The organization does not have permission to edit')
  })

  it('keeps the previous version in history', async () => {
    const wrapper = await mountView(`/templates/${TEMPLATE_ID}`)

    expect(wrapper.text()).toContain('Version 2')
    expect(wrapper.text()).toContain('Version 1')
    // Number of analyses that used each version.
    expect(wrapper.text()).toContain('3 analyses')
    expect(wrapper.text()).toContain('7 analyses')
  })

  it('activates a version through its endpoint', async () => {
    const wrapper = await mountView(`/templates/${TEMPLATE_ID}`)

    await wrapper.find('#activate-version-1').trigger('click')
    await flushPromises()

    expect(apiClient.PUT).toHaveBeenCalledWith(
      '/api/v1/templates/{template_id}/versions/{version}/activate',
      {
        params: { path: { template_id: TEMPLATE_ID, version: 1 } },
      },
    )
  })

  it('asks for confirmation before deactivating a version', async () => {
    const wrapper = await mountView(`/templates/${TEMPLATE_ID}`)

    await wrapper.find('#deactivate-version-2').trigger('click')
    await flushPromises()

    // Nothing is deactivated without confirmation.
    expect(apiClient.PUT).not.toHaveBeenCalled()
    expect(wrapper.find('#confirm-deactivate').exists()).toBe(true)

    await wrapper.find('#confirm-deactivate').trigger('click')
    await flushPromises()

    expect(apiClient.PUT).toHaveBeenCalledWith(
      '/api/v1/templates/{template_id}/versions/{version}/deactivate',
      {
        params: { path: { template_id: TEMPLATE_ID, version: 2 } },
      },
    )
  })
})
