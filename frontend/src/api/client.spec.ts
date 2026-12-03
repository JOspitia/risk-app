import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const sdk = vi.hoisted(() => ({
  getSession: vi.fn(),
}))

vi.mock('@/api/supabase', () => ({
  supabase: {
    auth: {
      getSession: sdk.getSession,
    },
  },
}))

import {
  apiClient,
  errorFromResponse,
  setToken,
  registerUnauthenticatedHandler,
} from '@/api/client'

const PROFILE = {
  id: '8f3c0000-0000-0000-0000-000000000000',
  first_name: 'Ana',
  last_name: 'Restrepo',
  second_last_name: null,
  display_name: 'Ana Restrepo',
  role: 'analyst',
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  must_change_password: false,
}

const PROFILE_ENVELOPE = {
  success: true,
  message: 'Profile retrieved',
  data: PROFILE,
  errors: null,
  timestamp: '2026-11-27T12:00:00Z',
}

const ERROR_ENVELOPE = {
  success: false,
  message: 'Not authenticated',
  data: null,
  errors: [{ code: 'unauthenticated', detail: 'Missing token' }],
  timestamp: '2026-11-27T12:00:00Z',
}

function createResponse(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status: status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('apiClient HTTP', () => {
  let requests: Request[] = []

  beforeEach(() => {
    requests = []
    sdk.getSession.mockResolvedValue({ data: { session: null }, error: null })
    // A valid token resets 401 handling so each test starts from a clean state.
    setToken('test-token')
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        return createResponse(PROFILE_ENVELOPE, 200)
      }),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    setToken(null)
    registerUnauthenticatedHandler(null)
  })

  it('adds the token to the Authorization header', async () => {
    await apiClient.GET('/api/v1/auth/me')

    expect(requests).toHaveLength(1)
    expect(requests[0]?.headers.get('Authorization')).toBe('Bearer test-token')
  })

  it('omits the Authorization header when there is no session', async () => {
    setToken(null)

    await apiClient.GET('/api/v1/auth/me')

    expect(requests[0]?.headers.get('Authorization')).toBeNull()
  })

  it('uses the SDK token when the store does not have it yet', async () => {
    setToken(null)
    sdk.getSession.mockResolvedValue({
      data: {
        session: { access_token: 'token-from-sdk', refresh_token: 'r', expires_in: 1 },
      },
      error: null,
    })

    await apiClient.GET('/api/v1/auth/me')

    expect(requests[0]?.headers.get('Authorization')).toBe('Bearer token-from-sdk')
  })

  it('notifies the handler once when the backend responds with 401', async () => {
    const handler = vi.fn()
    registerUnauthenticatedHandler(handler)
    vi.stubGlobal('fetch', vi.fn(async () => createResponse(ERROR_ENVELOPE, 401)))

    await apiClient.GET('/api/v1/auth/me')
    await apiClient.GET('/api/v1/auth/me')

    expect(handler).toHaveBeenCalledTimes(1)
  })

  it('a new session re-enables 401 handling', async () => {
    const handler = vi.fn()
    registerUnauthenticatedHandler(handler)
    vi.stubGlobal('fetch', vi.fn(async () => createResponse(ERROR_ENVELOPE, 401)))

    await apiClient.GET('/api/v1/auth/me')
    setToken('new-token')
    await apiClient.GET('/api/v1/auth/me')

    expect(handler).toHaveBeenCalledTimes(2)
  })

  it('converts an error envelope into an error with status and code', () => {
    const error = errorFromResponse(ERROR_ENVELOPE, 401)

    expect(error.status).toBe(401)
    expect(error.code).toBe('unauthenticated')
    expect(error.detail).toBe('Missing token')
  })

  it('returns an error with status when the body is not an envelope', () => {
    const error = errorFromResponse('plain text', 500)

    expect(error.status).toBe(500)
    expect(error.code).toBe('unexpected_error')
  })
})
