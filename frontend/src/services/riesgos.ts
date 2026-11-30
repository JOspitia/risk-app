import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import type { components } from '@/api/types'

export type Riesgo = components['schemas']['app__adapters__http__schemas__riesgos__RiesgoResource']
export type RiesgoDetalle = components['schemas']['RiesgoDetalleResource']
export type ResumenRiesgos = components['schemas']['ResumenRiesgosResource']
export type HistorialRiesgo = components['schemas']['HistorialRiesgoResource']
export type GestionRiesgo = components['schemas']['GestionRiesgoRequest']

export type FiltrosRiesgos = {
  page?: number
  size?: number
  busqueda?: string
  estado?: string
  servicio?: string
  version_servicio?: string
}

export async function listarRiesgos(filtros: FiltrosRiesgos = {}) {
  const resultado = await cliente.GET('/api/v1/riesgos', { params: { query: filtros } })
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return {
    datos: resultado.data?.data ?? [],
    page: resultado.data?.page ?? 1,
    size: resultado.data?.size ?? filtros.size ?? 20,
    total: resultado.data?.total ?? 0,
  }
}

export async function obtenerResumenRiesgos(): Promise<ResumenRiesgos | null> {
  const resultado = await cliente.GET('/api/v1/riesgos/resumen')
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return resultado.data?.data ?? null
}

export async function listarSeguimientos(): Promise<Riesgo[]> {
  const resultado = await cliente.GET('/api/v1/riesgos/seguimientos')
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return resultado.data?.data ?? []
}

export async function listarAceptaciones(): Promise<Riesgo[]> {
  const resultado = await cliente.GET('/api/v1/riesgos/aceptaciones')
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return resultado.data?.data ?? []
}

export async function obtenerRiesgo(riesgoId: string): Promise<RiesgoDetalle | null> {
  const resultado = await cliente.GET('/api/v1/riesgos/{riesgo_id}', {
    params: { path: { riesgo_id: riesgoId } },
  })
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return resultado.data?.data ?? null
}

export async function actualizarRiesgo(riesgoId: string, cambios: GestionRiesgo): Promise<Riesgo | null> {
  const resultado = await cliente.PUT('/api/v1/riesgos/{riesgo_id}', {
    params: { path: { riesgo_id: riesgoId } },
    body: cambios,
  })
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return resultado.data?.data ?? null
}

export async function registrarSeguimiento(
  riesgoId: string,
  nota: string,
): Promise<HistorialRiesgo | null> {
  const resultado = await cliente.POST('/api/v1/riesgos/{riesgo_id}/seguimientos', {
    params: { path: { riesgo_id: riesgoId } },
    body: { nota },
  })
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return resultado.data?.data ?? null
}
