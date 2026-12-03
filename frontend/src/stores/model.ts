import { defineStore } from 'pinia'
import { ref } from 'vue'

import { apiClient, ApiError, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'

export type EngineConfiguration = components['schemas']['EngineConfigurationResource']
export type EngineModel = components['schemas']['EngineModelResource']

/**
 * Scope of the configuration.
 *
 * `user` is the personal preference; `organization` is the team policy,
 * editable by users with `model_configuration.edit` (HU-04, SP-01).
 */
export type ConfigurationScope = 'user' | 'organization'

/** Configuration values submitted to the API. Wire field names are intentional. */
export type ConfigurationToSave = {
  scope: ConfigurationScope
  model: string
  context_window: number
  overlap_pages: number
  temperature: number
}

/**
 * Result of a store action.
 *
 * `code` is the machine-readable identifier returned by the API
 * (`forbidden`, `unknown_model`, `invalid_context_window`,
 * `temperature_out_of_range`, `invalid_overlap`,
 * `invalid_execution_mode`, ...). **The view branches on this, not on the
 * text**: the message is for the user and the code is for the machine.
 */
export type ActionResult =
  | { ok: true; message: string; configuration: EngineConfiguration | null }
  | { ok: false; code: string; status: number; message: string }

/** Fallback message for a failure without a machine-readable code. */
const MESSAGE_WITHOUT_CODE =
  'The operation could not be completed. Check the connection and try again.'

function mapFailureToResult(error: unknown): ActionResult {
  if (error instanceof ApiError) {
    return {
      ok: false,
      code: error.code,
      status: error.status,
      message: error.detail,
    }
  }
  return { ok: false, code: 'unexpected_error', status: 0, message: MESSAGE_WITHOUT_CODE }
}

/**
 * AI engine configuration (HU-04).
 *
 * The screen is `/model` and is protected by `model_configuration.view`. Its three
 * endpoints are:
 *
 * - `GET /api/v1/configuration/model`: the **effective** configuration, with
 *   the source of each value (`user`, `organization`, or `default`).
 * - `GET /api/v1/configuration/models`: the model catalog, including
 *   estimated VRAM. The backend validates it and the browser displays it.
 * - `PUT /api/v1/configuration/model`: saves the configuration. The backend
 *   **derives** the chunk size and ignores a value sent by the client.
 *
 * Form state (the selected model and slider values) **does not live here**;
 * it belongs to the screen. This store holds data returned by the server.
 */
export const useModelStore = defineStore('model', () => {
  /** Effective configuration: personal, organization, or defaults. */
  const configuration = ref<EngineConfiguration | null>(null)
  /** Organization configuration, when requested for that scope. */
  const organizationConfiguration = ref<EngineConfiguration | null>(null)
  /** Model catalog. */
  const models = ref<EngineModel[]>([])
  /** Whether the configuration has been loaded. */
  const loaded = ref(false)
  const loading = ref(false)
  /** API error message, if loading failed. Displayed by the screen. */
  const error = ref<string | null>(null)

  let inProgress: Promise<void> | null = null

  /**
   * Loads the effective configuration and model catalog.
   *
   * **Not cached between visits**: team configuration can change without
   * notice, and the next analysis must use the latest values (CA-09). Only
   * duplicate in-flight requests are avoided.
   */
  async function load(): Promise<void> {
    if (inProgress !== null) {
      await inProgress
      return
    }

    loading.value = true
    error.value = null

    const request = (async () => {
      try {
        const [currentConfiguration, modelCatalog] = await Promise.all([
          apiClient.GET('/api/v1/configuration/model'),
          apiClient.GET('/api/v1/configuration/models'),
        ])
        if (!currentConfiguration.response.ok) {
          throw errorFromResponse(
            currentConfiguration.error,
            currentConfiguration.response.status,
          )
        }
        if (!modelCatalog.response.ok) {
          throw errorFromResponse(modelCatalog.error, modelCatalog.response.status)
        }
        configuration.value = currentConfiguration.data?.data ?? null
        models.value = modelCatalog.data?.data ?? []
        loaded.value = true
      } catch (failure) {
        error.value =
          failure instanceof ApiError
            ? failure.detail
            : 'The engine configuration could not be loaded. Check the connection and try again.'
      } finally {
        loading.value = false
        inProgress = null
      }
    })()

    inProgress = request
    await request
  }

  /**
   * Loads the **organization** configuration.
   *
   * The screen requests it when the user selects the organization scope;
   * otherwise, the team tab would show the viewer's personal values.
   */
  async function loadOrganization(): Promise<void> {
    try {
      const result = await apiClient.GET('/api/v1/configuration/model', {
        params: { query: { scope: 'organization' } },
      })
      if (!result.response.ok) {
        throw errorFromResponse(result.error, result.response.status)
      }
      organizationConfiguration.value = result.data?.data ?? null
    } catch (failure) {
      organizationConfiguration.value = null
      error.value =
        failure instanceof ApiError
          ? failure.detail
          : 'The organization configuration could not be loaded. Check the connection and try again.'
    }
  }

  /** Saves configuration for the requested scope. */
  async function save(data: ConfigurationToSave): Promise<ActionResult> {
    try {
      const result = await apiClient.PUT('/api/v1/configuration/model', {
        body: {
          scope: data.scope === 'organization' ? 'organization' : 'user',
          model: data.model,
          execution_mode: 'browser_local',
          context_window: data.context_window,
          overlap_pages: data.overlap_pages,
          temperature: data.temperature,
        },
      })
      if (!result.response.ok) {
        throw errorFromResponse(result.error, result.response.status)
      }
      const saved = result.data?.data ?? null
      configuration.value = saved
      if (data.scope === 'organization') {
        organizationConfiguration.value = saved
      }
      return {
        ok: true,
        message: result.data?.message ?? 'Configuration saved',
        configuration: saved,
      }
    } catch (failure) {
      return mapFailureToResult(failure)
    }
  }

  /**
   * Deletes the personal configuration.
   *
   * Deletion is explicit: after deleting it, the organization configuration
   * applies again (CA-04).
   */
  async function deletePersonal(): Promise<ActionResult> {
    try {
      const result = await apiClient.DELETE('/api/v1/configuration/model')
      if (!result.response.ok) {
        throw errorFromResponse(result.error, result.response.status)
      }
      configuration.value = result.data?.data ?? null
      return {
        ok: true,
        message: result.data?.message ?? 'Personal configuration removed',
        configuration: configuration.value,
      }
    } catch (failure) {
      return mapFailureToResult(failure)
    }
  }

  function clear(): void {
    configuration.value = null
    organizationConfiguration.value = null
    models.value = []
    loaded.value = false
    loading.value = false
    error.value = null
    inProgress = null
  }

  return {
    configuration,
    organizationConfiguration,
    models,
    loaded,
    loading,
    error,
    load,
    loadOrganization,
    save,
    deletePersonal,
    clear,
  }
})
