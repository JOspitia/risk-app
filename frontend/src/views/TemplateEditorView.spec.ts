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
      return new ApiError(status, first?.code ?? 'error_desconocido', detail)
    },
  }
})

import TemplateEditorView from '@/views/TemplateEditorView.vue'

const ID_PLANTILLA = '9f0c0000-0000-0000-0000-000000000000'

const ESQUEMA = {
  type: 'object',
  properties: { amount: { type: ['number', 'null'] } },
  required: [],
  additionalProperties: false,
}

const VERSION_ACTIVA = {
  version: 2,
  active: true,
  instruction: 'Extract the risk fields from the document.',
  schema: ESQUEMA,
  created_at: '2026-11-29T10:00:00Z',
  analisis: 3,
}

const VERSION_ANTERIOR = {
  version: 1,
  active: false,
  instruction: 'The first version instruction.',
  schema: ESQUEMA,
  created_at: '2026-11-28T10:00:00Z',
  analisis: 7,
}

const DETALLE = {
  template_id: ID_PLANTILLA,
  name: 'Credit risk v1',
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  is_system: false,
  version: 2,
  instruction: VERSION_ACTIVA.instruction,
  schema: ESQUEMA,
  versiones: [VERSION_ACTIVA, VERSION_ANTERIOR],
}

const DETALLE_INACTIVA = {
  template_id: ID_PLANTILLA,
  name: 'Credit risk v1',
  version: 3,
  active: false,
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  is_system: false,
  versiones: [
    {
      ...VERSION_ACTIVA,
      version: 3,
      active: false,
       instruction: 'Instruction from the latest inactive version.',
      schema: { type: 'object', properties: { code: { type: 'string' } } },
    },
    VERSION_ANTERIOR,
  ],
}

/** API response with its envelope. */
function envelope(recurso: unknown): unknown {
  return {
    data: {
      success: true,
      message: 'Template retrieved',
      data: recurso,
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
      if (path === '/api/v1/templates/{template_id}') return envelope(DETALLE)
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })
    apiClient.POST.mockResolvedValue(envelope(DETALLE) as never)
    apiClient.PUT.mockResolvedValue(envelope(DETALLE) as never)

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

  async function montar(path: string) {
    setActivePinia(createPinia())
    await router.push(path)
    await router.isReady()
    const wrapper = mount(TemplateEditorView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  it('requests a name, instruction, and schema on creation', async () => {
    const wrapper = await montar('/templates/nueva')

    await wrapper.find('#nombre').setValue('Credit risk v1')
    await wrapper.find('#instruccion').setValue('Extract the risk fields.')
    await wrapper.find('#esquema').setValue('{"type":"object","properties":{}}')
    await wrapper.find('#guardar-plantilla').trigger('click')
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
    const wrapper = await montar(`/templates/${ID_PLANTILLA}`)

    await wrapper.find('#instruccion').setValue('Another instruction.')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    expect(apiClient.PUT).toHaveBeenCalledWith('/api/v1/templates/{template_id}', {
      params: { path: { template_id: ID_PLANTILLA } },
      body: {
        instruction: 'Another instruction.',
        schema: ESQUEMA,
      },
    })
    // The name identifies the template and cannot be changed (S2).
    expect(vi.mocked(apiClient.PUT).mock.calls[0]?.[1]).not.toHaveProperty('body.nombre')
  })

  it('shows the latest version instruction and schema even when inactive', async () => {
    apiClient.GET.mockImplementation((path: string) => {
      if (path === '/api/v1/templates/{template_id}') return envelope(DETALLE_INACTIVA)
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar(`/templates/${ID_PLANTILLA}`)

    expect(wrapper.find('#instruccion').element).toHaveProperty(
      'value',
      'Instruction from the latest inactive version.',
    )
    expect(wrapper.find('#esquema').element).toHaveProperty(
      'value',
      JSON.stringify({ type: 'object', properties: { code: { type: 'string' } } }, null, 2),
    )
    expect(wrapper.text()).toContain('No active version')
  })

  it('shows the name as read-only text when editing', async () => {
    const wrapper = await montar(`/templates/${ID_PLANTILLA}`)

    expect(wrapper.find('#nombre').exists()).toBe(false)
    expect(wrapper.text()).toContain('Credit risk v1')
  })

  it('does not call the API for invalid JSON and shows a field error', async () => {
    const wrapper = await montar('/templates/nueva')

    await wrapper.find('#nombre').setValue('Credit risk v1')
    await wrapper.find('#instruccion').setValue('Extract the risk fields.')
    await wrapper.find('#esquema').setValue('{esto no es json')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    expect(apiClient.POST).not.toHaveBeenCalled()
    const error = wrapper.find('#esquema-error')
    expect(error.exists()).toBe(true)
    expect(error.attributes('role')).toBe('alert')
    expect(wrapper.find('#esquema').attributes('aria-invalid')).toBe('true')
  })

  it('shows a backend 422 on the schema field', async () => {
    apiClient.POST.mockResolvedValue(
      envelopeError(
        'The schema uses oneOf, which the model does not support',
        'esquema_plantilla_invalido',
        422,
      ) as never,
    )

    const wrapper = await montar('/templates/nueva')

    await wrapper.find('#nombre').setValue('Credit risk v1')
    await wrapper.find('#instruccion').setValue('Extract the risk fields.')
    await wrapper.find('#esquema').setValue('{"type":"object"}')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    const error = wrapper.find('#esquema-error')
    expect(error.exists()).toBe(true)
    expect(error.text()).toContain('oneOf')
  })

  it('shows errors unrelated to the schema in the view notice', async () => {
    apiClient.POST.mockResolvedValue(
      envelopeError('The organization does not have permission to edit', 'prohibido', 403) as never,
    )

    const wrapper = await montar('/templates/nueva')

    await wrapper.find('#nombre').setValue('Credit risk v1')
    await wrapper.find('#instruccion').setValue('Extract the risk fields.')
    await wrapper.find('#esquema').setValue('{"type":"object"}')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    expect(wrapper.find('#esquema-error').exists()).toBe(false)
    expect(wrapper.text()).toContain('The organization does not have permission to edit')
  })

  it('keeps the previous version in history', async () => {
    const wrapper = await montar(`/templates/${ID_PLANTILLA}`)

    expect(wrapper.text()).toContain('Version 2')
    expect(wrapper.text()).toContain('Version 1')
    // Number of analyses that used each version.
    expect(wrapper.text()).toContain('3 analyses')
    expect(wrapper.text()).toContain('7 analyses')
  })

  it('activates a version through its endpoint', async () => {
    const wrapper = await montar(`/templates/${ID_PLANTILLA}`)

    await wrapper.find('#activar-version-1').trigger('click')
    await flushPromises()

    expect(apiClient.PUT).toHaveBeenCalledWith(
      '/api/v1/templates/{template_id}/versions/{version}/activate',
      {
      params: { path: { template_id: ID_PLANTILLA, version: 1 } },
      },
    )
  })

  it('asks for confirmation before deactivating a version', async () => {
    const wrapper = await montar(`/templates/${ID_PLANTILLA}`)

    await wrapper.find('#desactivar-version-2').trigger('click')
    await flushPromises()

    // Nada se desactiva sin confirmar.
    expect(apiClient.PUT).not.toHaveBeenCalled()
    expect(wrapper.find('#confirmar-desactivar').exists()).toBe(true)

    await wrapper.find('#confirmar-desactivar').trigger('click')
    await flushPromises()

    expect(apiClient.PUT).toHaveBeenCalledWith(
      '/api/v1/templates/{template_id}/versions/{version}/deactivate',
      {
        params: { path: { template_id: ID_PLANTILLA, version: 2 } },
      },
    )
  })
})
