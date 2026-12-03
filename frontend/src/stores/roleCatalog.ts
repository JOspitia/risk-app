import { defineStore } from 'pinia'
import { ref } from 'vue'

import { apiClient, ApiError, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'

export type Role = components['schemas']['RoleResource']

/**
 * The role and permission catalog.
 *
 * `GET /api/v1/roles` returns this catalog. It requires `organization.manage` (HU-02,
 * section 7.3) and includes:
 *
 * 1. Catalog roles and the permissions granted to each one, displayed on the organization page.
 * 2. The caller's **effective permissions**, resolved from `organizaciones_miembros` (HU-02 CA-06),
 *    never supplied in the request or a header.
 */
export const useRoleCatalogStore = defineStore('role-catalog', () => {
  const roles = ref<Role[]>([])
  const effectivePermissions = ref<string[]>([])
  /** The catalog has already been loaded. */
  const loaded = ref(false)
  const loading = ref(false)
  const error = ref<string | null>(null)

  let inFlight: Promise<void> | null = null

  /**
   * Load the role catalog.
   *
   * **Do not cache across visits**: another organization member may edit the
   * catalog, and permission changes must appear immediately (HU-02 EC-03).
   * Only deduplicate in-flight requests.
   */
  async function load(): Promise<void> {
    if (inFlight !== null) {
      await inFlight
      return
    }

    loading.value = true
    error.value = null

    const request = (async () => {
      try {
        const result = await apiClient.GET('/api/v1/roles')
        if (!result.response.ok) {
          throw errorFromResponse(result.error, result.response.status)
        }
        roles.value = result.data?.data?.roles ?? []
        effectivePermissions.value =
          result.data?.data?.effective_permissions ?? []
        loaded.value = true
      } catch (failure) {
        roles.value = []
        effectivePermissions.value = []
        error.value =
          failure instanceof ApiError
            ? failure.detail
            : 'The role catalog could not be loaded. Check the connection and try again.'
      } finally {
        loading.value = false
        inFlight = null
      }
    })()

    inFlight = request
    await request
  }

  function clear(): void {
    roles.value = []
    effectivePermissions.value = []
    loaded.value = false
    loading.value = false
    error.value = null
    inFlight = null
  }

  return {
    roles,
    effectivePermissions,
    loaded,
    loading,
    error,
    load,
    clear,
  }
})
