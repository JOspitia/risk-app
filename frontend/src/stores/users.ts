import { defineStore } from 'pinia'
import { ref } from 'vue'

import { apiClient, ApiError, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'

export type User = components['schemas']['UserResource']

// Pending backend OpenAPI integration: this store uses the English HU-03 contract,
// while the checked-in schema still describes the legacy Spanish user endpoints.
// Keep calls typed against the available schema; do not add a parallel contract here.

export type NewUserData = {
  first_name: string
  last_name: string
  second_last_name: string
  email: string
  role: string
  organization_id: string
}

export type ActionResult =
  | { ok: true; message: string; user: User | null }
  | { ok: false; code: string; status: number; message: string }

const UNKNOWN_ERROR_MESSAGE =
  'The operation could not be completed. Check the connection and try again.'

function toActionResult(error: unknown): ActionResult {
  if (error instanceof ApiError) {
    return {
      ok: false,
      code: error.code,
      status: error.status,
      message: error.detail,
    }
  }
  return { ok: false, code: 'unexpected_error', status: 0, message: UNKNOWN_ERROR_MESSAGE }
}

/** User administration for HU-03. The organization list is not paginated. */
export const useUsersStore = defineStore('users', () => {
  const users = ref<User[]>([])
  const loaded = ref(false)
  const loading = ref(false)
  const errorMessage = ref<string | null>(null)
  let inFlight: Promise<void> | null = null

  async function load(): Promise<void> {
    if (inFlight !== null) {
      await inFlight
      return
    }

    loading.value = true
    errorMessage.value = null
    const request = (async () => {
      try {
        const response = await apiClient.GET('/api/v1/users')
        if (!response.response.ok) {
          throw errorFromResponse(response.error, response.response.status)
        }
        users.value = response.data?.data ?? []
        loaded.value = true
      } catch (error) {
        errorMessage.value =
          error instanceof ApiError
            ? error.detail
            : 'The user list could not be loaded. Check the connection and try again.'
      } finally {
        loading.value = false
        inFlight = null
      }
    })()
    inFlight = request
    await request
  }

  async function create(data: NewUserData): Promise<ActionResult> {
    try {
      const response = await apiClient.POST('/api/v1/users', {
        body: {
          first_name: data.first_name,
          last_name: data.last_name,
          second_last_name: data.second_last_name === '' ? null : data.second_last_name,
          email: data.email,
          role: data.role,
          organization_id: data.organization_id,
        },
      })
      if (!response.response.ok) {
        throw errorFromResponse(response.error, response.response.status)
      }
      return {
        ok: true,
        message: response.data?.message ?? 'User created',
        user: response.data?.data ?? null,
      }
    } catch (error) {
      return toActionResult(error)
    }
  }

  async function updateRole(userId: string, role: string): Promise<ActionResult> {
    try {
      const response = await apiClient.PATCH('/api/v1/users/{user_id}', {
        params: { path: { user_id: userId } },
        body: { role },
      })
      if (!response.response.ok) {
        throw errorFromResponse(response.error, response.response.status)
      }
      return { ok: true, message: response.data?.message ?? 'User updated', user: response.data?.data ?? null }
    } catch (error) {
      return toActionResult(error)
    }
  }

  async function updateStatus(userId: string, active: boolean): Promise<ActionResult> {
    try {
      const response = await apiClient.PATCH('/api/v1/users/{user_id}', {
        params: { path: { user_id: userId } },
        body: { active },
      })
      if (!response.response.ok) {
        throw errorFromResponse(response.error, response.response.status)
      }
      return { ok: true, message: response.data?.message ?? 'User updated', user: response.data?.data ?? null }
    } catch (error) {
      return toActionResult(error)
    }
  }

  async function resendCredentials(userId: string): Promise<ActionResult> {
    try {
      const response = await apiClient.POST('/api/v1/users/{user_id}/credentials', {
        params: { path: { user_id: userId } },
      })
      if (!response.response.ok) {
        throw errorFromResponse(response.error, response.response.status)
      }
      return { ok: true, message: response.data?.message ?? 'Credentials resent', user: response.data?.data ?? null }
    } catch (error) {
      return toActionResult(error)
    }
  }

  function replace(user: User): void {
    users.value = users.value.map((current) => (current.id === user.id ? user : current))
  }

  function clear(): void {
    users.value = []
    loaded.value = false
    loading.value = false
    errorMessage.value = null
    inFlight = null
  }

  return {
    users,
    loaded,
    loading,
    errorMessage,
    load,
    create,
    updateRole,
    updateStatus,
    resendCredentials,
    replace,
    clear,
  }
})
