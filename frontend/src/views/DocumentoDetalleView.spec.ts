import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

/**
 * El detalle de un documento (HU-09).
 *
 * Se comprueba lo que **se ve**: el documento con su estado, el resultado del
 * analisis (resumen ejecutivo y riesgos con su confianza y sus paginas) y la
 * descarga. Y se comprueba lo que **no** se ve: la ruta del bucket (CA-14).
 *
 * La API va de mentira: el doble de `@/api/cliente` responde por ruta y
 * nadie toca la red.
 */
const cliente = vi.hoisted(() => ({ GET: vi.fn(), DELETE: vi.fn() }))

vi.mock('@/api/cliente', () => {
  class ErrorApi extends Error {
    readonly estado: number
    readonly codigo: string

    constructor(estado: number, codigo: string, detalle: string) {
      super(detalle)
      this.name = 'ErrorApi'
      this.estado = estado
      this.codigo = codigo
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
        primero?.detalle ??
        envelope?.message ??
        `La API respondio con el estado ${estado}`
      return new ErrorApi(estado, primero?.codigo ?? 'error_desconocido', detalle)
    },
  }
})

import DocumentoDetalleView from '@/views/DocumentoDetalleView.vue'

const ID = 'd1c00000-0000-0000-0000-000000000000'

const DOCUMENTO = {
  documento_id: ID,
  nombre_archivo: 'contrato-de-prueba.pdf',
  estado: 'completado',
  total_paginas: 42,
  error_mensaje: null,
  tiene_archivo: true,
  creado_en: '2026-11-29T10:00:00Z',
  trabajo: null,
  // La ruta del bucket no existe en el DTO (CA-14). Va aqui a proposito:
  // la pantalla tiene que ignorarla aunque alguien la meta en la respuesta.
  ruta_archivo: 'organizaciones/c41a/documentos/d1c0/contrato-de-prueba.pdf',
}

const ANALISIS = {
  documento_id: ID,
  total_bloques: 2,
  resumen_ejecutivo: 'El documento tiene un hallazgo de seguridad relevante.',
  riesgos: [
    {
      clave: 'r-3f9a2c',
      titulo: 'Manejo de credenciales sin cifrar',
      descripcion: 'Las credenciales aparecen en texto plano en la seccion 4.2.',
      datos: { categoria: 'Seguridad' },
      evidencia: {
        paginas: [12, 13],
        cita: 'El sistema almacena las claves en texto plano.',
      },
      confianza: 'alta',
    },
  ],
  resumenes: [
    { indice: 1, paginas: '1-20', resumen: 'El primer bloque describe el objeto del contrato.' },
  ],
  plantilla_version: 3,
}

/** El envelope de exito de la API. */
function envelopeOk(data: unknown): unknown {
  return {
    data: {
      success: true,
      message: 'OK',
      data: data,
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

function envelopeBloques(bloques: unknown[], total = bloques.length): unknown {
  return {
    data: {
      success: true,
      message: 'Bloques consultados',
      data: { bloques },
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
      page: 1,
      size: 20,
      total,
      totalPages: Math.ceil(total / 20),
      hasNext: total > 20,
      hasPrevious: false,
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

/** El envelope de error: el mismo formato, con `data` nulo. */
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

/** La respuesta de los permisos efectivos: la pide la tienda de permisos. */
function envelopePermisos(permisos: string[]): unknown {
  return envelopeOk({ permisos: permisos })
}

describe('DocumentoDetalleView', () => {
  let router: Router
  /** Los permisos efectivos de la sesion: los decide el backend. */
  let permisosEfectivos: string[]
  /** Si el documento se puede reanalizar con la plantilla vigente (HU-10). */
  let sePuedeReanalizar: boolean

  beforeEach(() => {
    permisosEfectivos = ['documentos.ver', 'archivos.descargar']
    sePuedeReanalizar = false
    cliente.GET.mockReset()
    cliente.DELETE.mockReset()
    cliente.DELETE.mockImplementation(() => envelopeOk(null))
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos/{documento_id}') return envelopeOk(DOCUMENTO)
      if (ruta === '/api/v1/documentos/{documento_id}/analisis') return envelopeOk(ANALISIS)
      if (ruta === '/api/v1/documentos/{documento_id}/reanalisis') {
        return envelopeOk({
          documento_id: ID,
          se_puede_reanalizar: sePuedeReanalizar,
          motivo: sePuedeReanalizar ? null : 'plantilla_sin_cambio',
          plantilla_id_activa: 'c2a00000-0000-0000-0000-000000000000',
          plantilla_version_activa: 2,
          plantilla_id_analisis: 'c1a00000-0000-0000-0000-000000000000',
          plantilla_version_analisis: 1,
        })
      }
      if (ruta === '/api/v1/documentos/{documento_id}/bloques') {
        return envelopeBloques([
          { indice: 0, paginas: '1-3', resumen: 'Resumen del bloque.', datos: [{ clave: 'r-3f9a2c' }] },
        ])
      }
      if (ruta === '/api/v1/documentos/{documento_id}/descarga') {
        return envelopeOk({ url_firmada: 'https://almacenamiento/firmado.pdf', caduca_en: 3600 })
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        {
          path: '/documentos',
          name: 'documentos',
          component: { template: '<div />' },
        },
        {
          path: '/documentos/:id',
          name: 'documento-detalle',
          component: { template: '<div />' },
        },
        {
          path: '/documentos/:id/analisis',
          name: 'documento-analisis',
          component: { template: '<div />' },
        },
        {
          path: '/documentos/:id/reanalisis',
          name: 'documento-reanalisis',
          component: { template: '<div />' },
        },
      ],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  async function montar(id = ID) {
    setActivePinia(createPinia())
    await router.push(`/documentos/${id}`)
    await router.isReady()
    const wrapper = mount(DocumentoDetalleView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  it('pide el documento y su analisis', async () => {
    await montar()

    const rutas = cliente.GET.mock.calls.map((c) => c[0])
    expect(rutas).toContain('/api/v1/documentos/{documento_id}')
    expect(rutas).toContain('/api/v1/documentos/{documento_id}/analisis')
  })

  it('muestra el documento con su estado y sus paginas', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).toContain('contrato-de-prueba.pdf')
    expect(wrapper.text()).toContain('Completado')
    expect(wrapper.text()).toContain('42')
  })

  it('muestra el resumen ejecutivo y los riesgos con su confianza y sus paginas', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).toContain('El documento tiene un hallazgo de seguridad relevante.')
    expect(wrapper.text()).toContain('Manejo de credenciales sin cifrar')
    expect(wrapper.text()).toContain('Las credenciales aparecen en texto plano')
    expect(wrapper.text()).toContain('alta')
    expect(wrapper.text()).toContain('12, 13')
    expect(wrapper.text()).toContain('El sistema almacena las claves en texto plano.')
  })

  it('muestra los datos estructurados y el resumen por bloque', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).toContain('Resumen del bloque.')
    expect(wrapper.text()).toContain('r-3f9a2c')
    const llamada = cliente.GET.mock.calls.find(
      (c) => c[0] === '/api/v1/documentos/{documento_id}/bloques',
    )
    expect(llamada?.[1]).toEqual({
      params: {
        path: { documento_id: ID },
        query: { page: 1, size: 20 },
      },
    })
  })

  it('la ruta del bucket no aparece en la pantalla', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).not.toContain('organizaciones/c41a')
    expect(wrapper.text()).not.toContain('ruta_archivo')
  })

  it('el 404 del analisis muestra el estado y el avance, no un analisis vacio', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos/{documento_id}') {
        return envelopeOk({
          ...DOCUMENTO,
          estado: 'en_proceso',
          trabajo: {
            estado: 'en_proceso',
            progreso: 40,
            paso_actual: 'Analizando bloque 7 de 34',
            duracion_ms: null,
          },
        })
      }
      if (ruta === '/api/v1/documentos/{documento_id}/analisis') {
        return envelopeError('El analisis no existe todavia', 'no_encontrado', 404)
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()

    // El estado del documento y su avance.
    expect(wrapper.text()).toContain('En proceso')
    expect(wrapper.text()).toContain('Analizando bloque 7 de 34')
    // Y ningun analisis vacio: sin tabla de riesgos ni resumen en blanco.
    expect(wrapper.find('table').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Sin resumen ejecutivo')
  })

  it('el documento en error muestra su mensaje', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos/{documento_id}') {
        return envelopeOk({
          ...DOCUMENTO,
          estado: 'error',
          error_mensaje: 'El analisis fallo en el navegador.',
        })
      }
      if (ruta === '/api/v1/documentos/{documento_id}/analisis') {
        return envelopeError('El analisis no existe todavia', 'no_encontrado', 404)
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()

    expect(wrapper.text()).toContain('Error')
    expect(wrapper.text()).toContain('El analisis fallo en el navegador.')
  })

  it('el boton de analizar lleva a la pantalla de analisis', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.analizar']
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos/{documento_id}') {
        return envelopeOk({ ...DOCUMENTO, estado: 'en_proceso' })
      }
      if (ruta === '/api/v1/documentos/{documento_id}/analisis') {
        return envelopeError('El analisis no existe todavia', 'no_encontrado', 404)
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()
    await wrapper.find('#analizar-desde-detalle').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('documento-analisis')
  })

  it('el boton de encolar mete el documento en la cola local', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.analizar']
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos/{documento_id}') {
        return envelopeOk({ ...DOCUMENTO, estado: 'en_proceso' })
      }
      if (ruta === '/api/v1/documentos/{documento_id}/analisis') {
        return envelopeError('El analisis no existe todavia', 'no_encontrado', 404)
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()
    await wrapper.find('#encolar-analisis').trigger('click')
    await flushPromises()

    expect(localStorage.getItem('riskapp.cola-analisis')).toContain(ID)
    expect(router.currentRoute.value.name).toBe('documento-analisis')
  })

  it('un documento completado no ofrece el analisis: eso es HU-10', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.analizar']

    const wrapper = await montar()

    expect(wrapper.find('#analizar-desde-detalle').exists()).toBe(false)
  })

  it('ofrece el reanálisis cuando la plantilla cambio y hay permiso', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.analizar']
    sePuedeReanalizar = true

    const wrapper = await montar()

    expect(wrapper.find('#reanalizar-desde-detalle').exists()).toBe(true)
  })

  it('no ofrece el reanálisis cuando la plantilla no cambio', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.analizar']
    sePuedeReanalizar = false

    const wrapper = await montar()

    expect(wrapper.find('#reanalizar-desde-detalle').exists()).toBe(false)
  })

  it('no ofrece el reanálisis sin el permiso de analizar', async () => {
    permisosEfectivos = ['documentos.ver']
    sePuedeReanalizar = true

    const wrapper = await montar()

    expect(wrapper.find('#reanalizar-desde-detalle').exists()).toBe(false)
  })

  it('el boton de reanálisis lleva a la pantalla de reanálisis', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.analizar']
    sePuedeReanalizar = true

    const wrapper = await montar()
    await wrapper.find('#reanalizar-desde-detalle').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('documento-reanalisis')
    expect(router.currentRoute.value.params['id']).toBe(ID)
  })

  it('no muestra la accion de borrado sin permiso', async () => {
    const wrapper = await montar()

    expect(wrapper.find('#eliminar-documento').exists()).toBe(false)
  })

  it('confirma que tambien borra el archivo y que no se puede recuperar', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.borrar']

    const wrapper = await montar()
    await wrapper.find('#eliminar-documento').trigger('click')

    expect(wrapper.get('[role="dialog"]').text()).toContain('archivo original')
    expect(wrapper.get('[role="dialog"]').text()).toContain('no se puede deshacer ni recuperar')
    expect(cliente.DELETE).not.toHaveBeenCalled()
  })

  it('cancela el borrado sin llamar a la API', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.borrar']

    const wrapper = await montar()
    await wrapper.find('#eliminar-documento').trigger('click')
    await wrapper.get('[role="dialog"]').get('button:not([aria-label])').trigger('click')

    expect(cliente.DELETE).not.toHaveBeenCalled()
  })

  it('elimina el documento y vuelve al listado', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.borrar']

    const wrapper = await montar()
    await wrapper.find('#eliminar-documento').trigger('click')
    await wrapper.find('#confirmar-eliminar-documento').trigger('click')
    await flushPromises()

    expect(cliente.DELETE).toHaveBeenCalledWith('/api/v1/documentos/{documento_id}', {
      params: { path: { documento_id: ID } },
    })
    expect(router.currentRoute.value.name).toBe('documentos')
  })

  it('si la eliminacion falla muestra el error y conserva el detalle', async () => {
    permisosEfectivos = ['documentos.ver', 'documentos.borrar']
    cliente.DELETE.mockImplementation(() =>
      envelopeError('No se pudo eliminar el archivo', 'error_inesperado', 500),
    )

    const wrapper = await montar()
    await wrapper.find('#eliminar-documento').trigger('click')
    await wrapper.find('#confirmar-eliminar-documento').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('No se pudo eliminar el archivo')
    expect(router.currentRoute.value.name).toBe('documento-detalle')
  })

  it('la descarga pide el enlace firmado y lo abre', async () => {
    const abierto = vi.spyOn(window, 'open').mockImplementation(() => null)

    const wrapper = await montar()
    await wrapper.find('#descargar-documento').trigger('click')
    await flushPromises()

    expect(abierto).toHaveBeenCalledWith(
      'https://almacenamiento/firmado.pdf',
      '_blank',
      'noopener',
    )
  })

  it('la vista previa abre el PDF inline y no activa la descarga', async () => {
    const abierto = vi.spyOn(window, 'open').mockImplementation(() => null)
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos/{documento_id}') return envelopeOk(DOCUMENTO)
      if (ruta === '/api/v1/documentos/{documento_id}/analisis') return envelopeOk(ANALISIS)
      if (ruta === '/api/v1/documentos/{documento_id}/descarga') {
        return envelopeOk({
          url_firmada: 'https://almacenamiento/firmado.pdf?token=temporal&download=',
          caduca_en: 3600,
        })
      }
      if (ruta === '/api/v1/documentos/{documento_id}/bloques') return envelopeBloques([])
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()
    await wrapper.find('#previsualizar-documento').trigger('click')
    await flushPromises()

    expect(abierto).toHaveBeenCalledWith(
      'https://almacenamiento/firmado.pdf?token=temporal',
      '_blank',
      'noopener',
    )
  })

  it('si el enlace expiro, pide uno nuevo', async () => {
    const abierto = vi.spyOn(window, 'open').mockImplementation(() => null)
    let intentos = 0
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos/{documento_id}') return envelopeOk(DOCUMENTO)
      if (ruta === '/api/v1/documentos/{documento_id}/analisis') return envelopeOk(ANALISIS)
      if (ruta === '/api/v1/documentos/{documento_id}/descarga') {
        intentos += 1
        if (intentos === 1) {
          return envelopeError('El enlace firmado ya expiro', 'enlace_expirado', 403)
        }
        return envelopeOk({ url_firmada: 'https://almacenamiento/firmado-nuevo.pdf', caduca_en: 3600 })
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()
    await wrapper.find('#descargar-documento').trigger('click')
    await flushPromises()

    expect(intentos).toBe(2)
    expect(abierto).toHaveBeenCalledWith(
      'https://almacenamiento/firmado-nuevo.pdf',
      '_blank',
      'noopener',
    )
  })
})
