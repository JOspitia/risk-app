import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * HU-03 user-administration screen tests.
 *
 * Verify the visible behavior: listing users and their roles/status, creation,
 * role changes, deactivation, and credential resend. The store tests cover the
 * API contract.
 *
 * The session store is mocked to provide the administrator's organization and
 * ID. The other stores are real, with API requests intercepted.
 */
const session = vi.hoisted(() => ({
  profile: {
    id: '8f3c0000-0000-0000-0000-000000000000',
    first_name: 'Ana',
    last_name: 'Restrepo',
    second_last_name: null,
    display_name: 'Ana Restrepo Duque',
    role: 'admin',
    organization_id: 'c41a0000-0000-4000-8000-000000000000',
    must_change_password: false,
  },
}))

vi.mock('@/stores/session', () => ({
  useSessionStore: () => session,
}))

import { setToken } from '@/api/client'
import UsersView from '@/views/UsersView.vue'

const USER = {
  id: 'b21e0000-0000-0000-0000-000000000000',
  first_name: 'Luis',
  last_name: 'Ramirez',
  second_last_name: 'Osorio',
  display_name: 'Luis Ramirez Osorio',
  email: 'luis@example.com',
  role: 'analyst',
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  must_change_password: true,
  active: true,
}

const ORGANIZATION = 'c41a0000-0000-4000-8000-000000000000'

/** The current user's account, which cannot be downgraded. */
const SESSION_USER_ID = '8f3c0000-0000-0000-0000-000000000000'

const SESSION_USER = {
  ...USER,
  id: SESSION_USER_ID,
  first_name: 'Ana',
  last_name: 'Restrepo',
  second_last_name: null,
  display_name: 'Ana Restrepo Duque',
  email: 'ana@example.com',
  role: 'admin',
  must_change_password: false,
}

function envelope(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status: status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function envelopeUsers(users: unknown[] = [USER]): Response {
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

function envelopeCatalogo(): Response {
  return envelope(
    {
      success: true,
      message: 'Catalog retrieved',
      data: {
        effective_permissions: ['users.manage'],
        roles: [
          {
            key: 'admin',
            name: 'Administrator',
            description: 'Manages the organization',
            is_system: true,
            permissions: ['users.manage'],
          },
          {
            key: 'analyst',
            name: 'Analyst',
            description: 'Analyzes documents',
            is_system: true,
            permissions: ['documents.view'],
          },
        ],
      },
      errors: null,
      timestamp: '2026-11-28T12:00:00Z',
    },
    200,
  )
}

function envelopeError(message: string, code: string, status: number): Response {
  return envelope(
    {
      success: false,
      message: message,
      data: null,
      errors: [{ codigo: code, detalle: message }],
      timestamp: '2026-11-28T12:00:00Z',
    },
    status,
  )
}

describe('UsersView', () => {
  let requests: Request[] = []
  /** Request bodies, stored to avoid reading each body more than once. */
  let requestBodies: Record<string, unknown>[] = []
  /** User-list response; changed to cover the empty state. */
  let listResponse: () => Response
  /** User-creation response. */
  let createResponse: () => Response
  /** User-update response. */
  let updateResponse: (body: Record<string, unknown>) => Response

  beforeEach(() => {
    setActivePinia(createPinia())
    setToken('token-de-prueba')
    requests = []
    requestBodies = []
    listResponse = () => envelopeUsers()
    createResponse = () =>
      envelope(
        {
          success: true,
          message: 'User created. Credentials were sent by email.',
          data: USER,
          errors: null,
          timestamp: '2026-11-28T12:00:00Z',
        },
        201,
      )
    updateResponse = (body) =>
      envelope(
        {
          success: true,
          message: 'User updated',
          data: {
            ...USER,
            role: (body['role'] as string | undefined) ?? USER.role,
            active: (body['active'] as boolean | undefined) ?? USER.active,
          },
          errors: null,
          timestamp: '2026-11-28T12:00:00Z',
        },
        200,
      )

    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        const url = request.url
        if (request.method === 'GET' && url.includes('/api/v1/roles')) {
          return envelopeCatalogo()
        }
        if (request.method === 'GET' && url.includes('/api/v1/users')) {
          return listResponse()
        }
        // Credential resend must be matched before user creation: both use POST.
        if (request.method === 'POST' && url.includes('/credentials')) {
          return envelope(
            {
              success: true,
              message: 'Credentials resent',
              data: { ...USER, must_change_password: true },
              errors: null,
              timestamp: '2026-11-28T12:00:00Z',
            },
            200,
          )
        }
        if (request.method === 'PATCH') {
          const body = JSON.parse(await request.text()) as Record<string, unknown>
          requestBodies.push(body)
          return updateResponse(body)
        }
        if (request.method === 'POST') {
          const body = JSON.parse(await request.text()) as Record<string, unknown>
          requestBodies.push(body)
          return createResponse()
        }
        return envelopeError('Unstubbed route', 'unexpected_error', 500)
      }),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    setToken(null)
  })

  async function mountView() {
    const wrapper = mount(UsersView)
    await flushPromises()
    return wrapper
  }

  /** Fill and submit the user-creation form. */
  async function submitCreationForm(wrapper: VueWrapper) {
    await wrapper.find('#new-user').trigger('click')
    await wrapper.find('#first-name').setValue('Luis')
    await wrapper.find('#last-name').setValue('Ramirez')
    await wrapper.find('#email').setValue('luis@example.com')
    await wrapper.find('#role').setValue('analyst')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
  }

  it('lists users with their roles and status', async () => {
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Luis Ramirez Osorio')
    expect(wrapper.text()).toContain('luis@example.com')
    expect(wrapper.text()).toContain('Active')
    expect(wrapper.text()).toContain('Change required')
    const selector = wrapper.find(`#role-${USER.id}`).element as HTMLSelectElement
    expect(selector.value).toBe('analyst')
  })

  it('shows an empty state when the organization has no users', async () => {
    listResponse = () => envelopeUsers([])

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('There are no users in the organization yet')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('does not request a password and submits the administrator organization', async () => {
    const wrapper = await mountView()

    await submitCreationForm(wrapper)

    expect(wrapper.find('input[type="password"]').exists()).toBe(false)
    const request = requests.find(
      (p) => p.method === 'POST' && p.url.endsWith('/api/v1/users'),
    )
    expect(request).toBeDefined()
    expect(requestBodies[0]).toEqual({
      first_name: 'Luis',
      last_name: 'Ramirez',
      second_last_name: null,
      email: 'luis@example.com',
      role: 'analyst',
      organization_id: ORGANIZATION,
    })
  })

  it('shows a duplicate email error on the email field', async () => {
    createResponse = () => envelopeError('A user with that email already exists', 'duplicate_email', 409)

    const wrapper = await mountView()
    await submitCreationForm(wrapper)

    expect(wrapper.find('#email-error').text()).toContain(
      'A user with that email already exists',
    )
  })

  it('explains that the account exists after email failure and reloads the list', async () => {
    createResponse = () =>
      envelopeError(
        'The user account was created, but the credential email could not be sent. Resend the credential to the user.',
        'notification_failed',
        500,
      )

    const wrapper = await mountView()
    await submitCreationForm(wrapper)

    expect(wrapper.text()).toContain('could not be sent')
    const listRequests = requests.filter(
      (p) => p.method === 'GET' && p.url.includes('/api/v1/users'),
    )
    expect(listRequests).toHaveLength(2)
  })

  it('saves the role change and displays the new role', async () => {
    const wrapper = await mountView()

    await wrapper.find(`#role-${USER.id}`).setValue('admin')
    await flushPromises()

    expect(requestBodies[0]).toEqual({ role: 'admin' })
    const selector = wrapper.find(`#role-${USER.id}`).element as HTMLSelectElement
    expect(selector.value).toBe('admin')
  })

  it('deactivation and reactivation update the account status', async () => {
    const wrapper = await mountView()

    await wrapper.find(`#deactivate-${USER.id}`).trigger('click')
    await flushPromises()
    await wrapper.find('#confirm-deactivation').trigger('click')
    await flushPromises()

    expect(requestBodies[0]).toEqual({ active: false })
    expect(wrapper.text()).toContain('Inactive')

    await wrapper.find(`#reactivate-${USER.id}`).trigger('click')
    await flushPromises()

    expect(requestBodies[1]).toEqual({ active: true })
    expect(wrapper.text()).toContain('Active')
  })

  it('cannot deactivate the last administrator and displays the reason', async () => {
    updateResponse = () =>
      envelopeError(
        'The organization cannot be left without an active administrator',
        'last_administrator',
        422,
      )

    const wrapper = await mountView()
    await wrapper.find(`#deactivate-${USER.id}`).trigger('click')
    await flushPromises()
    await wrapper.find('#confirm-deactivation').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain(
      'The organization cannot be left without an active administrator',
    )
  })

  it('confirms that the credential was resent by email', async () => {
    const wrapper = await mountView()

    await wrapper.find(`#resend-credentials-${USER.id}`).trigger('click')
    await flushPromises()

    const request = requests.find((p) => p.url.includes('/credentials'))
    expect(request?.url).toContain(USER.id)
    expect(wrapper.text()).toContain('Credentials resent')
  })

  it('keeps the user on the page and displays a 403 error', async () => {
    listResponse = () =>
      envelopeError(
        "Missing required permission 'users.manage'",
        'forbidden',
        403,
      )

    const wrapper = await mountView()

    expect(wrapper.text()).toContain("Missing required permission 'users.manage'")
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    // An error must not leave the loading state stuck on screen.
    expect(wrapper.text()).not.toContain('Loading...')
  })

  it('an administrator cannot downgrade themselves and the row reverts to the current role', async () => {
    listResponse = () => envelopeUsers([SESSION_USER])
    updateResponse = () =>
      envelopeError(
        'An administrator cannot change their own role to one with fewer permissions',
        'self_role_change',
        422,
      )

    const wrapper = await mountView()
    await wrapper.find(`#role-${SESSION_USER_ID}`).setValue('analyst')
    await flushPromises()

    expect(wrapper.text()).toContain(
      'An administrator cannot change their own role to one with fewer permissions',
    )
    const selector = wrapper.find(`#role-${SESSION_USER_ID}`).element as HTMLSelectElement
    expect(selector.value).toBe('admin')
  })
})
