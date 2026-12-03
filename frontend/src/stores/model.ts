import { defineStore } from 'pinia'
import { ref } from 'vue'

import { apiClient, ApiError, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'

export type EngineConfiguration = components['schemas']['ConfiguracionMotorResource']
export type EngineModel = components['schemas']['ModeloMotorResource']

/**
 * Scope of the configuration.
 *
 * `usuario` is the personal preference; `organizacion` is the team policy,
 * editable by users with `model_configuration.edit` (HU-04, SP-01).
 */
export type ConfigurationScope = 'usuario' | 'organizacion'

/** Configuration values submitted to the API. Wire field names are intentional. */
export type ConfigurationToSave = {
  ambito: ConfigurationScope
  modelo: string
  ventana_contexto: number
  overlap_paginas: number
  temperatura: number
}

/**
 * Result of a store action.
 *
 * `code` is the machine-readable identifier returned by the API
 * (`prohibido`, `modelo_desconocido`, `ventana_de_contexto_invalida`,
 * `temperatura_fuera_de_rango`, `solapamiento_invalido`,
 * `modo_ejecucion_invalido`, ...). **The view branches on this, not on the
 * text**: the message is for the user and the code is for the machine.
 */
export type ActionResult =
  | { ok: true; message: string; configuracion: EngineConfiguration | null }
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
  return { ok: false, code: 'error_desconocido', status: 0, message: MESSAGE_WITHOUT_CODE }
}

/**
 * AI engine configuration (HU-04).
 *
 * The screen is `/model` and is protected by `model_configuration.view`. Its three
 * endpoints are:
 *
 * - `GET /api/v1/configuration/model`: the **effective** configuration, with
 *   the source of each value (`usuario`, `organizacion`, or `default`).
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
  const configuracion = ref<EngineConfiguration | null>(null)
  /** Organization configuration, when requested for that scope. */
  const configuracionDeOrganizacion = ref<EngineConfiguration | null>(null)
  /** Model catalog. */
  const modelos = ref<EngineModel[]>([])
  /** Whether the configuration has been loaded. */
  const cargados = ref(false)
  const cargando = ref(false)
  /** API error message, if loading failed. Displayed by the screen. */
  const error = ref<string | null>(null)

  let enCurso: Promise<void> | null = null

  /**
   * Loads the effective configuration and model catalog.
   *
   * **Not cached between visits**: team configuration can change without
   * notice, and the next analysis must use the latest values (CA-09). Only
   * duplicate in-flight requests are avoided.
   */
  async function cargar(): Promise<void> {
    if (enCurso !== null) {
      await enCurso
      return
    }

    cargando.value = true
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
        configuracion.value = currentConfiguration.data?.data ?? null
        modelos.value = modelCatalog.data?.data ?? []
        cargados.value = true
      } catch (failure) {
        error.value =
          failure instanceof ApiError
            ? failure.detail
            : 'The engine configuration could not be loaded. Check the connection and try again.'
      } finally {
        cargando.value = false
        enCurso = null
      }
    })()

    enCurso = request
    await request
  }

  /**
   * Loads the **organization** configuration.
   *
   * The screen requests it when the user selects the organization scope;
   * otherwise, the team tab would show the viewer's personal values.
   */
  async function cargarDeOrganizacion(): Promise<void> {
    try {
      const resultado = await apiClient.GET('/api/v1/configuration/model', {
        params: { query: { scope: 'organization' } },
      })
      if (!resultado.response.ok) {
        throw errorFromResponse(resultado.error, resultado.response.status)
      }
      configuracionDeOrganizacion.value = resultado.data?.data ?? null
    } catch (failure) {
      configuracionDeOrganizacion.value = null
      error.value =
        failure instanceof ApiError
          ? failure.detail
          : 'The organization configuration could not be loaded. Check the connection and try again.'
    }
  }

  /** Saves configuration for the requested scope. */
  async function guardar(datos: ConfigurationToSave): Promise<ActionResult> {
    try {
      const resultado = await apiClient.PUT('/api/v1/configuration/model', {
        body: {
          scope: datos.ambito === 'organizacion' ? 'organization' : 'user',
          model: datos.modelo,
          execution_mode: 'browser_local',
          context_window: datos.ventana_contexto,
          overlap_pages: datos.overlap_paginas,
          temperature: datos.temperatura,
        },
      })
      if (!resultado.response.ok) {
        throw errorFromResponse(resultado.error, resultado.response.status)
      }
      const guardada = resultado.data?.data ?? null
      configuracion.value = guardada
      if (datos.ambito === 'organizacion') {
        configuracionDeOrganizacion.value = guardada
      }
      return {
        ok: true,
        message: resultado.data?.message ?? 'Configuration saved',
        configuracion: guardada,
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
  async function borrarPersonal(): Promise<ActionResult> {
    try {
      const resultado = await apiClient.DELETE('/api/v1/configuration/model')
      if (!resultado.response.ok) {
        throw errorFromResponse(resultado.error, resultado.response.status)
      }
      configuracion.value = resultado.data?.data ?? null
      return {
        ok: true,
        message: resultado.data?.message ?? 'Personal configuration removed',
        configuracion: configuracion.value,
      }
    } catch (failure) {
      return mapFailureToResult(failure)
    }
  }

  function limpiar(): void {
    configuracion.value = null
    configuracionDeOrganizacion.value = null
    modelos.value = []
    cargados.value = false
    cargando.value = false
    error.value = null
    enCurso = null
  }

  return {
    configuracion,
    configuracionDeOrganizacion,
    modelos,
    cargados,
    cargando,
    error,
    cargar,
    cargarDeOrganizacion,
    guardar,
    borrarPersonal,
    limpiar,
  }
})
