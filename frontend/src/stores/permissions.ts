import { defineStore } from 'pinia'
import { ref } from 'vue'

import { apiClient, ApiError, errorFromResponse } from '@/api/client'
import { supabase } from '@/api/supabase'

const CACHE_PREFIX = 'riskapp.offline-permissions.'

/**
 * Effective permissions for the current session.
 *
 * The backend resolves them through `GET /api/v1/permissions` for the role the
 * user has **in their active organization**. The frontend does not infer them
 * from the role name or hidden interface elements: **the backend decides what
 * the user can do** (ADR-12, ADR-17, HU-02 CA-06).
 *
 * This store exists for two reasons:
 *
 * 1. The router needs them **before** allowing navigation to a protected page;
 *    the use case remains responsible for authorization.
 * 2. The home page displays them to users who are not administrators.
 *
 * Permissions belong to the session and are cleared when it ends.
 */
export const usePermissionsStore = defineStore('permissions', () => {
  const permissions = ref<string[]>([])
  /** Permissions have already been fetched. */
  const loaded = ref(false)
  const loading = ref(false)
  /** API error message, displayed by the page. */
  const error = ref<string | null>(null)

  let inProgress: Promise<void> | null = null

  async function load(): Promise<void> {
    if (loaded.value) {
      return
    }
    if (inProgress !== null) {
      await inProgress
      return
    }

    loading.value = true
    error.value = null

    const request = (async () => {
      try {
        const result = await apiClient.GET('/api/v1/permissions')
        if (!result.response.ok) {
          throw errorFromResponse(result.error, result.response.status)
        }
        permissions.value = result.data?.data?.permissions ?? []
        loaded.value = true
        try {
          const { data } = await supabase.auth.getSession()
          const userId = data.session?.user.id
          if (userId !== undefined) {
            localStorage.setItem(`${CACHE_PREFIX}${userId}`, JSON.stringify(permissions.value))
          }
        } catch {
          // Permission loading succeeded; offline caching is best-effort.
        }
      } catch (failure) {
        let cached: unknown = null
        if (!navigator.onLine) {
          try {
            const { data } = await supabase.auth.getSession()
            const userId = data.session?.user.id
            if (userId !== undefined) {
              cached = JSON.parse(localStorage.getItem(`${CACHE_PREFIX}${userId}`) ?? 'null')
            }
          } catch {
            cached = null
          }
        }
        if (Array.isArray(cached) && cached.every((permission) => typeof permission === 'string')) {
          permissions.value = cached
          loaded.value = true
        } else {
          error.value =
            failure instanceof ApiError
              ? failure.detail
              : 'The permissions could not be loaded. Check the connection and try again.'
        }
      } finally {
        loading.value = false
        inProgress = null
      }
    })()

    inProgress = request
    await request
  }

  /** Return whether the permission is granted. */
  function has(permission: string): boolean {
    return permissions.value.includes(permission)
  }

  /** Clear permissions belonging to the session that just ended. */
  function clear(): void {
    permissions.value = []
    loaded.value = false
    loading.value = false
    error.value = null
    inProgress = null
    for (let index = localStorage.length - 1; index >= 0; index -= 1) {
      const key = localStorage.key(index)
      if (key?.startsWith(CACHE_PREFIX)) localStorage.removeItem(key)
    }
  }

  return { permissions, loaded, loading, error, load, has, clear }
})
