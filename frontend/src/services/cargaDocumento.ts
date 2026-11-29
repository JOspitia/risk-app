import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import type { components } from '@/api/types'
import { supabase } from '@/api/supabase'

GlobalWorkerOptions.workerSrc = pdfWorker

const TAMANO_MAXIMO_BYTES = 50 * 1024 * 1024

/**
 * Intentos de subida.
 *
 * El fallo de red es transitorio (SP-04): se reintenta una vez antes de
 * rendirse. La espera entre intentos es corta, para no congelar la pantalla.
 */
const INTENTOS_DE_SUBIDA = 2
const ESPERA_ENTRE_INTENTOS_MS = 250

export type MetadatosPdf = {
  nombre: string
  tamanoBytes: number
  hashSha256: string
  paginas: number
}

export class ErrorArchivo extends Error {
  constructor(mensaje: string) {
    super(mensaje)
    this.name = 'ErrorArchivo'
  }
}

/**
 * El documento ya existe.
 *
 * El backend responde 409 con el id del documento que ya tiene el mismo
 * contenido. La persona decide: sigue con ese documento o sube otro archivo
 * (SP-03).
 */
export class ErrorDocumentoDuplicado extends Error {
  readonly documentoExistenteId: string

  constructor(mensaje: string, documentoExistenteId: string) {
    super(mensaje)
    this.name = 'ErrorDocumentoDuplicado'
    this.documentoExistenteId = documentoExistenteId
  }
}

export async function validarYLeerPdf(archivo: File): Promise<MetadatosPdf> {
  if (archivo.size > TAMANO_MAXIMO_BYTES) {
    throw new ErrorArchivo('El archivo supera el limite de 50 MB.')
  }
  if (archivo.size === 0) {
    throw new ErrorArchivo('El archivo esta vacio.')
  }

  const cabecera = new Uint8Array(await archivo.slice(0, 5).arrayBuffer())
  if (new TextDecoder().decode(cabecera) !== '%PDF-') {
    throw new ErrorArchivo('El archivo no tiene la firma de un PDF valido.')
  }

  const contenido = await archivo.arrayBuffer()
  const hash = await crypto.subtle.digest('SHA-256', contenido)
  const hashSha256 = [...new Uint8Array(hash)]
    .map((byte) => byte.toString(16).padStart(2, '0'))
    .join('')

  const tarea = getDocument({ data: new Uint8Array(contenido) })
  try {
    const pdf = await tarea.promise
    if (pdf.numPages < 1) {
      throw new ErrorArchivo('El PDF no contiene paginas para analizar.')
    }
    return {
      // El nombre va como metadato, nunca como nombre de objeto: se quitan los
      // separadores de ruta y las secuencias `..`, igual que hace el backend,
      // que es la autoridad (CE-01).
      nombre: [...archivo.name.replace(/[\\/]+/g, '').replace(/\.{2,}/g, '')]
        .filter((caracter) => {
          const codigo = caracter.charCodeAt(0)
          return codigo >= 32 && codigo !== 127
        })
        .join('')
        .trim()
        .slice(0, 255) || 'documento.pdf',
      tamanoBytes: archivo.size,
      hashSha256,
      paginas: pdf.numPages,
    }
  } catch (error) {
    if (error instanceof ErrorArchivo) throw error
    const nombreError =
      typeof error === 'object' && error !== null && 'name' in error
        ? String(error.name)
        : ''
    if (nombreError === 'PasswordException') {
      throw new ErrorArchivo('El PDF esta protegido con contrasena y no se puede procesar.')
    }
    if (nombreError === 'InvalidPDFException') {
      throw new ErrorArchivo('El archivo tiene firma PDF, pero su contenido no es valido o esta danado.')
    }
    throw new ErrorArchivo(
      'No se pudo leer el PDF en este navegador. Puede estar danado o el lector de PDF no pudo iniciarse.',
    )
  } finally {
    await tarea.destroy()
  }
}

/**
 * El id del documento que ya existe, si la API lo devuelve.
 *
 * El 409 del contenido repetido trae `data.documento_existente_id` en el
 * envelope de error.
 */
function documentoExistenteDe(error: unknown): string | null {
  if (typeof error !== 'object' || error === null) return null
  const data = (error as Record<string, unknown>)['data']
  if (typeof data !== 'object' || data === null) return null
  const id = (data as Record<string, unknown>)['documento_existente_id']
  return typeof id === 'string' && id !== '' ? id : null
}

export function crearDocumento(
  metadatos: MetadatosPdf,
): Promise<{
  documentoId: string
  ruta: string
}> {
  return (async () => {
    const resultado = await cliente.POST('/api/v1/documentos', {
      body: {
        nombre_archivo: metadatos.nombre,
        hash_sha256: metadatos.hashSha256,
        total_paginas: metadatos.paginas,
        tamano_bytes: metadatos.tamanoBytes,
        tipo_mime: 'application/pdf',
      },
    })
    if (!resultado.response.ok) {
      const error = errorDeLaRespuesta(resultado.error, resultado.response.status)
      const existente = documentoExistenteDe(resultado.error)
      if (existente !== null && resultado.response.status === 409) {
        throw new ErrorDocumentoDuplicado(error.message, existente)
      }
      throw error
    }
    const data = resultado.data?.data
    if (data == null) throw new Error('La API no devolvio el documento registrado.')
    return {
      documentoId: data.documento_id,
      ruta: data.ruta,
    }
  })()
}

/** Espera corta, para dar margen a la red sin congelar la pantalla. */
function esperar(milisegundos: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milisegundos))
}

/**
 * Lo negaron el permiso o la politica de Storage (SP-06).
 *
 * No es un fallo transitorio: reintentar solo vuelve a fallar, asi que no
 * pasa por el reintento automatico.
 */
class ErrorSubidaRechazada extends Error {
  constructor(mensaje: string) {
    super(mensaje)
    this.name = 'ErrorSubidaRechazada'
  }
}

/**
 * Sube el PDF directo a Storage.
 *
 * La API nunca recibe el contenido (CA-01): el SDK nativo adjunta el JWT de
 * la sesion y Storage evalua RLS.
 *
 * Se reintenta una vez: el fallo de red es transitorio (SP-04). El reintento
 * no registra otro documento, y tampoco pasa por la API.
 */
export async function subirPdfDirectamente(ruta: string, archivo: File): Promise<void> {
  for (let intento = 1; intento <= INTENTOS_DE_SUBIDA; intento += 1) {
    try {
      const resultado = await supabase.storage.from('documentos').upload(ruta, archivo, {
        contentType: 'application/pdf',
        // La ruta del objeto es siempre la misma, asi que la subida sobrescribe.
        // El reintento tiene que poder reemplazar el objeto que quedo a medias
        // o el que Storage guardo aunque la respuesta se perdiera (EC-06).
        upsert: true,
      })
      if (resultado.error) {
        const estado = resultado.error.status
        if (estado === 401 || estado === 403) {
          throw new ErrorSubidaRechazada(
            'El almacenamiento rechazo la carga: el permiso o la politica de Storage no permiten subir este archivo.',
          )
        }
        throw new Error(
          'No se pudo subir el PDF al almacenamiento. Verifica la conexión y reintenta.',
        )
      }
      return
    } catch (fallo) {
      if (fallo instanceof ErrorSubidaRechazada) throw fallo
      if (intento === INTENTOS_DE_SUBIDA) throw fallo
      await esperar(ESPERA_ENTRE_INTENTOS_MS)
    }
  }
}

export async function confirmarArchivo(documentoId: string): Promise<void> {
  const resultado = await cliente.POST('/api/v1/documentos/{documento_id}/archivo', {
    params: { path: { documento_id: documentoId } },
  })
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
}

/**
 * Sube el archivo y confirma el archivado.
 *
 * El objeto va siempre a la misma ruta, asi que la subida sobrescribe y el
 * reintento no choca con "el objeto ya existe" (CA-10).
 *
 * Si la subida falla, la respuesta de Storage puede haberse perdido aunque el
 * objeto quedara guardado: la confirmacion valida existencia, tamano y MIME
 * antes de tratarlo como archivado.
 *
 * El reintento automatico vive en la subida (`subirPdfDirectamente`): como
 * maximo hay dos intentos por subida (SP-04).
 */
export async function subirYConfirmarArchivo(
  documentoId: string,
  ruta: string,
  archivo: File,
): Promise<void> {
  try {
    await subirPdfDirectamente(ruta, archivo)
  } catch (error) {
    try {
      await confirmarArchivo(documentoId)
      return
    } catch {
      throw error
    }
  }
  await confirmarArchivo(documentoId)
}

export type DocumentoRegistrado = components['schemas']['DocumentoRegistradoResource']
