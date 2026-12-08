import { createMemoryHistory } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  handler: null as (() => void | Promise<void>) | null,
}))

vi.mock('@/api/client', () => ({
  registerUnauthenticatedHandler: (handler: () => void | Promise<void>) => {
    mocks.handler = handler
  },
}))

const sessionMock = vi.hoisted(() => ({
  restored: true,
  authenticated: false,
  mustChangePassword: false,
  restoreSession: vi.fn(async () => {}),
  clearSession: vi.fn(),
}))

vi.mock('@/stores/session', () => ({
  useSessionStore: () => sessionMock,
}))

const permissions = vi.hoisted(() => ({
  permissions: [] as string[],
  loaded: true,
  loading: false,
  error: null as string | null,
  load: vi.fn(async () => {}),
  has: vi.fn((_permission: string): boolean => false),
}))

vi.mock('@/stores/permissions', () => ({
  usePermissionsStore: () => permissions,
}))

import { createAppRouter } from '@/router'

describe('navigation guard', () => {
  beforeEach(() => {
    sessionMock.restored = true
    sessionMock.authenticated = false
    sessionMock.mustChangePassword = false
    sessionMock.restoreSession.mockClear()
    sessionMock.clearSession.mockClear()
    permissions.permissions = []
    permissions.load.mockClear()
    permissions.has.mockReset()
    permissions.has.mockReturnValue(false)
  })

  it('allows access to a public route without a session', async () => {
    const router = createAppRouter(createMemoryHistory())

    await router.push('/login')

    expect(router.currentRoute.value.name).toBe('login')
  })

  it('redirects to sign-in when there is no session', async () => {
    const router = createAppRouter(createMemoryHistory())

    await router.push('/documents')

    expect(router.currentRoute.value.name).toBe('login')
  })

  it.each([
    ['/documents', 'documents'],
    ['/documents/example-document', 'document-details'],
  ])('opens %s with the document read permission', async (path, routeName) => {
    sessionMock.authenticated = true
    permissions.has.mockImplementation((permission: string) => permission === 'documents.view')
    const router = createAppRouter(createMemoryHistory())

    await router.push(path)
    expect(router.currentRoute.value.name).toBe(routeName)
  })

  it.each(['/documents', '/documents/example-document'])(
    'redirects %s to Home without the document read permission',
    async (path) => {
      sessionMock.authenticated = true
      permissions.has.mockImplementation((permission: string) => permission === 'documents.analyze')
      const router = createAppRouter(createMemoryHistory())

      await router.push(path)
      expect(router.currentRoute.value.name).toBe('home')
    },
  )

  it('registers the separate reports route with the read permission', async () => {
    sessionMock.authenticated = true
    permissions.has.mockImplementation((permission: string) => permission === 'documents.view')
    const router = createAppRouter(createMemoryHistory())

    await router.push('/vulnerability/reports')

    expect(router.currentRoute.value.name).toBe('vulnerability-reports')
    expect(permissions.has).toHaveBeenCalledWith('documents.view')
  })

  it('does not serve the retired portfolio summary route', () => {
    // The portfolio breakdown is embedded in the summary screen and no
    // navigation element linked the standalone route (ADR-79).
    const router = createAppRouter(createMemoryHistory())

    expect(router.getRoutes().map((route) => route.path)).not.toContain('/portfolio-summary')
    expect(router.getRoutes().map((route) => route.name)).not.toContain('risk-portfolio-summary')
    expect(router.resolve('/portfolio-summary').matched).toHaveLength(0)
  })

  it('redirects to password change when the backend requires it', async () => {
    sessionMock.authenticated = true
    sessionMock.mustChangePassword = true
    const router = createAppRouter(createMemoryHistory())

    await router.push('/documents')

    expect(router.currentRoute.value.name).toBe('change-password')
  })

  it('does not redirect the password-change route to itself', async () => {
    sessionMock.authenticated = true
    sessionMock.mustChangePassword = true
    const router = createAppRouter(createMemoryHistory())

    await router.push('/change-password')

    expect(router.currentRoute.value.name).toBe('change-password')
  })

  it('restores the session before making a decision', async () => {
    sessionMock.restored = false
    sessionMock.authenticated = true
    permissions.has.mockImplementation((permission: string) => permission === 'documents.view')
    const router = createAppRouter(createMemoryHistory())

    await router.push('/documents')

    expect(sessionMock.restoreSession).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('documents')
  })

  it('requires a session to change the password', async () => {
    const router = createAppRouter(createMemoryHistory())

    await router.push('/change-password')

    expect(router.currentRoute.value.name).toBe('login')
  })

  it('clears the session and returns to sign-in on a 401', async () => {
    sessionMock.authenticated = true
    const router = createAppRouter(createMemoryHistory())
    await router.push('/documents')

    await mocks.handler?.()

    expect(sessionMock.clearSession).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('login')
  })

  it('opens the organization page with its management permission', async () => {
    sessionMock.authenticated = true
    permissions.has.mockImplementation(
      (permission: string) => permission === 'organization.manage',
    )
    const router = createAppRouter(createMemoryHistory())

    await router.push('/organization')

    expect(permissions.load).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('organization')
  })

  it('redirects to home without the organization management permission', async () => {
    sessionMock.authenticated = true
    permissions.has.mockImplementation(
      (permission: string) => permission === 'documents.view',
    )
    const router = createAppRouter(createMemoryHistory())

    await router.push('/organization')

    expect(router.currentRoute.value.name).toBe('home')
  })

  it('does not bypass password change on the organization page', async () => {
    sessionMock.authenticated = true
    sessionMock.mustChangePassword = true
    permissions.has.mockImplementation(
      (permission: string) => permission === 'organization.manage',
    )
    const router = createAppRouter(createMemoryHistory())

    await router.push('/organization')

    expect(router.currentRoute.value.name).toBe('change-password')
  })

  it('opens the users page with its management permission', async () => {
    sessionMock.authenticated = true
    permissions.has.mockImplementation(
      (permission: string) => permission === 'users.manage',
    )
    const router = createAppRouter(createMemoryHistory())

    await router.push('/users')

    expect(permissions.load).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('users')
  })

  it('redirects to home without the users management permission', async () => {
    sessionMock.authenticated = true
    permissions.has.mockImplementation(
      (permission: string) => permission === 'documents.view',
    )
    const router = createAppRouter(createMemoryHistory())

    await router.push('/users')

    expect(router.currentRoute.value.name).toBe('home')
  })
})
