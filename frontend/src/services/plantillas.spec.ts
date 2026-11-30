import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * El servicio de plantillas (HU-11).
 *
 * Aqui se comprueba lo que el servicio le garantiza a la pantalla:
 *
 * 1. Cada llamada pega a la ruta correcta y con el cuerpo correcto.
 * 2. **La respuesta de la API se lee en la frontera**: una forma inesperada
 *    no rompe la pantalla, devuelve el valor por defecto.
 * 3. Una respuesta de error se propaga como `ErrorApi`.
 */
const cliente = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  PUT: vi.fn(),
}))

vi.mock('@/api/cliente', () => {
  class ErrorApi extends Error {
    readonly estado: number
    readonly codigo: string
    readonly detalle: string

    constructor(estado: number, codigo: string, detalle: string) {
      super(detalle)
      this.name = 'ErrorApi'
      this.estado = estado
      this.codigo = codigo
      this.detalle = detalle
    }
  }

  return {
    cliente,
    ErrorApi,
    errorDeLaRespuesta: (error: unknown, estado: number) => {
      const envelope = error as
        | { message?: string; errors?: { codigo: string; detalle: string }[] }
        | undefined
      const primero = envelope?.errors?.[0]
      const detalle =
        primero?.detalle ?? envelope?.message ?? `La API respondio con el estado ${estado}`
      return new ErrorApi(estado, primero?.codigo ?? 'error_desconocido', detalle)
    },
  }
})

import { ErrorApi } from '@/api/cliente'
import {
  activarVersion,
  crearPlantilla,
  desactivarVersion,
  editarPlantilla,
  listarPlantillas,
  listarOpcionesFiltroPlantillas,
  obtenerPlantilla,
} from '@/services/plantillas'

const PLANTILLA = {
  plantilla_id: '9f0c0000-0000-0000-0000-000000000000',
  nombre: 'Riesgo creditico v1',
  version: 2,
  activa: true,
  organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
  es_del_sistema: false,
  instruccion: 'Extrae los campos de riesgo del documento.',
  esquema: { type: 'object', properties: {} },
}

const PLANTILLA_DEL_SISTEMA = {
  plantilla_id: '1a2b0000-0000-0000-0000-000000000000',
  nombre: 'Generica v1',
  version: 1,
  activa: true,
  organizacion_id: null,
  es_del_sistema: true,
  instruccion: 'Extrae los campos de riesgo del documento.',
  esquema: { type: 'object', properties: {} },
}

const VERSION = {
  version: 2,
  activa: true,
  instruccion: 'Extrae los campos de riesgo del documento.',
  esquema: { type: 'object', properties: {} },
  creado_en: '2026-11-29T10:00:00Z',
  analisis: 3,
}

const DETALLE = {
  plantilla_id: PLANTILLA.plantilla_id,
  nombre: PLANTILLA.nombre,
  organizacion_id: PLANTILLA.organizacion_id,
  es_del_sistema: false,
  version_activa: 2,
  instruccion: VERSION.instruccion,
  esquema: VERSION.esquema,
  versiones: [VERSION],
}

const DETALLE_SIN_VERSION_ACTIVA = {
  plantilla_id: PLANTILLA.plantilla_id,
  nombre: 'Plantilla desactivada',
  version: 3,
  activa: false,
  organizacion_id: PLANTILLA.organizacion_id,
  es_del_sistema: false,
  version_activa: null,
  versiones: [
    {
      ...VERSION,
      version: 3,
      activa: false,
      instruccion: 'Instruccion de la version mas reciente, aunque inactiva.',
      esquema: { type: 'object', properties: { codigo: { type: 'string' } } },
    },
    { ...VERSION, version: 2, activa: false },
  ],
}

/** La respuesta de la API, con su envelope. */
function envelope(recurso: unknown): unknown {
  return {
    data: {
      success: true,
      message: 'Plantillas consultadas',
      data: recurso,
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

/** La respuesta de error de la API. */
function envelopeError(mensaje: string, codigo: string, estado: number): unknown {
  return {
    data: undefined,
    error: {
      success: false,
      message: mensaje,
      data: null,
      errors: [{ codigo: codigo, detalle: mensaje }],
      timestamp: '2026-11-29T12:00:00Z',
    },
    response: new Response(null, { status: estado }),
  }
}

describe('servicio de plantillas', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('lista las plantillas visibles', async () => {
    vi.mocked(cliente.GET).mockResolvedValue(envelope([PLANTILLA, PLANTILLA_DEL_SISTEMA]) as never)

    const plantillas = await listarPlantillas()

    expect(cliente.GET).toHaveBeenCalledWith('/api/v1/plantillas')
    expect(plantillas).toHaveLength(2)
    expect(plantillas[0]?.nombre).toBe('Riesgo creditico v1')
    expect(plantillas[1]?.es_del_sistema).toBe(true)
    expect(plantillas[1]?.organizacion_id).toBeNull()
  })

  it('lee las opciones de filtro con nombre y version, sin exponer solo UUIDs', async () => {
    const opcion = {
      plantilla_id: PLANTILLA.plantilla_id,
      nombre: PLANTILLA.nombre,
      version: PLANTILLA.version,
      activa: true,
      es_del_sistema: false,
      analisis: 3,
    }
    cliente.GET.mockResolvedValue(envelope([opcion]))

    await expect(listarOpcionesFiltroPlantillas()).resolves.toEqual([opcion])
    expect(cliente.GET).toHaveBeenCalledWith('/api/v1/plantillas/opciones-filtro')
  })

  it('pide el detalle de una plantilla por su identificador', async () => {
    vi.mocked(cliente.GET).mockResolvedValue(envelope(DETALLE) as never)

    const detalle = await obtenerPlantilla(PLANTILLA.plantilla_id)

    expect(cliente.GET).toHaveBeenCalledWith('/api/v1/plantillas/{plantilla_id}', {
      params: { path: { plantilla_id: PLANTILLA.plantilla_id } },
    })
    expect(detalle?.nombre).toBe('Riesgo creditico v1')
    expect(detalle?.versiones).toHaveLength(1)
    expect(detalle?.versiones[0]?.analisis).toBe(3)
  })

  it('conserva instruccion y esquema de la version mas reciente si todas estan inactivas', async () => {
    vi.mocked(cliente.GET).mockResolvedValue(envelope(DETALLE_SIN_VERSION_ACTIVA) as never)

    const detalle = await obtenerPlantilla(PLANTILLA.plantilla_id)

    expect(detalle?.version_activa).toBeNull()
    expect(detalle?.instruccion).toBe(
      'Instruccion de la version mas reciente, aunque inactiva.',
    )
    expect(detalle?.esquema).toEqual({
      type: 'object',
      properties: { codigo: { type: 'string' } },
    })
  })

  it('crea una plantilla con su nombre, su instruccion y su esquema', async () => {
    vi.mocked(cliente.POST).mockResolvedValue(envelope(PLANTILLA) as never)

    const creada = await crearPlantilla({
      nombre: 'Riesgo creditico v1',
      instruccion: 'Extrae los campos de riesgo del documento.',
      esquema: { type: 'object' },
    })

    expect(cliente.POST).toHaveBeenCalledWith('/api/v1/plantillas', {
      body: {
        nombre: 'Riesgo creditico v1',
        instruccion: 'Extrae los campos de riesgo del documento.',
        esquema: { type: 'object' },
      },
    })
    expect(creada?.version).toBe(2)
  })

  it('edita una plantilla sin mandar el nombre', async () => {
    vi.mocked(cliente.PUT).mockResolvedValue(envelope(PLANTILLA) as never)

    const editada = await editarPlantilla(PLANTILLA.plantilla_id, {
      instruccion: 'Otra instruccion.',
      esquema: { type: 'object' },
    })

    expect(cliente.PUT).toHaveBeenCalledWith('/api/v1/plantillas/{plantilla_id}', {
      params: { path: { plantilla_id: PLANTILLA.plantilla_id } },
      body: {
        instruccion: 'Otra instruccion.',
        esquema: { type: 'object' },
      },
    })
    // El nombre identifica la plantilla y no se puede cambiar (S2).
    expect(vi.mocked(cliente.PUT).mock.calls[0]?.[1]).not.toHaveProperty('body.nombre')
    expect(editada?.plantilla_id).toBe(PLANTILLA.plantilla_id)
  })

  it('activa una version concreta', async () => {
    vi.mocked(cliente.PUT).mockResolvedValue(envelope(PLANTILLA) as never)

    await activarVersion(PLANTILLA.plantilla_id, 1)

    expect(cliente.PUT).toHaveBeenCalledWith(
      '/api/v1/plantillas/{plantilla_id}/versiones/{version}/activar',
      {
        params: { path: { plantilla_id: PLANTILLA.plantilla_id, version: 1 } },
      },
    )
  })

  it('desactiva una version concreta', async () => {
    vi.mocked(cliente.PUT).mockResolvedValue(envelope(PLANTILLA) as never)

    await desactivarVersion(PLANTILLA.plantilla_id, 2)

    expect(cliente.PUT).toHaveBeenCalledWith(
      '/api/v1/plantillas/{plantilla_id}/versiones/{version}/desactivar',
      {
        params: { path: { plantilla_id: PLANTILLA.plantilla_id, version: 2 } },
      },
    )
  })

  it('una lista con forma inesperada devuelve la lista vacia', async () => {
    vi.mocked(cliente.GET).mockResolvedValue(envelope({ plantillas: [] }) as never)

    await expect(listarPlantillas()).resolves.toEqual([])
  })

  it('una lista con elementos invalidos se queda con los validos', async () => {
    vi.mocked(cliente.GET).mockResolvedValue(envelope([PLANTILLA, { nombre: 'a medias' }]) as never)

    const plantillas = await listarPlantillas()

    expect(plantillas).toHaveLength(1)
    expect(plantillas[0]?.nombre).toBe('Riesgo creditico v1')
  })

  it('un detalle con forma inesperada devuelve null', async () => {
    vi.mocked(cliente.GET).mockResolvedValue(envelope({ id: 'otra-cosa' }) as never)

    await expect(obtenerPlantilla(PLANTILLA.plantilla_id)).resolves.toBeNull()
  })

  it('un detalle sin la version activa suelta la deduce del historial', async () => {
    // El backend puede mandar la version activa suelta o solo el historial:
    // las dos formas valen y la pantalla no se queda sin la version.
    const detalleSinVersionActiva = {
      plantilla_id: PLANTILLA.plantilla_id,
      nombre: PLANTILLA.nombre,
      organizacion_id: PLANTILLA.organizacion_id,
      es_del_sistema: false,
      versiones: [VERSION],
    }
    vi.mocked(cliente.GET).mockResolvedValue(envelope(detalleSinVersionActiva) as never)

    const detalle = await obtenerPlantilla(PLANTILLA.plantilla_id)

    expect(detalle?.version_activa).toBe(2)
    expect(detalle?.instruccion).toBe(VERSION.instruccion)
    expect(detalle?.esquema).toEqual(VERSION.esquema)
  })

  it('una creacion con forma inesperada devuelve null', async () => {
    vi.mocked(cliente.POST).mockResolvedValue(envelope('no soy una plantilla') as never)

    await expect(
      crearPlantilla({ nombre: 'X', instruccion: 'Y', esquema: {} }),
    ).resolves.toBeNull()
  })

  it('un error de la API se propaga como ErrorApi', async () => {
    vi.mocked(cliente.GET).mockResolvedValue(
      envelopeError('El permiso plantillas.ver es obligatorio', 'prohibido', 403) as never,
    )

    const fallo = await listarPlantillas().catch((error: unknown) => error)

    expect(fallo).toBeInstanceOf(ErrorApi)
    expect((fallo as ErrorApi).estado).toBe(403)
    expect((fallo as ErrorApi).detalle).toBe('El permiso plantillas.ver es obligatorio')
  })

  it('un error al guardar se propaga como ErrorApi', async () => {
    vi.mocked(cliente.PUT).mockResolvedValue(
      envelopeError('El esquema usa oneOf, que el motor no soporta', 'esquema_invalido', 422) as never,
    )

    const fallo = await editarPlantilla(PLANTILLA.plantilla_id, {
      instruccion: 'Y',
      esquema: {},
    }).catch((error: unknown) => error)

    expect(fallo).toBeInstanceOf(ErrorApi)
    expect((fallo as ErrorApi).estado).toBe(422)
    expect((fallo as ErrorApi).detalle).toContain('oneOf')
  })
})
