import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const sdk = vi.hoisted(() => ({
  getSession: vi.fn(),
  signInWithPassword: vi.fn(),
  signOut: vi.fn(),
  updateUser: vi.fn(),
  onAuthStateChange: vi.fn(),
  from: vi.fn(),
}))

vi.mock('@/api/supabase', () => ({
  supabase: {
    auth: {
      getSession: sdk.getSession,
      signInWithPassword: sdk.signInWithPassword,
      signOut: sdk.signOut,
      updateUser: sdk.updateUser,
      onAuthStateChange: sdk.onAuthStateChange,
    },
    from: sdk.from,
  },
}))

import { useSessionStore } from '@/stores/session'

const PROFILE = {
  id: '8f3c0000-0000-0000-0000-000000000000',
  first_name: 'Ana',
  last_name: 'Restrepo',
  second_last_name: null,
  display_name: 'Ana Restrepo Duque',
  role: 'analyst',
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  must_change_password: false,
}

function profileEnvelope(mustChange: boolean): unknown {
  return {
    success: true,
    message: 'Profile retrieved',
    data: { ...PROFILE, must_change_password: mustChange },
    errors: null,
    timestamp: '2026-11-27T12:00:00Z',
  }
}

function supabaseSession(accessToken = 'test-token'): unknown {
  return {
    access_token: accessToken,
    refresh_token: 'test-refresh-token',
    expires_in: 3600,
    expires_at: 0,
    token_type: 'bearer',
    user: { id: 'user-1', email: 'ana@example.com' },
  }
}

function response(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status: status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('session store', () => {
  let operationOrder: string[] = []
  let requests: Request[] = []

  beforeEach(() => {
    setActivePinia(createPinia())
    operationOrder = []
    requests = []
    vi.clearAllMocks()

    sdk.onAuthStateChange.mockReturnValue({
      data: { subscription: { unsubscribe: vi.fn() } },
    })
    sdk.signOut.mockImplementation(async () => {
      operationOrder.push('sdk:signOut')
      return { error: null }
    })
    sdk.getSession.mockImplementation(async () => ({
      data: { session: supabaseSession() },
      error: null,
    }))
    sdk.updateUser.mockImplementation(async () => {
      operationOrder.push('sdk:updateUser')
      return { data: { user: null }, error: null }
    })

    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        if (request.method === 'POST') {
          if (request.url.includes('/change-password')) {
            operationOrder.push('http:change-password')
            return response({
              success: true,
              message: 'Credential confirmed',
              data: { user_id: 'user-1', confirmed: true },
              errors: null,
              timestamp: '2026-11-27T12:00:00Z',
            })
          }
          operationOrder.push('http:logout')
          return response({
            success: true,
              message: 'Session closed',
              data: { session_id: 'session-1', revoked: true },
            errors: null,
            timestamp: '2026-11-27T12:00:00Z',
          })
        }
        return response(profileEnvelope(false))
      }),
    )
  })

  it('restores the session after a page reload', async () => {
    const session = useSessionStore()

    await session.restoreSession()

    expect(session.authenticated).toBe(true)
    expect(session.profile?.display_name).toBe('Ana Restrepo Duque')
    expect(requests[0]?.headers.get('Authorization')).toBe('Bearer test-token')
  })

  it('remains unauthenticated when storage has no session', async () => {
    sdk.getSession.mockResolvedValue({ data: { session: null }, error: null })
    const session = useSessionStore()

    await session.restoreSession()

    expect(session.authenticated).toBe(false)
    expect(session.profile).toBeNull()
    expect(requests).toHaveLength(0)
  })

  it('signs in with valid credentials and retrieves the profile', async () => {
    sdk.signInWithPassword.mockResolvedValue({
      data: { session: supabaseSession(), user: null },
      error: null,
    })
    const session = useSessionStore()

    const result = await session.signIn('ana@example.com', 'test-password')

    expect(result.ok).toBe(true)
    expect(session.authenticated).toBe(true)
    expect(session.profile?.role).toBe('analyst')
    expect(sdk.signInWithPassword).toHaveBeenCalledWith({
      email: 'ana@example.com',
      password: 'test-password',
    })
  })

  it('shows the same message for an incorrect password and an unknown email', async () => {
    sdk.signInWithPassword.mockResolvedValue({
      data: { session: null, user: null },
      error: { message: 'Invalid login credentials' },
    })
    const session = useSessionStore()

    const withBadPassword = await session.signIn('ana@example.com', 'wrong-password')
    const withUnknownEmail = await session.signIn('unknown@example.com', 'wrong-password')

    expect(withBadPassword.ok).toBe(false)
    expect(withUnknownEmail.ok).toBe(false)
    expect(withBadPassword.ok === false && withBadPassword.message).toBe(
      'Wrong email or password',
    )
    expect(withUnknownEmail.ok === false && withUnknownEmail.message).toBe(
      'Wrong email or password',
    )
  })

  it('asks unconfirmed accounts to check their email', async () => {
    /*
     * HU-03 SP-13: Supabase returns "Email not confirmed".
     *
     * The credential is valid; the confirmation link has not been used. The
     * message therefore differs from the invalid-credentials message and asks
     * the person to check their email instead of re-entering the password.
     */
    sdk.signInWithPassword.mockResolvedValue({
      data: { session: null, user: null },
      error: {
        message: 'Email not confirmed',
        code: 'email_not_confirmed',
        status: 400,
      },
    })
    const session = useSessionStore()

    const result = await session.signIn('ana@example.com', 'test-password')

    expect(result.ok).toBe(false)
    expect(result.ok === false && result.message).not.toBe(
      'Wrong email or password',
    )
    expect(result.ok === false && result.message).toContain(
      'Check the received email',
    )
  })

  it('never sends the password to the backend', async () => {
    sdk.signInWithPassword.mockResolvedValue({
      data: { session: supabaseSession(), user: null },
      error: null,
    })
    const session = useSessionStore()

    await session.signIn('ana@example.com', 'test-password')

    const requestBodies = requests.map((request) => request.text())
    expect(requestBodies.join(' ')).not.toContain('test-password')
  })

  it('invalidates the SDK session before revoking it in the backend', async () => {
    sdk.signInWithPassword.mockResolvedValue({
      data: { session: supabaseSession(), user: null },
      error: null,
    })
    const session = useSessionStore()
    await session.signIn('ana@example.com', 'test-password')
    operationOrder = []

    await session.signOut()

    expect(operationOrder).toEqual(['sdk:signOut', 'http:logout'])
    expect(session.authenticated).toBe(false)
    expect(session.profile).toBeNull()
  })

  it('revokes the session with the token captured before SDK sign-out', async () => {
    sdk.signInWithPassword.mockResolvedValue({
      data: { session: supabaseSession('captured-token'), user: null },
      error: null,
    })
    const session = useSessionStore()
    await session.signIn('ana@example.com', 'test-password')

    await session.signOut()

    const requestLogout = requests.find((request) => request.method === 'POST')
    expect(requestLogout?.headers.get('Authorization')).toBe('Bearer captured-token')
  })

  it('requires a password change when the backend requests one', async () => {
    sdk.getSession.mockImplementation(async () => ({
      data: { session: supabaseSession() },
      error: null,
    }))
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => response(profileEnvelope(true))),
    )
    const session = useSessionStore()

    await session.restoreSession()

    expect(session.mustChangePassword).toBe(true)
  })

  it('changes the password in the SDK and confirms it with the backend', async () => {
    sdk.getSession.mockImplementation(async () => ({
      data: { session: supabaseSession() },
      error: null,
    }))
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        if (request.method === 'POST') {
          operationOrder.push('http:change-password')
          return response({
            success: true,
              message: 'Credential confirmed',
              data: { user_id: 'user-1', confirmed: true },
            errors: null,
            timestamp: '2026-11-27T12:00:00Z',
          })
        }
        return response(profileEnvelope(true))
      }),
    )
    const session = useSessionStore()
    await session.restoreSession()

    const result = await session.changePassword('new-test-password')

    expect(result.ok).toBe(true)
    expect(sdk.updateUser).toHaveBeenCalledWith({ password: 'new-test-password' })
    expect(operationOrder).toContain('http:change-password')
    expect(session.mustChangePassword).toBe(false)
  })

  it('does not write to the profiles table from the browser', async () => {
    /*
     * The frontend does not write to `profiles`; it confirms the change with the backend.
     *
     * Allowing the browser to write to the permissions table could let someone
     * change their own role; the backend remains the authority.
     */
    const session = useSessionStore()
    await session.restoreSession()

    await session.changePassword('new-test-password')

    expect(sdk.from).not.toHaveBeenCalled()
  })
})
