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

  /** Open the raw JSON, which is where the schema text lives. */
  async function openAdvanced(wrapper: Awaited<ReturnType<typeof mountView>>) {
    await wrapper.find('#mode-advanced').trigger('click')
    await flushPromises()
  }

  it('requests a name, instruction, and schema on creation', async () => {
    const wrapper = await mountView('/templates/new')
    await openAdvanced(wrapper)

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

    // The schema cannot be represented as rows, so the JSON is shown.
    expect(wrapper.find('#schema').element).toHaveProperty(
      'value',
      JSON.stringify({ type: 'object', properties: { code: { type: 'string' } } }, null, 2),
    )
    expect(wrapper.find('#instruction').element).toHaveProperty(
      'value',
      'Instruction from the latest inactive version.',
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
    await openAdvanced(wrapper)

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
    await openAdvanced(wrapper)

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
    await openAdvanced(wrapper)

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

  describe('the guided form', () => {
    it('is the default mode and shows the empty state of the field list', async () => {
      const wrapper = await mountView('/templates/new')

      expect(wrapper.find('#schema').exists()).toBe(false)
      expect(wrapper.find('#mode-guided').attributes('aria-pressed')).toBe('true')
      expect(wrapper.text()).toContain('No fields yet')
      expect(wrapper.find('#add-first-field').exists()).toBe(true)
    })

    it('sends the schema generated from the rows', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#name').setValue('Credit risk v1')
      await wrapper.find('#instruction').setValue('Extract the risk fields.')
      await wrapper.find('#add-first-field').trigger('click')
      await wrapper.find('#field-key-0').setValue('amount')
      await wrapper.find('#field-type-0').setValue('number')
      await wrapper.find('#field-description-0').setValue('Amount of the operation')
      await wrapper.find('#field-required-0').setValue(true)

      await wrapper.find('#add-field').trigger('click')
      await wrapper.find('#field-key-1').setValue('holder_name')
      await wrapper.find('#field-type-1').setValue('text')

      await wrapper.find('#save-template').trigger('click')
      await flushPromises()

      expect(apiClient.POST).toHaveBeenCalledWith('/api/v1/templates', {
        body: {
          name: 'Credit risk v1',
          instruction: 'Extract the risk fields.',
          schema: {
            type: 'object',
            properties: {
              amount: { type: 'number', description: 'Amount of the operation' },
              holder_name: { type: ['string', 'null'] },
            },
            required: ['amount'],
            additionalProperties: false,
          },
        },
      })
    })

    it('shows the label the reader will see next to the field name', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#add-first-field').trigger('click')
      await wrapper.find('#field-key-0').setValue('holder_name')

      expect(wrapper.find('#field-key-0-help').text()).toBe(
        'Shown to the reader as: Holder name',
      )
    })

    it('offers the five types the guided form supports', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#add-first-field').trigger('click')

      const options = wrapper.find('#field-type-0').findAll('option')
      expect(options.map((option) => option.text())).toEqual([
        'Text',
        'Number',
        'Whole number',
        'Yes/no',
        'List of text',
      ])
    })

    it('regenerates the JSON when a row is edited', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#add-first-field').trigger('click')
      await wrapper.find('#field-key-0').setValue('clauses')
      await wrapper.find('#field-type-0').setValue('text_list')

      await openAdvanced(wrapper)

      expect(JSON.parse((wrapper.find('#schema').element as HTMLTextAreaElement).value)).toEqual({
        type: 'object',
        properties: { clauses: { type: ['array', 'null'], items: { type: 'string' } } },
        required: [],
        additionalProperties: false,
      })
    })

    it('removes a row', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#add-first-field').trigger('click')
      await wrapper.find('#field-key-0').setValue('amount')
      await wrapper.find('#add-field').trigger('click')
      await wrapper.find('#field-key-1').setValue('holder_name')
      await wrapper.find('#remove-field-0').trigger('click')

      expect(wrapper.find('#field-key-0').element).toHaveProperty('value', 'holder_name')
      await openAdvanced(wrapper)
      expect(JSON.parse((wrapper.find('#schema').element as HTMLTextAreaElement).value)).toEqual({
        type: 'object',
        properties: { holder_name: { type: ['string', 'null'] } },
        required: [],
        additionalProperties: false,
      })
    })

    it('shows the error of a row on its field and does not call the API', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#name').setValue('Credit risk v1')
      await wrapper.find('#instruction').setValue('Extract the risk fields.')
      await wrapper.find('#add-first-field').trigger('click')
      await wrapper.find('#add-field').trigger('click')
      await wrapper.find('#field-key-1').setValue('Holder Name')
      await wrapper.find('#save-template').trigger('click')
      await flushPromises()

      expect(apiClient.POST).not.toHaveBeenCalled()
      // The first row has no name; the second one is not snake_case.
      expect(wrapper.find('#field-key-0-error').text()).toBe('Enter a field name.')
      expect(wrapper.find('#field-key-1-error').text()).toContain('lowercase letters')
      expect(wrapper.find('#field-key-1').attributes('aria-invalid')).toBe('true')
    })

    it('marks the row that repeats a field name', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#name').setValue('Credit risk v1')
      await wrapper.find('#instruction').setValue('Extract the risk fields.')
      await wrapper.find('#add-first-field').trigger('click')
      await wrapper.find('#field-key-0').setValue('amount')
      await wrapper.find('#add-field').trigger('click')
      await wrapper.find('#field-key-1').setValue('amount')
      await wrapper.find('#save-template').trigger('click')
      await flushPromises()

      expect(apiClient.POST).not.toHaveBeenCalled()
      expect(wrapper.find('#field-key-0-error').exists()).toBe(false)
      expect(wrapper.find('#field-key-1-error').text()).toContain('already used')
    })

    it('refuses a field name that every finding already carries', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#name').setValue('Credit risk v1')
      await wrapper.find('#instruction').setValue('Extract the risk fields.')
      await wrapper.find('#add-first-field').trigger('click')
      await wrapper.find('#field-key-0').setValue('title')
      await wrapper.find('#save-template').trigger('click')
      await flushPromises()

      expect(apiClient.POST).not.toHaveBeenCalled()
      expect(wrapper.find('#field-key-0-error').text()).toContain('already carries `title`')
      expect(wrapper.find('#field-key-0').attributes('aria-invalid')).toBe('true')
    })

    it('reports the field limit on the list instead of adding a row', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#add-first-field').trigger('click')
      for (let index = 1; index < 30; index += 1) {
        await wrapper.find('#add-field').trigger('click')
      }
      expect(wrapper.findAll('li')).toHaveLength(30)

      await wrapper.find('#add-field').trigger('click')

      expect(wrapper.findAll('li')).toHaveLength(30)
      expect(wrapper.find('#fields-error').text()).toContain('at most 30 fields')
    })

    it('shows the limit of the name on its field', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#name').setValue('a'.repeat(121))
      await wrapper.find('#instruction').setValue('Extract the risk fields.')
      await wrapper.find('#save-template').trigger('click')
      await flushPromises()

      expect(apiClient.POST).not.toHaveBeenCalled()
      expect(wrapper.find('#name-error').text()).toContain('120 characters')
    })

    it('shows the limit of the instruction on its field', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#name').setValue('Credit risk v1')
      await wrapper.find('#instruction').setValue('b'.repeat(4001))
      await wrapper.find('#save-template').trigger('click')
      await flushPromises()

      expect(apiClient.POST).not.toHaveBeenCalled()
      expect(wrapper.find('#instruction-error').text()).toContain('4000 characters')
    })

    it('shows a backend schema error on the field list', async () => {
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
      await wrapper.find('#save-template').trigger('click')
      await flushPromises()

      expect(wrapper.find('#fields-error').text()).toContain('oneOf')
    })
  })

  describe('switching between the two modes', () => {
    it('keeps the generated JSON when the advanced mode opens', async () => {
      const wrapper = await mountView('/templates/new')

      await wrapper.find('#add-first-field').trigger('click')
      await wrapper.find('#field-key-0').setValue('amount')
      await openAdvanced(wrapper)

      expect(wrapper.find('#schema').element).toHaveProperty(
        'value',
        '{\n  "type": "object",\n  "properties": {\n    "amount": {\n      "type": [\n        "string",\n        "null"\n      ]\n    }\n  },\n  "required": [],\n  "additionalProperties": false\n}',
      )
    })

    it('parses the JSON back into rows', async () => {
      const wrapper = await mountView('/templates/new')
      await openAdvanced(wrapper)

      await wrapper.find('#schema').setValue(
        JSON.stringify({
          type: 'object',
          properties: { holder_name: { type: 'string', description: 'Who holds the risk' } },
          required: ['holder_name'],
          additionalProperties: false,
        }),
      )
      await wrapper.find('#mode-guided').trigger('click')
      await flushPromises()

      expect(wrapper.find('#schema').exists()).toBe(false)
      expect(wrapper.find('#field-key-0').element).toHaveProperty('value', 'holder_name')
      expect(wrapper.find('#field-type-0').element).toHaveProperty('value', 'text')
      expect(wrapper.find('#field-description-0').element).toHaveProperty(
        'value',
        'Who holds the risk',
      )
      expect((wrapper.find('#field-required-0').element as HTMLInputElement).checked).toBe(true)
    })

    it('does not switch when the JSON cannot be read as rows', async () => {
      const wrapper = await mountView('/templates/new')
      await openAdvanced(wrapper)

      await wrapper.find('#schema').setValue(
        '{"type":"object","properties":{"amount":{"type":"number","enum":[1]}}}',
      )
      await wrapper.find('#mode-guided').trigger('click')
      await flushPromises()

      // The advanced mode stays open and the reason is on the schema field.
      expect(wrapper.find('#schema').exists()).toBe(true)
      expect(wrapper.find('#schema-error').text()).toContain('enum')
    })

    it('keeps the JSON that was written in advanced mode until a row is edited', async () => {
      const wrapper = await mountView('/templates/new')
      await openAdvanced(wrapper)

      const written = '{"type":"object","properties":{"amount":{"type":["number","null"]}},"required":[],"additionalProperties":false}'
      await wrapper.find('#schema').setValue(written)
      await wrapper.find('#mode-guided').trigger('click')
      await flushPromises()
      await openAdvanced(wrapper)

      expect(wrapper.find('#schema').element).toHaveProperty('value', written)
    })
  })
})
