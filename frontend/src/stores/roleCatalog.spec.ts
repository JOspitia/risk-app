import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setToken as setToken } from '@/api/client'
import { useRoleCatalogStore } from '@/stores/roleCatalog'

/**
 * The role catalog.
 *
 * `GET /api/v1/roles` returns catalog roles and their granted permissions, plus the caller's
 * effective permissions.
 */

const ROLES = [
  {
    key: 'admin',
    name: 'Administrator',
    description: 'Manages the organization',
    is_system: true,
    permissions: ['documents.view', 'organization.manage'],
  },
  {
    key: 'analist',
    name: 'Risk Analyst',
    description: 'Analyzes documents',
    is_system: true,
    permissions: ['documents.view'],
  },
]

function responseEnvelope(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function roleCatalogResponse(): Response {
  return responseEnvelope(
    {
      success: true,
      message: 'Catalog retrieved',
      data: {
        effective_permissions: ['documents.view', 'organization.manage'],
        roles: ROLES,
      },
      errors: null,
      timestamp: '2026-11-27T12:00:00Z',
    },
    200,
  )
}

function forbiddenResponse(): Response {
  return responseEnvelope(
    {
      success: false,
      message: 'Permission denied',
      data: null,
      errors: [
        {
          codigo: 'forbidden',
          detalle: 'The organization.manage permission is required',
        },
      ],
      timestamp: '2026-11-27T12:00:00Z',
    },
    403,
  )
}

describe('role catalog store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    setToken('token-de-prueba')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    setToken(null)
  })

  it('loads catalog roles with their granted permissions', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => roleCatalogResponse()),
    )

    const catalog = useRoleCatalogStore()
    await catalog.load()

    expect(catalog.roles).toHaveLength(2)
    expect(catalog.roles[0]?.key).toBe('admin')
    expect(catalog.roles[1]?.permissions).toEqual(['documents.view'])
    expect(catalog.effectivePermissions).toEqual([
      'documents.view',
      'organization.manage',
    ])
  })

  it('stores the API error and clears the catalog when access is denied', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => forbiddenResponse()),
    )

    const catalog = useRoleCatalogStore()
    await catalog.load()

    expect(catalog.error).toBe(
      'The organization.manage permission is required',
    )
    expect(catalog.roles).toEqual([])
  })
})
