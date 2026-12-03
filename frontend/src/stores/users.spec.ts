import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setToken } from '@/api/client'
import { useUsersStore } from '@/stores/users'

/**
 * Organization users (HU-03).
 *
 * This spec verifies the **API contract** and translates responses into the shape
 * consumed by the view. View rendering is covered separately.
 */

const USER = {
  id: 'b21e0000-0000-0000-0000-000000000000',
  first_name: 'Luis',
  last_name: 'Ramirez',
  second_last_name: 'Osorio',
  display_name: 'Luis Ramirez Osorio',
  email: 'luis@ejemplo.com',
  role: 'analist',
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  must_change_password: true,
  active: true,
}

const ORGANIZATION = 'c41a0000-0000-0000-0000-000000000000'

const NEW_USER = {
  first_name: 'Luis',
  last_name: 'Ramirez',
  second_last_name: '',
  email: 'luis@ejemplo.com',
  role: 'analist',
  organization_id: ORGANIZATION,
}

function envelope(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function usersEnvelope(users: unknown[] = [USER]): Response {
  return envelope(
    {
      success: true,
      message: 'Users retrieved',
      data: users,
      errors: null,
      timestamp: '2026-11-28T12:00:00Z',
    },
    200,
  )
}

function userEnvelope(status: number, user: unknown = USER): Response {
  return envelope(
    {
      success: true,
      message: 'User created. Credentials were sent by email.',
      data: user,
      errors: null,
      timestamp: '2026-11-28T12:00:00Z',
    },
    status,
  )
}

function errorEnvelope(message: string, code: string, status: number): Response {
  return envelope(
    {
      success: false,
      message,
      data: null,
      errors: [{ codigo: code, detalle: message }],
      timestamp: '2026-11-28T12:00:00Z',
    },
    status,
  )
}

describe('user store', () => {
  let requests: Request[] = []

  beforeEach(() => {
    setActivePinia(createPinia())
    setToken('token-de-prueba')
    requests = []
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    setToken(null)
  })

  it('loads organization users with their role and status', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        return usersEnvelope()
      }),
    )

    const users = useUsersStore()
    await users.load()

    expect(requests[0]?.url).toContain('/api/v1/users')
    expect(users.users).toHaveLength(1)
    expect(users.users[0]?.role).toBe('analist')
    expect(users.users[0]?.active).toBe(true)
    expect(users.loaded).toBe(true)
  })

  it('creates a user without sending a password and returns the created user', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        return userEnvelope(201)
      }),
    )

    const users = useUsersStore()
    const result = await users.create(NEW_USER)

    expect(result.ok).toBe(true)
    const body = await requests[0]?.text()
    expect(body).not.toContain('contrasena')
    expect(body).not.toContain('password')
    // An empty second surname is sent as null, not as a string.
    expect(body).toContain('"second_last_name":null')
  })

  it('email delivery failure returns its error code while retaining the created account', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        errorEnvelope(
          'The user account was created, but the credential email could not be sent. Resend the credential to the user.',
          'notification_failed',
          500,
        ),
      ),
    )

    const users = useUsersStore()
    const result = await users.create(NEW_USER)

    expect(result.ok).toBe(false)
    expect(result.ok === false && result.code).toBe('notification_failed')
    expect(result.ok === false && result.message).toContain('could not be sent')
  })

  it('updates a role through the API and returns the updated user', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        return userEnvelope(200, { ...USER, role: 'auditor' })
      }),
    )

    const users = useUsersStore()
    const result = await users.updateRole(USER.id, 'auditor')

    expect(result.ok).toBe(true)
    expect(requests[0]?.method).toBe('PATCH')
    expect(requests[0]?.url).toContain(USER.id)
    expect(await requests[0]?.text()).toContain('"role":"auditor"')
    expect(result.ok === true && result.user?.role).toBe('auditor')
  })

  it('deactivation and reactivation update account status', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        return userEnvelope(200, USER)
      }),
    )

    const users = useUsersStore()
    await users.updateStatus(USER.id, false)
    await users.updateStatus(USER.id, true)

    expect(await requests[0]?.text()).toContain('"active":false')
    expect(await requests[1]?.text()).toContain('"active":true')
  })

  it('resends credentials for the selected user', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        return userEnvelope(200, USER)
      }),
    )

    const users = useUsersStore()
    const result = await users.resendCredentials(USER.id)

    expect(result.ok).toBe(true)
    expect(requests[0]?.method).toBe('POST')
    expect(requests[0]?.url).toContain(`${USER.id}/credentials`)
  })

  it('stores API errors and leaves the list empty when access is denied', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        errorEnvelope(
          "Missing required permission 'users.manage'",
          'prohibido',
          403,
        ),
      ),
    )

    const users = useUsersStore()
    await users.load()

    expect(users.errorMessage).toBe("Missing required permission 'users.manage'")
    expect(users.users).toEqual([])
  })
})
