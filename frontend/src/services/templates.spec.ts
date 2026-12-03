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
  plantilla_id: '9f0c0000-0000-0000-0000-000000000000',
  nombre: 'Credit risk v1',
  version: 2,
  activa: true,
  organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
  isSystemTemplate: false,
  instruccion: 'Extract the risk fields from the document.',
  esquema: { type: 'object', properties: {} },
}

const SYSTEM_TEMPLATE = {
  plantilla_id: '1a2b0000-0000-0000-0000-000000000000',
  nombre: 'Generic v1',
  version: 1,
  activa: true,
  organizacion_id: null,
  isSystemTemplate: true,
  instruccion: 'Extract the risk fields from the document.',
  esquema: { type: 'object', properties: {} },
}

const VERSION = {
  version: 2,
  activa: true,
  instruccion: 'Extract the risk fields from the document.',
  esquema: { type: 'object', properties: {} },
  created_at: '2026-11-29T10:00:00Z',
  analisis: 3,
}

const DETAIL = {
  plantilla_id: TEMPLATE.plantilla_id,
  nombre: TEMPLATE.nombre,
  organizacion_id: TEMPLATE.organizacion_id,
  isSystemTemplate: false,
  version_activa: 2,
  instruccion: VERSION.instruccion,
  esquema: VERSION.esquema,
  versiones: [VERSION],
}

const DETAIL_WITHOUT_ACTIVE_VERSION = {
  plantilla_id: TEMPLATE.plantilla_id,
  nombre: 'Deactivated template',
  version: 3,
  activa: false,
  organizacion_id: TEMPLATE.organizacion_id,
  isSystemTemplate: false,
  version_activa: null,
  versiones: [
    {
      ...VERSION,
      version: 3,
      activa: false,
      instruccion: 'Instruction from the latest version, even though it is inactive.',
      esquema: { type: 'object', properties: { code: { type: 'string' } } },
    },
    { ...VERSION, version: 2, activa: false },
  ],
}

function apiTemplate(template: {
  plantilla_id: string
  nombre: string
  version: number
  activa: boolean
  organizacion_id: string | null
  isSystemTemplate: boolean
  instruccion: string
  esquema: Record<string, unknown>
}) {
  return {
    template_id: template.plantilla_id,
    name: template.nombre,
    version: template.version,
    active: template.activa,
    organization_id: template.organizacion_id,
    is_system: template.isSystemTemplate,
    instruction: template.instruccion,
    schema: template.esquema,
  }
}

function apiVersion(version: typeof VERSION) {
  return {
    version: version.version,
    active: version.activa,
    instruction: version.instruccion,
    schema: version.esquema,
    created_at: version.created_at,
    analyses: version.analisis,
  }
}

function apiDetail(detail: typeof DETAIL | typeof DETAIL_WITHOUT_ACTIVE_VERSION) {
  const versions = detail.versiones.map((version) => apiVersion(version))
  const representative = versions[0]
  return {
    template_id: detail.plantilla_id,
    name: detail.nombre,
    organization_id: detail.organizacion_id,
    is_system: detail.isSystemTemplate,
    version: ('version' in detail ? detail.version : undefined)
      ?? detail.version_activa
      ?? representative?.version
      ?? 1,
    instruction: representative?.instruction,
    schema: representative?.schema,
    versions: versions,
  }
}

/** API response with its envelope. */
function envelope(recurso: unknown): unknown {
  return {
    data: {
      success: true,
      message: 'Templates retrieved',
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

describe('template service', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('lists visible templates', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope([apiTemplate(TEMPLATE), apiTemplate(SYSTEM_TEMPLATE)]) as never)

    const templates = await listTemplates()

    expect(apiClient.GET).toHaveBeenCalledWith('/api/v1/templates')
    expect(templates).toHaveLength(2)
    expect(templates[0]?.nombre).toBe('Credit risk v1')
    expect(templates[1]?.isSystemTemplate).toBe(true)
    expect(templates[1]?.organizacion_id).toBeNull()
  })

  it('reads filter options with names and versions instead of exposing only UUIDs', async () => {
    const option = {
      template_id: TEMPLATE.plantilla_id,
      name: TEMPLATE.nombre,
      version: TEMPLATE.version,
      active: true,
      is_system: false,
      analyses: 3,
    }
    apiClient.GET.mockResolvedValue(envelope([option]))

    await expect(listTemplateFilterOptions()).resolves.toEqual([{
      plantilla_id: option.template_id,
      nombre: option.name,
      version: option.version,
      activa: option.active,
      isSystemTemplate: option.is_system,
      analisis: option.analyses,
    }])
    expect(apiClient.GET).toHaveBeenCalledWith('/api/v1/templates/filter-options')
  })

  it('gets template details by identifier', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope(apiDetail(DETAIL)) as never)

    const detail = await getTemplate(TEMPLATE.plantilla_id)

    expect(apiClient.GET).toHaveBeenCalledWith('/api/v1/templates/{template_id}', {
      params: { path: { template_id: TEMPLATE.plantilla_id } },
    })
    expect(detail?.nombre).toBe('Credit risk v1')
    expect(detail?.versiones).toHaveLength(1)
    expect(detail?.versiones[0]?.analisis).toBe(3)
    expect(detail?.versiones[0]?.created_at).toBe('2026-11-29T10:00:00Z')
  })

  it('keeps the latest instruction and schema when all versions are inactive', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope(apiDetail(DETAIL_WITHOUT_ACTIVE_VERSION)) as never)

    const detail = await getTemplate(TEMPLATE.plantilla_id)

    expect(detail?.version_activa).toBeNull()
    expect(detail?.instruccion).toBe(
      'Instruction from the latest version, even though it is inactive.',
    )
    expect(detail?.esquema).toEqual({
      type: 'object',
      properties: { code: { type: 'string' } },
    })
  })

  it('creates a template with its name, instruction, and schema', async () => {
    vi.mocked(apiClient.POST).mockResolvedValue(envelope(apiTemplate(TEMPLATE)) as never)

    const created = await createTemplate({
      nombre: 'Credit risk v1',
      instruccion: 'Extract the risk fields from the document.',
      esquema: { type: 'object' },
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

    const updated = await updateTemplate(TEMPLATE.plantilla_id, {
      instruccion: 'Another instruction.',
      esquema: { type: 'object' },
    })

    expect(apiClient.PUT).toHaveBeenCalledWith('/api/v1/templates/{template_id}', {
      params: { path: { template_id: TEMPLATE.plantilla_id } },
      body: {
        instruction: 'Another instruction.',
        schema: { type: 'object' },
      },
    })
    // The name identifies the template and cannot be changed (S2).
    expect(vi.mocked(apiClient.PUT).mock.calls[0]?.[1]).not.toHaveProperty('body.nombre')
    expect(updated?.plantilla_id).toBe(TEMPLATE.plantilla_id)
  })

  it('activates a specific version', async () => {
    vi.mocked(apiClient.PUT).mockResolvedValue(envelope(apiTemplate(TEMPLATE)) as never)

    await activateTemplateVersion(TEMPLATE.plantilla_id, 1)

    expect(apiClient.PUT).toHaveBeenCalledWith(
      '/api/v1/templates/{template_id}/versions/{version}/activate',
      {
        params: { path: { template_id: TEMPLATE.plantilla_id, version: 1 } },
      },
    )
  })

  it('deactivates a specific version', async () => {
    vi.mocked(apiClient.PUT).mockResolvedValue(envelope(apiTemplate(TEMPLATE)) as never)

    await deactivateTemplateVersion(TEMPLATE.plantilla_id, 2)

    expect(apiClient.PUT).toHaveBeenCalledWith(
      '/api/v1/templates/{template_id}/versions/{version}/deactivate',
      {
        params: { path: { template_id: TEMPLATE.plantilla_id, version: 2 } },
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
    expect(templates[0]?.nombre).toBe('Credit risk v1')
  })

  it('returns null when template details have an unexpected shape', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue(envelope({ id: 'something-else' }) as never)

    await expect(getTemplate(TEMPLATE.plantilla_id)).resolves.toBeNull()
  })

  it('derives the active version from history when it is not sent separately', async () => {
    // The backend may send the active version separately or only the history:
    // both forms are valid, and the screen always has a version.
    const detailWithoutActiveVersion = {
      template_id: TEMPLATE.plantilla_id,
      name: TEMPLATE.nombre,
      organization_id: TEMPLATE.organizacion_id,
      is_system: false,
      versions: [apiVersion(VERSION)],
    }
    vi.mocked(apiClient.GET).mockResolvedValue(envelope(detailWithoutActiveVersion) as never)

    const detail = await getTemplate(TEMPLATE.plantilla_id)

    expect(detail?.version_activa).toBe(2)
    expect(detail?.instruccion).toBe(VERSION.instruccion)
    expect(detail?.esquema).toEqual(VERSION.esquema)
  })

  it('returns null when a created template has an unexpected shape', async () => {
    vi.mocked(apiClient.POST).mockResolvedValue(envelope('not a template') as never)

    await expect(
      createTemplate({ nombre: 'X', instruccion: 'Y', esquema: {} }),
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
      envelopeError('The schema uses oneOf, which the model does not support', 'invalid_schema', 422) as never,
    )

    const failure = await updateTemplate(TEMPLATE.plantilla_id, {
      instruccion: 'Y',
      esquema: {},
    }).catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(ApiError)
    expect((failure as ApiError).status).toBe(422)
    expect((failure as ApiError).detail).toContain('oneOf')
  })
})
