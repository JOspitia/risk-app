import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * Template service (HU-11).
 *
 * Verify the guarantees the service provides to the view:
 *
 * 1. Each call uses the correct path and request body.
 * 2. **API responses are validated at the boundary**: an unexpected shape
 *    does not break the view; it returns the default value.
 * 3. API errors propagate as `ApiError`.
 */
const apiClient = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  PUT: vi.fn(),
}))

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
      return new ApiError(status, first?.code ?? 'unknown_error', detail)
    },
  }
})

import { ApiError } from '@/api/client'
import {
  activateTemplateVersion,
  createTemplate,
  deactivateTemplateVersion,
  updateTemplate,
  listTemplates,
  listTemplateFilterOptions,
  getTemplate,
} from '@/services/templates'

const TEMPLATE = {
  template_id: '9f0c0000-0000-0000-0000-000000000000',
  name: 'Credit risk v1',
  version: 2,
  active: true,
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  isSystemTemplate: false,
  instruction: 'Extract the risk fields from the document.',
  schema: { type: 'object', properties: {} },
}

const SYSTEM_TEMPLATE = {
  template_id: '1a2b0000-0000-0000-0000-000000000000',
  name: 'Generic v1',
  version: 1,
  active: true,
  organization_id: null,
  isSystemTemplate: true,
  instruction: 'Extract the risk fields from the document.',
  schema: { type: 'object', properties: {} },
}

const VERSION = {
  version: 2,
  active: true,
  instruction: 'Extract the risk fields from the document.',
  schema: { type: 'object', properties: {} },
  created_at: '2026-11-29T10:00:00Z',
  analyses: 3,
}

const DETAIL = {
  template_id: TEMPLATE.template_id,
  name: TEMPLATE.name,
  organization_id: TEMPLATE.organization_id,
  isSystemTemplate: false,
  active_version: 2,
  instruction: VERSION.instruction,
  schema: VERSION.schema,
  versions: [VERSION],
}

const DETAIL_WITHOUT_ACTIVE_VERSION = {
  template_id: TEMPLATE.template_id,
  name: 'Deactivated template',
  version: 3,
  active: false,
  organization_id: TEMPLATE.organization_id,
  isSystemTemplate: false,
  active_version: null,
  versions: [
    {
      ...VERSION,
      version: 3,
      active: false,
      instruction: 'Instruction from the latest version, even though it is inactive.',
      schema: { type: 'object', properties: { code: { type: 'string' } } },
    },
    { ...VERSION, version: 2, active: false },
  ],
}

function apiTemplate(template: {
  template_id: string
  name: string
  version: number
  active: boolean
  organization_id: string | null
  isSystemTemplate: boolean
  instruction: string
  schema: Record<string, unknown>
}) {
  return {
    template_id: template.template_id,
    name: template.name,
    version: template.version,
    active: template.active,
    organization_id: template.organization_id,
    is_system: template.isSystemTemplate,
    instruction: template.instruction,
    schema: template.schema,
  }
}

function apiVersion(version: typeof VERSION) {
  return {
    version: version.version,
    active: version.active,
    instruction: version.instruction,
    schema: version.schema,
    created_at: version.created_at,
    analyses: version.analyses,
  }
}

function apiDetail(detail: typeof DETAIL | typeof DETAIL_WITHOUT_ACTIVE_VERSION) {
  const versions = detail.versions.map((version) => apiVersion(version))
  const representative = versions[0]
  return {
    template_id: detail.template_id,
    name: detail.name,
    organization_id: detail.organization_id,
    is_system: detail.isSystemTemplate,
    version: ('version' in detail ? detail.version : undefined)
      ?? detail.active_version
      ?? representative?.version
      ?? 1,
    instruction: representative?.instruction,
    schema: representative?.schema,
    versions: versions,
  }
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

describe('template service', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('lists visible templates', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope([apiTemplate(TEMPLATE), apiTemplate(SYSTEM_TEMPLATE)]) as never)

    const templates = await listTemplates()

    expect(apiClient.GET).toHaveBeenCalledWith('/api/v1/templates')
    expect(templates).toHaveLength(2)
    expect(templates[0]?.name).toBe('Credit risk v1')
    expect(templates[1]?.isSystemTemplate).toBe(true)
    expect(templates[1]?.organization_id).toBeNull()
  })

  it('reads filter options with names and versions instead of exposing only UUIDs', async () => {
    const option = {
      template_id: TEMPLATE.template_id,
      name: TEMPLATE.name,
      version: TEMPLATE.version,
      active: true,
      is_system: false,
      analyses: 3,
    }
    apiClient.GET.mockResolvedValue(envelope([option]))

    await expect(listTemplateFilterOptions()).resolves.toEqual([{
      template_id: option.template_id,
      name: option.name,
      version: option.version,
      active: option.active,
      isSystemTemplate: option.is_system,
      analyses: option.analyses,
    }])
    expect(apiClient.GET).toHaveBeenCalledWith('/api/v1/templates/filter-options')
  })

  it('gets template details by identifier', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope(apiDetail(DETAIL)) as never)

    const detail = await getTemplate(TEMPLATE.template_id)

    expect(apiClient.GET).toHaveBeenCalledWith('/api/v1/templates/{template_id}', {
      params: { path: { template_id: TEMPLATE.template_id } },
    })
    expect(detail?.name).toBe('Credit risk v1')
    expect(detail?.versions).toHaveLength(1)
    expect(detail?.versions[0]?.analyses).toBe(3)
    expect(detail?.versions[0]?.created_at).toBe('2026-11-29T10:00:00Z')
  })

  it('keeps the latest instruction and schema when all versions are inactive', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope(apiDetail(DETAIL_WITHOUT_ACTIVE_VERSION)) as never)

    const detail = await getTemplate(TEMPLATE.template_id)

    expect(detail?.active_version).toBeNull()
    expect(detail?.instruction).toBe(
      'Instruction from the latest version, even though it is inactive.',
    )
    expect(detail?.schema).toEqual({
      type: 'object',
      properties: { code: { type: 'string' } },
    })
  })

  it('creates a template with its name, instruction, and schema', async () => {
    vi.mocked(apiClient.POST).mockResolvedValue(envelope(apiTemplate(TEMPLATE)) as never)

    const created = await createTemplate({
      name: 'Credit risk v1',
      instruction: 'Extract the risk fields from the document.',
      schema: { type: 'object' },
    })

    expect(apiClient.POST).toHaveBeenCalledWith('/api/v1/templates', {
      body: {
        name: 'Credit risk v1',
        instruction: 'Extract the risk fields from the document.',
        schema: { type: 'object' },
      },
    })
    expect(created?.version).toBe(2)
  })

  it('updates a template without sending its name', async () => {
    vi.mocked(apiClient.PUT).mockResolvedValue(envelope(apiTemplate(TEMPLATE)) as never)

    const updated = await updateTemplate(TEMPLATE.template_id, {
      instruction: 'Another instruction.',
      schema: { type: 'object' },
    })

    expect(apiClient.PUT).toHaveBeenCalledWith('/api/v1/templates/{template_id}', {
      params: { path: { template_id: TEMPLATE.template_id } },
      body: {
        instruction: 'Another instruction.',
        schema: { type: 'object' },
      },
    })
    // The name identifies the template and cannot be changed (S2).
    expect(vi.mocked(apiClient.PUT).mock.calls[0]?.[1]).not.toHaveProperty('body.name')
    expect(updated?.template_id).toBe(TEMPLATE.template_id)
  })

  it('activates a specific version', async () => {
    vi.mocked(apiClient.PUT).mockResolvedValue(envelope(apiTemplate(TEMPLATE)) as never)

    await activateTemplateVersion(TEMPLATE.template_id, 1)

    expect(apiClient.PUT).toHaveBeenCalledWith(
      '/api/v1/templates/{template_id}/versions/{version}/activate',
      {
        params: { path: { template_id: TEMPLATE.template_id, version: 1 } },
      },
    )
  })

  it('deactivates a specific version', async () => {
    vi.mocked(apiClient.PUT).mockResolvedValue(envelope(apiTemplate(TEMPLATE)) as never)

    await deactivateTemplateVersion(TEMPLATE.template_id, 2)

    expect(apiClient.PUT).toHaveBeenCalledWith(
      '/api/v1/templates/{template_id}/versions/{version}/deactivate',
      {
        params: { path: { template_id: TEMPLATE.template_id, version: 2 } },
      },
    )
  })

  it('returns an empty list when the response has an unexpected shape', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope({ templates: [] }) as never)

    await expect(listTemplates()).resolves.toEqual([])
  })

  it('keeps valid entries and excludes invalid entries', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope([apiTemplate(TEMPLATE), { name: 'half-baked' }]) as never)

    const templates = await listTemplates()

    expect(templates).toHaveLength(1)
    expect(templates[0]?.name).toBe('Credit risk v1')
  })

  it('returns null when template details have an unexpected shape', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope({ id: 'something-else' }) as never)

    await expect(getTemplate(TEMPLATE.template_id)).resolves.toBeNull()
  })

  it('derives the active version from history when it is not sent separately', async () => {
    // The backend may send the active version separately or only the history:
    // both forms are valid, and the screen always has a version.
    const detailWithoutActiveVersion = {
      template_id: TEMPLATE.template_id,
      name: TEMPLATE.name,
      organization_id: TEMPLATE.organization_id,
      is_system: false,
      versions: [apiVersion(VERSION)],
    }
    vi.mocked(apiClient.GET).mockResolvedValue(envelope(detailWithoutActiveVersion) as never)

    const detail = await getTemplate(TEMPLATE.template_id)

    expect(detail?.active_version).toBe(2)
    expect(detail?.instruction).toBe(VERSION.instruction)
    expect(detail?.schema).toEqual(VERSION.schema)
  })

  it('returns null when a created template has an unexpected shape', async () => {
    vi.mocked(apiClient.POST).mockResolvedValue(envelope('not a template') as never)

    await expect(
      createTemplate({ name: 'X', instruction: 'Y', schema: {} }),
    ).resolves.toBeNull()
  })

  it('propagates API errors as ApiError', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(
      envelopeError('The templates.view permission is required', 'forbidden', 403) as never,
    )

    const failure = await listTemplates().catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(ApiError)
    expect((failure as ApiError).status).toBe(403)
    expect((failure as ApiError).detail).toBe('The templates.view permission is required')
  })

  it('propagates save errors as ApiError', async () => {
    vi.mocked(apiClient.PUT).mockResolvedValue(
      envelopeError('The schema uses oneOf, which the model does not support', 'invalid_template_schema', 422) as never,
    )

    const failure = await updateTemplate(TEMPLATE.template_id, {
      instruction: 'Y',
      schema: {},
    }).catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(ApiError)
    expect((failure as ApiError).status).toBe(422)
    expect((failure as ApiError).detail).toContain('oneOf')
  })
})
