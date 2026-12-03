import { apiClient, errorFromResponse } from '@/api/client'

/**
 * Extraction template service (HU-11).
 *
 * Calls the six template endpoints and **validates responses at the
 * boundary**: the HTTP apiClient is not a validation boundary. A malformed
 * response does not break the view; it returns a default value (an empty
 * list or `null`) and the view remains usable.
 *
 * The endpoints (S12):
 *
 * - `GET /api/v1/templates`: list visible templates.
 * - `POST /api/v1/templates`: create a template (active version 1).
 * - `GET /api/v1/templates/{template_id}`: get details and versions.
 * - `PUT /api/v1/templates/{template_id}`: edit by creating a new version.
 * - `PUT /api/v1/templates/{template_id}/versions/{version}/activate`.
 * - `PUT /api/v1/templates/{template_id}/versions/{version}/deactivate`.
 *
 * **Editing does not send the name**: a template is identified by the pair
 * (organization, name), and the name cannot be changed (S2).
 */

/**
 * Identifier used before a template exists.
 *
 * The creation path is `/templates/nueva`: the editor uses this to decide
 * whether the name can be entered (create) or is displayed as text (edit).
 */
export const NEW_TEMPLATE_ID = 'nueva'

/** A template in the list. */
export type Template = {
  plantilla_id: string
  nombre: string
  version: number
  activa: boolean
  organizacion_id: string | null
  isSystemTemplate: boolean
  instruccion: string
  esquema: Record<string, unknown>
}

/** A version used by current analyses or present in its history. */
export type TemplateFilterOption = {
  plantilla_id: string
  nombre: string
  version: number
  activa: boolean
  isSystemTemplate: boolean
  analisis: number
}

/** A version in template history. */
export type TemplateVersion = {
  version: number
  activa: boolean
  instruccion: string
  esquema: Record<string, unknown>
  /** The creation timestamp, with the canonical API name. */
  created_at: string | null
  /** Number of analyses that used this version. */
  analisis: number
}

/** Template details and version history. */
export type TemplateDetails = {
  plantilla_id: string
  nombre: string
  organizacion_id: string | null
  isSystemTemplate: boolean
  version_activa: number | null
  instruccion: string
  esquema: Record<string, unknown>
  /** Ordered from newest to oldest. */
  versiones: TemplateVersion[]
}

/** Data for a new template. */
export type TemplateData = {
  nombre: string
  instruccion: string
  esquema: Record<string, unknown>
}

/** Data for an edit. The name is omitted because it cannot be changed. */
export type TemplateUpdateData = {
  instruccion: string
  esquema: Record<string, unknown>
}

// ---------------------------------------------------------------------------
// Response parsing
// ---------------------------------------------------------------------------

/** Check whether a value is a key-readable object. */
function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isText(value: unknown): value is string {
  return typeof value === 'string'
}

function isNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function isBoolean(value: unknown): value is boolean {
  return typeof value === 'boolean'
}

/**
 * The resource carried in the envelope's `data` field.
 *
 * The standard envelope (`SKILL.md` 1.9): `data` contains the resource and
 * `errors` contains error details.
 */
function getResource(result: { data?: unknown }): unknown {
  const body: unknown = result.data
  if (!isRecord(body)) {
    return null
  }
  return body['data'] ?? null
}

/** Organization identifier; `null` for a system template. */
function getOrganizationId(value: unknown): string | null {
  return isText(value) ? value : null
}

/**
 * A template in the list.
 *
 * Build an object from validated fields rather than casting the response:
 * reject the template if a required field is missing or invalid.
 */
function parseTemplate(value: unknown): Template | null {
  if (!isRecord(value)) {
    return null
  }
  const id = value['template_id']
  const nombre = value['name']
  const version = value['version']
  const activa = value['active']
  const isSystemTemplate = value['is_system']
  const instruccion = value['instruction']
  const esquema = value['schema']
  if (
    !isText(id) ||
    !isText(nombre) ||
    !isNumber(version) ||
    !isBoolean(activa) ||
    !isBoolean(isSystemTemplate) ||
    !isText(instruccion) ||
    !isRecord(esquema)
  ) {
    return null
  }
  return {
    plantilla_id: id,
    nombre: nombre,
    version: version,
    activa: activa,
    organizacion_id: getOrganizationId(value['organization_id']),
    isSystemTemplate,
    instruccion,
    esquema,
  }
}

/** Parse a version from the history. */
function aVersion(value: unknown): TemplateVersion | null {
  if (!isRecord(value)) {
    return null
  }
  const version = value['version']
  const activa = value['active']
  const instruccion = value['instruction']
  const esquema = value['schema']
  const analisis = value['analyses']
  if (
    !isNumber(version) ||
    !isBoolean(activa) ||
    !isText(instruccion) ||
    !isRecord(esquema) ||
    !isNumber(analisis)
  ) {
    return null
  }
  const createdAt = value['created_at']
  return {
    version: version,
    activa: activa,
    instruccion: instruccion,
    esquema: esquema,
    created_at: isText(createdAt) ? createdAt : null,
    analisis: analisis,
  }
}

/** Parse template details and its version history. */
function aDetalle(value: unknown): TemplateDetails | null {
  if (!isRecord(value)) {
    return null
  }
  const id = value['template_id']
  const nombre = value['name']
  const isSystemTemplate = value['is_system']
  if (!isText(id) || !isText(nombre) || !isBoolean(isSystemTemplate)) {
    return null
  }

  // The history must be a list; if it is not, use an empty list. A
  // An empty history is a default value, not a broken screen.
  const versiones: TemplateVersion[] = []
  const list = value['versions']
  if (Array.isArray(list)) {
    for (const item of list) {
      const version = aVersion(item)
      if (version !== null) {
        versiones.push(version)
      }
    }
  }

  // The active version is identified by its `active` flag in the history.
  const versionActivaCruda = value['active_version']
  const activa = versiones.find((version) => version.activa)
  let versionActiva: number | null
  if (versionActivaCruda === undefined) {
    versionActiva = activa?.version ?? null
  } else if (versionActivaCruda === null) {
    versionActiva = null
  } else if (isNumber(versionActivaCruda)) {
    versionActiva = versionActivaCruda
  } else {
    return null
  }

  // Always show the instruction and schema, even when there is no active
  // version. The backend identifies the representative version (active
  // or, if none is active, the newest one) in `version`.
  const instruccionCruda = value['instruction']
  const esquemaCrudo = value['schema']
  const versionRepresentativa = versiones.find((version) => version.version === value['version'])
    ?? activa
    ?? versiones[0]
  const instruccion = isText(instruccionCruda)
    ? instruccionCruda
    : (versionRepresentativa?.instruccion ?? '')
  const esquema = isRecord(esquemaCrudo)
    ? esquemaCrudo
    : (versionRepresentativa?.esquema ?? {})

  return {
    plantilla_id: id,
    nombre: nombre,
    organizacion_id: getOrganizationId(value['organization_id']),
    isSystemTemplate,
    version_activa: versionActiva,
    instruccion: instruccion,
    esquema: esquema,
    versiones: versiones,
  }
}

// ---------------------------------------------------------------------------
// The six endpoints
// ---------------------------------------------------------------------------

/**
 * Visible templates for the organization.
 *
 * Organization and system templates, each with its version and active status
 * (7.1). Entries with an invalid shape are excluded; partial rows are not
 * templates.
 */
export async function listTemplates(): Promise<Template[]> {
  const result = await apiClient.GET('/api/v1/templates')
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  const resource = getResource(result)
  if (!Array.isArray(resource)) {
    return []
  }
  const templates: Template[] = []
  for (const item of resource) {
    const plantilla = parseTemplate(item)
    if (plantilla !== null) {
      templates.push(plantilla)
    }
  }
  return templates
}

/** Visible template versions used to filter analyzed documents. */
export async function listTemplateFilterOptions(): Promise<TemplateFilterOption[]> {
  const result = await apiClient.GET('/api/v1/templates/filter-options')
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  const resource = getResource(result)
  if (!Array.isArray(resource)) return []

  return resource.flatMap((item): TemplateFilterOption[] => {
    if (!isRecord(item)) return []
    const id = item['template_id']
    const nombre = item['name']
    const version = item['version']
    const activa = item['active']
    const isSystemTemplate = item['is_system']
    const analisis = item['analyses'] ?? item['analisis']
    if (
      !isText(id) ||
      !isText(nombre) ||
      !isNumber(version) ||
      !isBoolean(activa) ||
      !isBoolean(isSystemTemplate) ||
      !isNumber(analisis)
    ) {
      return []
    }
    return [{
      plantilla_id: id,
      nombre,
      version,
      activa,
      isSystemTemplate: isSystemTemplate,
      analisis,
    }]
  })
}

/** Get template details and version history. */
export async function getTemplate(
  plantilla_id: string,
): Promise<TemplateDetails | null> {
  const result = await apiClient.GET('/api/v1/templates/{template_id}', {
    params: { path: { template_id: plantilla_id } },
  })
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  return aDetalle(getResource(result))
}

/** Create a template. The server assigns its version and active status (CE-01). */
export async function createTemplate(
  body: TemplateData,
): Promise<Template | null> {
  const result = await apiClient.POST('/api/v1/templates', {
    body: {
      name: body.nombre,
      instruction: body.instruccion,
      schema: body.esquema,
    },
  })
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  return parseTemplate(getResource(result))
}

/**
 * Edit a template by creating a new version.
 *
 * **The name is not sent**: it identifies the template and cannot be changed
 * (S2). The previous version remains unchanged (CA-01).
 */
export async function updateTemplate(
  plantilla_id: string,
  body: TemplateUpdateData,
): Promise<Template | null> {
  const result = await apiClient.PUT('/api/v1/templates/{template_id}', {
    params: { path: { template_id: plantilla_id } },
    body: {
      instruction: body.instruccion,
      schema: body.esquema,
    },
  })
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  return parseTemplate(getResource(result))
}

/** Activate a previous version (7.4). */
export async function activateTemplateVersion(
  plantilla_id: string,
  version: number,
): Promise<Template | null> {
  const result = await apiClient.PUT(
    '/api/v1/templates/{template_id}/versions/{version}/activate',
    {
      params: { path: { template_id: plantilla_id, version: version } },
    },
  )
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  return parseTemplate(getResource(result))
}

/**
 * Deactivate a version.
 *
 * The template can have no active version; new analyses return 422 until a
 * version is activated (SP-12). Existing analyses remain available (CA-07).
 */
export async function deactivateTemplateVersion(
  plantilla_id: string,
  version: number,
): Promise<Template | null> {
  const result = await apiClient.PUT(
    '/api/v1/templates/{template_id}/versions/{version}/deactivate',
    {
      params: { path: { template_id: plantilla_id, version: version } },
    },
  )
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  return parseTemplate(getResource(result))
}
