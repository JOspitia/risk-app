import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setToken } from '@/api/client'
import { supabase } from '@/api/supabase'
import { usePermissionsStore } from '@/stores/permissions'

/**
 * Effective permissions for the session.
 *
 * The backend resolves them through `GET /api/v1/permissions`: they belong to
 * the user's role in their active organization. The frontend does not infer
 * them from the role name or hidden interface elements; the backend determines
 * what the user can do (ADR-12, ADR-17).
 */

const PERMISSIONS = [
  'documents.analyze',
  'documents.view',
  'organization.manage',
]

function envelope(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status: status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function permissionEnvelope(permissions: string[]): Response {
  return envelope(
    {
      success: true,
      message: 'Permissions retrieved',
      data: { permissions: permissions },
      errors: null,
      timestamp: '2026-11-27T12:00:00Z',
    },
    200,
  )
}

function forbiddenEnvelope(): Response {
  return envelope(
    {
      success: false,
      message: 'Permission denied',
      data: null,
      errors: [
        {
          codigo: 'forbidden',
          detalle: 'The account is deactivated and cannot perform any actions',
        },
      ],
      timestamp: '2026-11-27T12:00:00Z',
    },
    403,
  )
}

describe('permissions store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    // A valid token: the HTTP client does not need to fetch it from the SDK.
    setToken('test-token')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    setToken(null)
  })

  it('loads the effective session permissions', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => permissionEnvelope(PERMISSIONS)),
    )

    const permissions = usePermissionsStore()
    await permissions.load()

    expect(permissions.permissions).toEqual(PERMISSIONS)
    expect(permissions.has('documents.view')).toBe(true)
    expect(permissions.has('auditoria.ver')).toBe(false)
  })

  it('stores the API denial message without granting permissions', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => forbiddenEnvelope()),
    )

    const permissions = usePermissionsStore()
    await permissions.load()

    expect(permissions.error).toBe(
      'The account is deactivated and cannot perform any actions',
    )
    expect(permissions.has('documents.view')).toBe(false)
  })

  it('restores cached permissions for the authenticated user only while offline', async () => {
    localStorage.setItem('riskapp.offline-permissions.user-a', JSON.stringify(PERMISSIONS))
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({
      data: { session: { user: { id: 'user-a' } } as never },
      error: null,
    } as never)
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Network unavailable') }))

    const permissions = usePermissionsStore()
    await permissions.load()

    expect(permissions.loaded).toBe(true)
    expect(permissions.has('documents.analyze')).toBe(true)
  })

  it('does not use cached permissions to override an online denial', async () => {
    localStorage.setItem('riskapp.offline-permissions.user-a', JSON.stringify(PERMISSIONS))
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({
      data: { session: { user: { id: 'user-a' } } as never },
      error: null,
    } as never)
    vi.stubGlobal('fetch', vi.fn(async () => forbiddenEnvelope()))

    const permissions = usePermissionsStore()
    await permissions.load()

    expect(permissions.loaded).toBe(false)
    expect(permissions.has('documents.analyze')).toBe(false)
  })
})
