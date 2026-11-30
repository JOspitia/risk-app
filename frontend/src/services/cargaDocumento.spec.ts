import { beforeEach, describe, expect, it, vi } from 'vitest'

const { getDocument, upload, from } = vi.hoisted(() => {
  const upload = vi.fn()
  const from = vi.fn(() => ({ upload }))
  return { getDocument: vi.fn(), upload, from }
})

vi.mock('pdfjs-dist', () => ({
  getDocument,
  GlobalWorkerOptions: { workerSrc: '' },
}))

vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/pdf.worker.js' }))
vi.mock('@/api/cliente', () => ({
  cliente: { POST: vi.fn() },
  errorDeLaRespuesta: vi.fn(),
}))
vi.mock('@/api/supabase', () => ({
  supabase: { storage: { from } },
}))

import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import {
  crearDocumento,
  ErrorArchivo,
  ErrorDocumentoDuplicado,
  subirPdfDirectamente,
  subirYConfirmarArchivo,
  validarYLeerPdf,
} from '@/services/cargaDocumento'

function archivoSimulado(contenido: Uint8Array, nombre = 'informe.pdf'): File {
  const resultado = {
    name: nombre,
    size: contenido.byteLength,
    slice: vi.fn(() => ({ arrayBuffer: async () => contenido.slice(0, 5).buffer })),
    arrayBuffer: async () => contenido.slice().buffer,
  }
  return resultado as unknown as File
}

function tareaPdfFallida(error: Error) {
  const promise = new Promise((_, reject) => setTimeout(() => reject(error), 0))
  // PDF.js puede observar internamente su promesa antes de que el test la espere.
  void promise.catch(() => undefined)
  return { promise, destroy: vi.fn(async () => undefined) }
}

const METADATOS = {
  nombre: 'informe.pdf',
  tamanoBytes: 10,
  hashSha256: 'a'.repeat(64),
  paginas: 2,
}

const PENTEST = {
  servicio: 'Example service',
  versionServicio: '1.0',
  nombreEvaluacion: 'Example report',
  ownerDefectoNombre: 'Test Owner',
  ownerDefectoEmail: 'owner@example.com',
  fechaReporte: null,
  fechaVencimiento: null,
  pentestOrigenId: null,
}

describe('carga de documentos', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    // Las implementaciones no se heredan entre pruebas: cada una dice como
    // responde el doble.
    upload.mockReset()
    vi.mocked(cliente.POST).mockReset()
    vi.mocked(errorDeLaRespuesta).mockReset()
  })

  it('rechaza archivos mayores a 50 MB antes de leerlos', async () => {
    const archivo = archivoSimulado(new Uint8Array(1))
    Object.defineProperty(archivo, 'size', { value: 50 * 1024 * 1024 + 1 })

    await expect(validarYLeerPdf(archivo)).rejects.toThrow('50 MB')
    expect(archivo.slice).not.toHaveBeenCalled()
  })

  it('rechaza una extension PDF cuyo magic bytes no corresponden', async () => {
    await expect(validarYLeerPdf(archivoSimulado(new TextEncoder().encode('MZfake'))))
      .rejects.toBeInstanceOf(ErrorArchivo)
    expect(getDocument).not.toHaveBeenCalled()
  })

  it('identifica una contraseña solo cuando PDF.js devuelve PasswordException', async () => {
    getDocument.mockReturnValue(
      tareaPdfFallida(Object.assign(new Error('Password required'), { name: 'PasswordException' })),
    )

    await expect(validarYLeerPdf(archivoSimulado(new TextEncoder().encode('%PDF-test'))))
      .rejects.toThrow('password protected')
  })

  it('no atribuye errores de lectura o del worker a una contraseña', async () => {
    getDocument.mockReturnValue(
      tareaPdfFallida(Object.assign(new Error('Invalid PDF structure'), { name: 'InvalidPDFException' })),
    )

    await expect(validarYLeerPdf(archivoSimulado(new TextEncoder().encode('%PDF-test'))))
      .rejects.toThrow('content is invalid or damaged')

    getDocument.mockReturnValue(tareaPdfFallida(new Error('Worker failed to load')))
    await expect(validarYLeerPdf(archivoSimulado(new TextEncoder().encode('%PDF-test'))))
      .rejects.toThrow('the PDF reader failed to start')
  })

  it('calcula SHA-256 y cuenta paginas con PDF.js en el navegador', async () => {
    const contenido = new TextEncoder().encode('%PDF-test')
    const destroy = vi.fn(async () => undefined)
    getDocument.mockReturnValue({
      promise: Promise.resolve({ numPages: 4 }),
      destroy,
    })
    const digest = vi.fn(async () => new Uint8Array(32).buffer)
    vi.stubGlobal('crypto', {
      subtle: { digest },
    })

    const metadatos = await validarYLeerPdf(archivoSimulado(contenido, 'informe.pdf'))

    expect(metadatos.hashSha256).toBe('0'.repeat(64))
    expect(metadatos.paginas).toBe(4)
    // El hash se pide a la Web Crypto API con SHA-256 (CA-04).
    expect(digest).toHaveBeenCalledWith('SHA-256', expect.anything())
    const datosPdf = getDocument.mock.calls[0]?.[0] as { data: Uint8Array }
    expect([...datosPdf.data]).toEqual([...contenido])
    expect(destroy).toHaveBeenCalledOnce()
    vi.unstubAllGlobals()
  })

  it('registra solo metadatos en la API, nunca el contenido del PDF', async () => {
    vi.mocked(cliente.POST).mockResolvedValue({
      response: { ok: true },
      data: {
        data: {
          documento_id: 'doc-1',
          ruta: 'org/user/doc-1.pdf',
        },
      },
    } as never)

    const registro = await crearDocumento({
      nombre: 'informe.pdf',
      tamanoBytes: 10,
      hashSha256: 'a'.repeat(64),
      paginas: 2,
    }, PENTEST)

    expect(registro.documentoId).toBe('doc-1')
    expect(cliente.POST).toHaveBeenCalledWith('/api/v1/documentos', {
      body: {
        nombre_archivo: 'informe.pdf',
        hash_sha256: 'a'.repeat(64),
        total_paginas: 2,
        tamano_bytes: 10,
        tipo_mime: 'application/pdf',
        servicio: 'Example service',
        version_servicio: '1.0',
        nombre_evaluacion: 'Example report',
        owner_defecto_nombre: 'Test Owner',
        owner_defecto_email: 'owner@example.com',
        fecha_reporte: null,
        fecha_vencimiento: null,
        pentest_origen_id: null,
      },
    })
  })

  it('el 409 de duplicado lleva el id del documento que ya existe', async () => {
    vi.mocked(cliente.POST).mockResolvedValue({
      response: { ok: false, status: 409 },
      error: {
        message: 'Ya existe un documento con el mismo contenido',
        data: { documento_existente_id: 'doc-existente' },
        errors: [
          {
            codigo: 'documento_duplicado',
            detalle: 'Ya existe un documento con el mismo contenido',
          },
        ],
      },
    } as never)
    vi.mocked(errorDeLaRespuesta).mockReturnValue({
      name: 'ErrorApi',
      message: 'Ya existe un documento con el mismo contenido',
      detalle: 'Ya existe un documento con el mismo contenido',
      estado: 409,
      codigo: 'documento_duplicado',
    } as never)

    const fallo = await crearDocumento(METADATOS, PENTEST).catch((error: unknown) => error)

    expect(fallo).toBeInstanceOf(ErrorDocumentoDuplicado)
    expect((fallo as ErrorDocumentoDuplicado).documentoExistenteId).toBe('doc-existente')
  })

  it('sube el PDF por el SDK nativo de Storage y conserva RLS de la sesion', async () => {
    upload.mockResolvedValue({ data: { path: 'org/user/doc-1.pdf' }, error: null })
    const archivo = archivoSimulado(new Uint8Array([1]))

    await subirPdfDirectamente('org/user/doc-1.pdf', archivo)

    // El bucket es el privado de los documentos (CA-06).
    expect(from).toHaveBeenCalledWith('documentos')
    // La ruta del objeto es siempre la misma, asi que la subida sobrescribe:
    // el reintento tiene que poder reemplazar el objeto que quedo a medias.
    expect(upload).toHaveBeenCalledWith('org/user/doc-1.pdf', archivo, {
      contentType: 'application/pdf',
      upsert: true,
    })
  })

  it('reintenta la subida una vez cuando falla por red', async () => {
    upload
      .mockRejectedValueOnce(new Error('Fallo de red'))
      .mockResolvedValueOnce({ data: { path: 'org/user/doc-1.pdf' }, error: null })
    const archivo = archivoSimulado(new Uint8Array([1]))

    await subirPdfDirectamente('org/user/doc-1.pdf', archivo)

    expect(upload).toHaveBeenCalledTimes(2)
    // Ni el primer intento ni el reintento pasan por la API (CA-01).
    expect(cliente.POST).not.toHaveBeenCalled()
  })

  it('si la subida vuelve a fallar, el error final sale del servicio', async () => {
    upload.mockResolvedValue({ data: null, error: { message: 'Fallo de red' } })
    const archivo = archivoSimulado(new Uint8Array([1]))

    await expect(subirPdfDirectamente('org/user/doc-1.pdf', archivo)).rejects.toThrow(
      'The PDF could not be uploaded to storage',
    )
    expect(upload).toHaveBeenCalledTimes(2)
  })

  it('no reintenta cuando Storage rechaza el archivo por permisos', async () => {
    // SP-06: el permiso o la politica de Storage no permiten subir el archivo.
    // El rechazo no es transitorio: reintentar solo volveria a fallar.
    upload.mockResolvedValue({ data: null, error: { message: 'Unauthorized', status: 403 } })
    const archivo = archivoSimulado(new Uint8Array([1]))

    const fallo = await subirPdfDirectamente('org/user/doc-1.pdf', archivo).catch(
      (error: unknown) => error,
    )

    expect(fallo).toBeInstanceOf(Error)
    const mensaje = (fallo as Error).message
    // El mensaje es el de permiso, no el de conexion.
    expect(mensaje).toContain('Storage rejected the upload')
    expect(mensaje).not.toContain('Verifica la conexión y reintenta')
    // Un solo intento: el rechazo no pasa por el reintento automatico.
    expect(upload).toHaveBeenCalledTimes(1)
  })

  it('sube el archivo y confirma el archivado', async () => {
    upload.mockResolvedValue({ data: { path: 'org/user/doc-1.pdf' }, error: null })
    vi.mocked(cliente.POST).mockResolvedValue({ response: { ok: true } } as never)
    const archivo = archivoSimulado(new Uint8Array([1]))

    await subirYConfirmarArchivo('doc-1', 'org/user/doc-1.pdf', archivo)

    expect(upload).toHaveBeenCalledTimes(1)
    expect(cliente.POST).toHaveBeenCalledWith('/api/v1/documentos/{documento_id}/archivo', {
      params: { path: { documento_id: 'doc-1' } },
    })
  })

  it('si la subida falla, la confirmacion recupera el objeto que quedo guardado', async () => {
    // La respuesta de Storage se perdio, pero el objeto si quedo guardado.
    upload.mockRejectedValue(new Error('Fallo de red'))
    vi.mocked(cliente.POST).mockResolvedValue({ response: { ok: true } } as never)

    await subirYConfirmarArchivo('doc-1', 'org/user/doc-1.pdf', archivoSimulado(new Uint8Array([1])))

    expect(upload).toHaveBeenCalledTimes(2)
    expect(cliente.POST).toHaveBeenCalledTimes(1)
  })

  it('si la subida y la confirmacion fallan, el error sale del servicio', async () => {
    upload.mockRejectedValue(new Error('Fallo de red'))
    vi.mocked(cliente.POST).mockResolvedValue({ response: { ok: false, status: 500 } } as never)
    vi.mocked(errorDeLaRespuesta).mockReturnValue({
      name: 'ErrorApi',
      message: 'La API no pudo archivar el archivo.',
      detalle: 'La API no pudo archivar el archivo.',
      estado: 500,
      codigo: 'error_inesperado',
    } as never)

    await expect(
      subirYConfirmarArchivo('doc-1', 'org/user/doc-1.pdf', archivoSimulado(new Uint8Array([1]))),
    ).rejects.toThrow('Fallo de red')
  })
})
