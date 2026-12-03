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
 * The creation path is `/templates/new`: the editor uses this to decide
 * whether the name can be entered (create) or is displayed as text (edit).
 */
export const NEW_TEMPLATE_ID = 'new'

/** A template in the list. */
export type Template = {
  template_id: string
  name: string
  version: number
  active: boolean
  organization_id: string | null
  isSystemTemplate: boolean
  instruction: string
  schema: Record<string, unknown>
}

/** A version used by current analyses or present in its history. */
export type TemplateFilterOption = {
  template_id: string
  name: string
  version: number
  active: boolean
  isSystemTemplate: boolean
  analyses: number
}

/** A version in template history. */
export type TemplateVersion = {
  version: number
  active: boolean
  instruction: string
  schema: Record<string, unknown>
  /** The creation timestamp, with the canonical API name. */
  created_at: string | null
  /** Number of analyses that used this version. */
  analyses: number
}

/** Template details and version history. */
export type TemplateDetails = {
  template_id: string
  name: string
  organization_id: string | null
  isSystemTemplate: boolean
  active_version: number | null
  instruction: string
  schema: Record<string, unknown>
  /** Ordered from newest to oldest. */
  versions: TemplateVersion[]
}

/** Data for a new template. */
export type TemplateData = {
  name: string
  instruction: string
  schema: Record<string, unknown>
}

/** Data for an edit. The name is omitted because it cannot be changed. */
export type TemplateUpdateData = {
  instruction: string
  schema: Record<string, unknown>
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
  const name = value['name']
  const version = value['version']
  const active = value['active']
  const isSystemTemplate = value['is_system']
  const instruction = value['instruction']
  const schema = value['schema']
  if (
    !isText(id) ||
    !isText(name) ||
    !isNumber(version) ||
    !isBoolean(active) ||
    !isBoolean(isSystemTemplate) ||
    !isText(instruction) ||
    !isRecord(schema)
  ) {
    return null
  }
  return {
    template_id: id,
    name: name,
    version: version,
    active: active,
    organization_id: getOrganizationId(value['organization_id']),
    isSystemTemplate,
    instruction,
    schema,
  }
}

/** Parse a version from the history. */
function toVersion(value: unknown): TemplateVersion | null {
  if (!isRecord(value)) {
    return null
  }
  const version = value['version']
  const active = value['active']
  const instruction = value['instruction']
  const schema = value['schema']
  const analyses = value['analyses']
  if (
    !isNumber(version) ||
    !isBoolean(active) ||
    !isText(instruction) ||
    !isRecord(schema) ||
    !isNumber(analyses)
  ) {
    return null
  }
  const createdAt = value['created_at']
  return {
    version: version,
    active: active,
    instruction: instruction,
    schema: schema,
    created_at: isText(createdAt) ? createdAt : null,
    analyses: analyses,
  }
}

/** Parse template details and its version history. */
function toDetails(value: unknown): TemplateDetails | null {
  if (!isRecord(value)) {
    return null
  }
  const id = value['template_id']
  const name = value['name']
  const isSystemTemplate = value['is_system']
  if (!isText(id) || !isText(name) || !isBoolean(isSystemTemplate)) {
    return null
  }

  // The history must be a list; if it is not, use an empty list. A
  // An empty history is a default value, not a broken screen.
  const versions: TemplateVersion[] = []
  const list = value['versions']
  if (Array.isArray(list)) {
    for (const item of list) {
      const version = toVersion(item)
      if (version !== null) {
        versions.push(version)
      }
    }
  }

  // The active version is identified by its `active` flag in the history.
  const rawActiveVersion = value['active_version']
  const active = versions.find((version) => version.active)
  let activeVersion: number | null
  if (rawActiveVersion === undefined) {
    activeVersion = active?.version ?? null
  } else if (rawActiveVersion === null) {
    activeVersion = null
  } else if (isNumber(rawActiveVersion)) {
    activeVersion = rawActiveVersion
  } else {
    return null
  }

  // Always show the instruction and schema, even when there is no active
  // version. The backend identifies the representative version (active
  // or, if none is active, the newest one) in `version`.
  const rawInstruction = value['instruction']
  const rawSchema = value['schema']
  const representativeVersion = versions.find((version) => version.version === value['version'])
    ?? active
    ?? versions[0]
  const instruction = isText(rawInstruction)
    ? rawInstruction
    : (representativeVersion?.instruction ?? '')
  const schema = isRecord(rawSchema)
    ? rawSchema
    : (representativeVersion?.schema ?? {})

  return {
    template_id: id,
    name: name,
    organization_id: getOrganizationId(value['organization_id']),
    isSystemTemplate,
    active_version: activeVersion,
    instruction: instruction,
    schema: schema,
    versions: versions,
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
    const template = parseTemplate(item)
    if (template !== null) {
      templates.push(template)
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
    const name = item['name']
    const version = item['version']
    const active = item['active']
    const isSystemTemplate = item['is_system']
    const analyses = item['analyses']
    if (
      !isText(id) ||
      !isText(name) ||
      !isNumber(version) ||
      !isBoolean(active) ||
      !isBoolean(isSystemTemplate) ||
      !isNumber(analyses)
    ) {
      return []
    }
    return [{
      template_id: id,
      name,
      version,
      active,
      isSystemTemplate: isSystemTemplate,
      analyses,
    }]
  })
}

/** Get template details and version history. */
export async function getTemplate(
  template_id: string,
): Promise<TemplateDetails | null> {
  const result = await apiClient.GET('/api/v1/templates/{template_id}', {
    params: { path: { template_id: template_id } },
  })
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  return toDetails(getResource(result))
}

/** Create a template. The server assigns its version and active status (CE-01). */
export async function createTemplate(
  body: TemplateData,
): Promise<Template | null> {
  const result = await apiClient.POST('/api/v1/templates', {
    body: {
      name: body.name,
      instruction: body.instruction,
      schema: body.schema,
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
  template_id: string,
  body: TemplateUpdateData,
): Promise<Template | null> {
  const result = await apiClient.PUT('/api/v1/templates/{template_id}', {
    params: { path: { template_id: template_id } },
    body: {
      instruction: body.instruction,
      schema: body.schema,
    },
  })
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  return parseTemplate(getResource(result))
}

/** Activate a previous version (7.4). */
export async function activateTemplateVersion(
  template_id: string,
  version: number,
): Promise<Template | null> {
  const result = await apiClient.PUT(
    '/api/v1/templates/{template_id}/versions/{version}/activate',
    {
      params: { path: { template_id: template_id, version: version } },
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
  template_id: string,
  version: number,
): Promise<Template | null> {
  const result = await apiClient.PUT(
    '/api/v1/templates/{template_id}/versions/{version}/deactivate',
    {
      params: { path: { template_id: template_id, version: version } },
    },
  )
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
  return parseTemplate(getResource(result))
}
