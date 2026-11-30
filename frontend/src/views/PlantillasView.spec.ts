import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

/**
 * El listado de plantillas (HU-11).
 *
 * La API va de mentira: el doble de `@/api/cliente` responde por ruta y
 * nadie toca la red. El router es **de memoria**, pero de verdad: los enlaces
 * de la pantalla tienen que llevar a la ruta correcta.
 */
const cliente = vi.hoisted(() => ({ GET: vi.fn() }))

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
        primero?.detalle ?? envelope?.message ?? `La API respondio con el estado ${estado}`
      return new ErrorApi(estado, primero?.codigo ?? 'error_desconocido', detalle)
    },
  }
})

import PlantillasView from '@/views/PlantillasView.vue'

const PLANTILLA = {
  plantilla_id: '9f0c0000-0000-0000-0000-000000000000',
  nombre: 'Riesgo creditico v1',
  version: 2,
  activa: true,
  organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
  es_del_sistema: false,
  instruccion: 'Extrae los campos del riesgo.',
  esquema: { type: 'object', properties: {} },
}

const PLANTILLA_DEL_SISTEMA = {
  plantilla_id: '1a2b0000-0000-0000-0000-000000000000',
  nombre: 'Generica v1',
  version: 1,
  activa: true,
  organizacion_id: null,
  es_del_sistema: true,
  instruccion: 'Extrae los campos del riesgo.',
  esquema: { type: 'object', properties: {} },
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

/** La respuesta de los permisos efectivos: la pide la tienda de permisos. */
function envelopePermisos(permisos: string[]): unknown {
  return envelope({ permisos: permisos })
}

describe('PlantillasView', () => {
  let router: Router
  /** Los permisos efectivos de la sesion: los decide el backend. */
  let permisosEfectivos: string[]
  /** Las plantillas que devuelve la API. */
  let plantillas: unknown[]

  beforeEach(() => {
    permisosEfectivos = ['plantillas.ver']
    plantillas = [PLANTILLA, PLANTILLA_DEL_SISTEMA]
    cliente.GET.mockReset()
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      if (ruta === '/api/v1/plantillas') return envelope(plantillas)
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/plantillas', name: 'plantillas', component: { template: '<div />' } },
        {
          path: '/plantillas/:id',
          name: 'plantilla-editar',
          component: { template: '<div />' },
        },
      ],
    })
  })

  async function montar() {
    setActivePinia(createPinia())
    await router.push('/plantillas')
    await router.isReady()
    const wrapper = mount(PlantillasView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  it('lista las plantillas con su version y su estado', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).toContain('Riesgo creditico v1')
    expect(wrapper.text()).toContain('Generica v1')
    expect(wrapper.text()).toContain('2')
    expect(wrapper.text()).toContain('Activa')
  })

  it('distingue la plantilla del sistema de la de la organizacion', async () => {
    const wrapper = await montar()

    // La del sistema lleva su etiqueta; la de la organizacion no.
    expect(wrapper.text()).toContain('Del sistema')
    const filaDelSistema = wrapper
      .findAll('tr')
      .find((fila) => fila.text().includes('Generica v1'))
    expect(filaDelSistema?.text()).toContain('Del sistema')

    const filaDeLaOrganizacion = wrapper
      .findAll('tr')
      .find((fila) => fila.text().includes('Riesgo creditico v1'))
    expect(filaDeLaOrganizacion?.text()).not.toContain('Del sistema')
  })

  it('no ofrece editar las plantillas del sistema', async () => {
    permisosEfectivos = ['plantillas.ver', 'plantillas.editar']

    const wrapper = await montar()

    expect(wrapper.find(`a[href="/plantillas/${PLANTILLA.plantilla_id}"]`).exists()).toBe(true)
    expect(wrapper.find(`a[href="/plantillas/${PLANTILLA_DEL_SISTEMA.plantilla_id}"]`).exists()).toBe(
      false,
    )
  })

  it('sin el permiso de editar no ofrece la accion de editar', async () => {
    const wrapper = await montar()

    expect(wrapper.find(`a[href="/plantillas/${PLANTILLA.plantilla_id}"]`).exists()).toBe(false)
  })

  it('el boton de crear lleva al editor', async () => {
    permisosEfectivos = ['plantillas.ver', 'plantillas.editar']

    const wrapper = await montar()

    const crear = wrapper.find('a[href="/plantillas/nueva"]')
    expect(crear.exists()).toBe(true)
    expect(crear.text()).toContain('Crear plantilla')
  })

  it('sin plantillas se muestra el estado vacio, no un error', async () => {
    plantillas = []

    const wrapper = await montar()

    expect(wrapper.text()).toContain('Todavía no hay plantillas')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('un error de la API se queda en la pantalla con su mensaje', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/permisos') return envelopePermisos(permisosEfectivos)
      return envelopeError('No se pudo consultar el listado de plantillas', 'error_inesperado', 500)
    })

    const wrapper = await montar()

    expect(wrapper.text()).toContain('No se pudo consultar el listado de plantillas')
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })
})
