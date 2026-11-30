import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

/**
 * El listado de documentos (HU-09).
 *
 * Aqui se comprueba lo que **se ve**: las filas con su estado, el filtro que
 * vive en la URL, la paginacion, el estado vacio y el error.
 *
 * La API va de mentira: el doble de `@/api/cliente` responde por ruta y
 * nadie toca la red. El router es **de memoria**, pero de verdad: el filtro
 * vive en la URL (CA-13) y eso solo se comprueba con una URL de verdad.
 */
const cliente = vi.hoisted(() => ({ GET: vi.fn() }))
const OPCION_PLANTILLA = {
  plantilla_id: '9f0c0000-0000-0000-0000-000000000000',
  nombre: 'Hallazgos de vulnerabilidad',
  version: 1,
  activa: true,
  es_del_sistema: false,
  analisis: 2,
}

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

import DocumentosView from '@/views/DocumentosView.vue'

const DOCUMENTO = {
  documento_id: 'd1c00000-0000-0000-0000-000000000000',
  nombre_archivo: 'contrato-de-prueba.pdf',
  estado: 'completado',
  total_paginas: 42,
  error_mensaje: null,
  tiene_archivo: true,
  creado_en: '2026-11-29T10:00:00Z',
  // La ruta del bucket no existe en el DTO (CA-14). Va aqui a proposito:
  // la pantalla tiene que ignorarla aunque alguien la meta en la respuesta.
  ruta_archivo: 'organizaciones/c41a/documentos/d1c0/contrato-de-prueba.pdf',
}

/** El envelope de la API, con los metadatos de paginacion al lado (SKILL.md 8). */
function envelopeListado(
  documentos: unknown[],
  metadatos: Record<string, unknown> = {},
): unknown {
  return {
    data: {
      success: true,
      message: 'Documentos consultados',
      data: { documentos: documentos },
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
      page: 1,
      size: 20,
      total: documentos.length,
      totalPages: 1,
      hasNext: false,
      hasPrevious: false,
      ...metadatos,
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

function envelopeOpcionesPlantilla(): unknown {
  return {
    data: {
      success: true,
      message: 'Opciones consultadas',
      data: [OPCION_PLANTILLA],
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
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
  return {
    data: {
      success: true,
      message: 'Permisos consultados',
      data: { permisos: permisos },
      errors: null,
      timestamp: '2026-11-29T12:00:00Z',
    },
    error: undefined,
    response: new Response(null, { status: 200 }),
  }
}

describe('DocumentosView', () => {
  let router: Router
  /** Los permisos efectivos de la sesion: los decide el backend. */
  let permisosEfectivos: string[]

  beforeEach(() => {
    permisosEfectivos = []
    cliente.GET.mockReset()
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/plantillas/opciones-filtro') return envelopeOpcionesPlantilla()
      if (ruta === '/api/v1/documentos') return envelopeListado([DOCUMENTO])
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/documentos', name: 'documentos', component: { template: '<div />' } },
        { path: '/riesgos', name: 'riesgos', component: { template: '<div />' } },
        { path: '/documentos/nuevo', name: 'documento-nuevo', component: { template: '<div />' } },
        {
          path: '/documentos/:id',
          name: 'documento-detalle',
          component: { template: '<div />' },
        },
      ],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  async function montar(ruta = '/documentos') {
    // Una sesion de pinia por montaje: los permisos son de la sesion y no se
    // cachean entre una pantalla y otra.
    setActivePinia(createPinia())
    await router.push(ruta)
    await router.isReady()
    const wrapper = mount(DocumentosView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  /** La ultima llamada al listado, con sus parametros. */
  function llamadaAlListado(): { ruta: string; opciones: unknown } | undefined {
    const llamadas = cliente.GET.mock.calls.filter((c) => c[0] === '/api/v1/documentos')
    const llamada = llamadas[llamadas.length - 1]
    if (llamada === undefined) return undefined
    return { ruta: llamada[0] as string, opciones: llamada[1] }
  }

  it('pide los documentos con la paginacion y los filtros de la URL', async () => {
    await montar('/documentos?filtro_estado=completado&filtro_ambito=organizacion&page=2&size=20')

    expect(llamadaAlListado()?.opciones).toEqual({
      params: {
        query: {
          page: 2,
          size: 20,
          filtro_estado: 'completado',
          filtro_ambito: 'organizacion',
        },
      },
    })
  })

  it('pinta las filas con su nombre, su estado y sus paginas', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).toContain('contrato-de-prueba.pdf')
    expect(wrapper.text()).toContain('Completed')
    expect(wrapper.text()).toContain('42')
  })

  it('opens a private PDF preview without the forced-download query parameter', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/plantillas/opciones-filtro') return envelopeOpcionesPlantilla()
      if (ruta === '/api/v1/documentos') return envelopeListado([DOCUMENTO])
      if (ruta === '/api/v1/documentos/{documento_id}/descarga') {
        return {
          data: { data: { url_firmada: 'http://localhost:54321/storage/report.pdf?token=private&download=' } },
          error: undefined,
          response: new Response(null, { status: 200 }),
        }
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })
    const wrapper = await montar()
    const botonPreview = wrapper.findAll('button').find((button) => button.text().includes('View PDF'))

    await botonPreview?.trigger('click')
    await flushPromises()

    expect(wrapper.find('iframe').attributes('src')).toBe('http://localhost:54321/storage/report.pdf?token=private')
    expect(wrapper.find('iframe').attributes('title')).toContain('contrato-de-prueba.pdf')
  })

  it('cada fila lleva al detalle del documento', async () => {
    const wrapper = await montar()

    const enlace = wrapper.find(`a[href="/documentos/${DOCUMENTO.documento_id}"]`)
    expect(enlace.exists()).toBe(true)
  })

  it('el filtro se escribe en la URL y el listado se vuelve a pedir', async () => {
    const wrapper = await montar()

    await wrapper.find('#filtro-estado').setValue('error')
    await flushPromises()

    expect(router.currentRoute.value.query['filtro_estado']).toBe('error')
    expect(llamadaAlListado()?.opciones).toEqual({
      params: {
        query: {
          page: 1,
          size: 20,
          filtro_estado: 'error',
          filtro_ambito: 'mis_documentos',
        },
      },
    })
  })

  it('el filtro de plantilla se escribe en la URL y se pide a la API', async () => {
    const wrapper = await montar()

    await wrapper.find('#filtro-plantilla').setValue(OPCION_PLANTILLA.plantilla_id)
    await flushPromises()

    expect(router.currentRoute.value.query['filtro_plantilla']).toBe(
      '9f0c0000-0000-0000-0000-000000000000',
    )
    expect(llamadaAlListado()?.opciones).toEqual({
      params: {
        query: {
          page: 1,
          size: 20,
          filtro_estado: 'todos',
          filtro_ambito: 'mis_documentos',
          filtro_plantilla: '9f0c0000-0000-0000-0000-000000000000',
        },
      },
    })
  })

  it('muestra el nombre y la version de la plantilla, no su UUID', async () => {
    const wrapper = await montar()

    expect(wrapper.find('#filtro-plantilla').text()).toContain('Hallazgos de vulnerabilidad · v1')
    expect(wrapper.find('#filtro-plantilla').text()).not.toContain(OPCION_PLANTILLA.plantilla_id)
  })

  it('ignora un filtro de plantilla que no sea un UUID', async () => {
    await montar('/documentos?filtro_plantilla=12')

    expect(router.currentRoute.value.query['filtro_plantilla']).toBe('12')
    expect(llamadaAlListado()?.opciones).toEqual({
      params: {
        query: {
          page: 1,
          size: 20,
          filtro_estado: 'todos',
          filtro_ambito: 'mis_documentos',
        },
      },
    })
  })

  it('el ambito de la organizacion solo se ofrece con el permiso', async () => {
    const wrapper = await montar()

    const opciones = wrapper
      .find('#filtro-ambito')
      .findAll('option')
      .map((opcion) => opcion.text())

    expect(opciones).not.toContain('Organization')
  })

  it('con el permiso, el ambito de la organizacion se ofrece', async () => {
    permisosEfectivos = ['analisis.ver_todos']

    const wrapper = await montar()

    const opciones = wrapper
      .find('#filtro-ambito')
      .findAll('option')
      .map((opcion) => opcion.text())

    expect(opciones).toContain('Organization')
  })

  it('sin documentos se muestra el estado vacio, no un error', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/plantillas/opciones-filtro') return envelopeOpcionesPlantilla()
      if (ruta === '/api/v1/documentos') return envelopeListado([])
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()

    expect(wrapper.text()).toContain('No documents yet')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('una pagina mas alla del total es a list vacia, no un error', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/plantillas/opciones-filtro') return envelopeOpcionesPlantilla()
      if (ruta === '/api/v1/documentos') {
        return envelopeListado([], {
          page: 5,
          total: 47,
          totalPages: 3,
          hasNext: false,
          hasPrevious: true,
        })
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar('/documentos?page=5')

    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('No documents on this page')
  })

  it('la paginacion usa los metadatos que devuelve la API', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos') {
        return envelopeListado([DOCUMENTO], {
          page: 1,
          total: 47,
          totalPages: 3,
          hasNext: true,
          hasPrevious: false,
        })
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()

    expect(wrapper.text()).toContain('Page 1 of 3')
    expect(wrapper.text()).toContain('47')

    await wrapper.find('#pagina-siguiente').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query['page']).toBe('2')
  })

  it('un error de la API se queda en la pantalla con su mensaje', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/documentos') {
        return envelopeError('El permiso documentos.ver es obligatorio', 'prohibido', 403)
      }
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar()

    expect(wrapper.text()).toContain('El permiso documentos.ver es obligatorio')
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })

  it('el boton de cargar documento se ofrece con el permiso de analizar', async () => {
    permisosEfectivos = ['documentos.analizar']

    const wrapper = await montar()

    expect(wrapper.find('a[href="/documentos/nuevo"]').exists()).toBe(true)
  })

  it('sin el permiso de analizar, la carga no se ofrece', async () => {
    const wrapper = await montar()

    expect(wrapper.find('a[href="/documentos/nuevo"]').exists()).toBe(false)
  })

  it('la ruta del bucket no aparece en el listado', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).not.toContain('organizaciones/c41a')
    expect(wrapper.text()).not.toContain('ruta_archivo')
  })
})
