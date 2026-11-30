import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import { supabase } from '@/api/supabase'
import type { components } from '@/api/types'

export type RespuestaRiesgo = components['schemas']['RespuestaRiesgoResource']
export type RespuestaPentest = components['schemas']['RespuestaPentestResource']

export async function subirRespuestaRiesgo(riesgoId: string, archivo: File): Promise<void> {
  if (archivo.type !== 'application/pdf' || archivo.size < 1 || archivo.size > 50 * 1024 * 1024) {
    throw new Error('Choose a PDF file up to 50 MB.')
  }
  const firma = new Uint8Array(await archivo.slice(0, 5).arrayBuffer())
  if (new TextDecoder().decode(firma) !== '%PDF-') {
    throw new Error('The selected file is not a valid PDF.')
  }
  const sesion = await supabase.auth.getUser()
  if (sesion.error || !sesion.data.user) throw new Error('Your session has expired. Sign in again.')
  const objeto = crypto.randomUUID()
  const ruta = `${sesion.data.user.id}/${riesgoId}/${objeto}.pdf`
  const subida = await supabase.storage.from('respuestas').upload(ruta, archivo, {
    contentType: 'application/pdf',
    upsert: false,
  })
  if (subida.error) throw new Error('The response PDF could not be uploaded to private storage.')
  const registro = await cliente.POST('/api/v1/riesgos/{riesgo_id}/respuestas', {
    params: { path: { riesgo_id: riesgoId } },
    body: { ruta_archivo: ruta, nombre_archivo: archivo.name, tamano_bytes: archivo.size },
  })
  if (!registro.response.ok) throw errorDeLaRespuesta(registro.error, registro.response.status)
}

export async function listarRespuestasRiesgo(riesgoId: string): Promise<RespuestaRiesgo[]> {
  const respuesta = await cliente.GET('/api/v1/riesgos/{riesgo_id}/respuestas', {
    params: { path: { riesgo_id: riesgoId } },
  })
  if (!respuesta.response.ok) throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
  return respuesta.data?.data ?? []
}

export async function subirRespuestaPentest(documentoId: string, archivo: File): Promise<void> {
  if (archivo.type !== 'application/pdf' || archivo.size < 1 || archivo.size > 50 * 1024 * 1024) {
    throw new Error('Choose a PDF file up to 50 MB.')
  }
  const firma = new Uint8Array(await archivo.slice(0, 5).arrayBuffer())
  if (new TextDecoder().decode(firma) !== '%PDF-') {
    throw new Error('The selected file is not a valid PDF.')
  }
  const sesion = await supabase.auth.getUser()
  if (sesion.error || !sesion.data.user) throw new Error('Your session has expired. Sign in again.')
  const ruta = `${sesion.data.user.id}/pentest/${documentoId}/${crypto.randomUUID()}.pdf`
  const subida = await supabase.storage.from('respuestas').upload(ruta, archivo, {
    contentType: 'application/pdf',
    upsert: false,
  })
  if (subida.error) throw new Error('The response PDF could not be uploaded to private storage.')
  const registro = await cliente.POST('/api/v1/riesgos/pentest/{documento_id}/archivos-respuesta', {
    params: { path: { documento_id: documentoId } },
    body: { ruta_archivo: ruta, nombre_archivo: archivo.name, tamano_bytes: archivo.size },
  })
  if (!registro.response.ok) throw errorDeLaRespuesta(registro.error, registro.response.status)
}

export async function listarArchivosRespuestaPentest(documentoId: string): Promise<RespuestaRiesgo[]> {
  const respuesta = await cliente.GET('/api/v1/riesgos/pentest/{documento_id}/archivos-respuesta', {
    params: { path: { documento_id: documentoId } },
  })
  if (!respuesta.response.ok) throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
  return respuesta.data?.data ?? []
}

export async function listarRespuestasPentest(documentoId: string): Promise<RespuestaPentest[]> {
  const respuesta = await cliente.GET('/api/v1/riesgos/pentest/{documento_id}/respuestas', {
    params: { path: { documento_id: documentoId } },
  })
  if (!respuesta.response.ok) throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
  return respuesta.data?.data ?? []
}

export async function abrirRespuestaRiesgo(ruta: string): Promise<string> {
  const resultado = await supabase.storage.from('respuestas').createSignedUrl(ruta, 3600)
  if (resultado.error || !resultado.data.signedUrl) {
    throw new Error('Could not create a private link for this response PDF.')
  }
  return resultado.data.signedUrl
}
