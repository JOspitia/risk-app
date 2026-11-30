import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

/**
 * El editor de plantilla (HU-11).
 *
 * La API va de mentira: el doble de `@/api/cliente` responde por ruta y
 * nadie toca la red.
 */
const cliente = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), PUT: vi.fn() }))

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

import PlantillaEditorView from '@/views/PlantillaEditorView.vue'

const ID_PLANTILLA = '9f0c0000-0000-0000-0000-000000000000'

const ESQUEMA = {
  type: 'object',
  properties: { monto: { type: ['number', 'null'] } },
  required: [],
  additionalProperties: false,
}

const VERSION_ACTIVA = {
  version: 2,
  activa: true,
  instruccion: 'Extrae los campos de riesgo del documento.',
  esquema: ESQUEMA,
  creado_en: '2026-11-29T10:00:00Z',
  analisis: 3,
}

const VERSION_ANTERIOR = {
  version: 1,
  activa: false,
  instruccion: 'La instruccion de la primera version.',
  esquema: ESQUEMA,
  creado_en: '2026-11-28T10:00:00Z',
  analisis: 7,
}

const DETALLE = {
  plantilla_id: ID_PLANTILLA,
  nombre: 'Riesgo creditico v1',
  organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
  es_del_sistema: false,
  version_activa: 2,
  instruccion: VERSION_ACTIVA.instruccion,
  esquema: ESQUEMA,
  versiones: [VERSION_ACTIVA, VERSION_ANTERIOR],
}

const DETALLE_INACTIVA = {
  plantilla_id: ID_PLANTILLA,
  nombre: 'Riesgo creditico v1',
  version: 3,
  activa: false,
  organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
  es_del_sistema: false,
  versiones: [
    {
      ...VERSION_ACTIVA,
      version: 3,
      activa: false,
      instruccion: 'Instruccion de la version inactiva mas reciente.',
      esquema: { type: 'object', properties: { codigo: { type: 'string' } } },
    },
    VERSION_ANTERIOR,
  ],
}

/** La respuesta de la API, con su envelope. */
function envelope(recurso: unknown): unknown {
  return {
    data: {
      success: true,
      message: 'Plantilla consultada',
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

describe('PlantillaEditorView', () => {
  let router: Router

  beforeEach(() => {
    cliente.GET.mockReset()
    cliente.POST.mockReset()
    cliente.PUT.mockReset()
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/plantillas/{plantilla_id}') return envelope(DETALLE)
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })
    cliente.POST.mockResolvedValue(envelope(DETALLE) as never)
    cliente.PUT.mockResolvedValue(envelope(DETALLE) as never)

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

  async function montar(ruta: string) {
    setActivePinia(createPinia())
    await router.push(ruta)
    await router.isReady()
    const wrapper = mount(PlantillaEditorView, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  it('al crear pide nombre, instruccion y esquema', async () => {
    const wrapper = await montar('/plantillas/nueva')

    await wrapper.find('#nombre').setValue('Riesgo creditico v1')
    await wrapper.find('#instruccion').setValue('Extrae los campos de riesgo.')
    await wrapper.find('#esquema').setValue('{"type":"object","properties":{}}')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    expect(cliente.POST).toHaveBeenCalledWith('/api/v1/plantillas', {
      body: {
        nombre: 'Riesgo creditico v1',
        instruccion: 'Extrae los campos de riesgo.',
        esquema: { type: 'object', properties: {} },
      },
    })
  })

  it('no manda el nombre al editar', async () => {
    const wrapper = await montar(`/plantillas/${ID_PLANTILLA}`)

    await wrapper.find('#instruccion').setValue('Otra instruccion.')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    expect(cliente.PUT).toHaveBeenCalledWith('/api/v1/plantillas/{plantilla_id}', {
      params: { path: { plantilla_id: ID_PLANTILLA } },
      body: {
        instruccion: 'Otra instruccion.',
        esquema: ESQUEMA,
      },
    })
    // El nombre identifica la plantilla y no se puede cambiar (S2).
    expect(vi.mocked(cliente.PUT).mock.calls[0]?.[1]).not.toHaveProperty('body.nombre')
  })

  it('muestra instruccion y esquema de la ultima version aunque este inactiva', async () => {
    cliente.GET.mockImplementation((ruta: string) => {
      if (ruta === '/api/v1/plantillas/{plantilla_id}') return envelope(DETALLE_INACTIVA)
      return envelopeError('Ruta sin stub', 'desconocido', 500)
    })

    const wrapper = await montar(`/plantillas/${ID_PLANTILLA}`)

    expect(wrapper.find('#instruccion').element).toHaveProperty(
      'value',
      'Instruccion de la version inactiva mas reciente.',
    )
    expect(wrapper.find('#esquema').element).toHaveProperty(
      'value',
      JSON.stringify({ type: 'object', properties: { codigo: { type: 'string' } } }, null, 2),
    )
    expect(wrapper.text()).toContain('Sin versión activa')
  })

  it('al editar el nombre se muestra como texto y no se puede cambiar', async () => {
    const wrapper = await montar(`/plantillas/${ID_PLANTILLA}`)

    expect(wrapper.find('#nombre').exists()).toBe(false)
    expect(wrapper.text()).toContain('Riesgo creditico v1')
  })

  it('un esquema que no es JSON no llama a la API y muestra el error en el campo', async () => {
    const wrapper = await montar('/plantillas/nueva')

    await wrapper.find('#nombre').setValue('Riesgo creditico v1')
    await wrapper.find('#instruccion').setValue('Extrae los campos de riesgo.')
    await wrapper.find('#esquema').setValue('{esto no es json')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    expect(cliente.POST).not.toHaveBeenCalled()
    const error = wrapper.find('#esquema-error')
    expect(error.exists()).toBe(true)
    expect(error.attributes('role')).toBe('alert')
    expect(wrapper.find('#esquema').attributes('aria-invalid')).toBe('true')
  })

  it('el 422 del backend se muestra en el campo del esquema', async () => {
    cliente.POST.mockResolvedValue(
      envelopeError(
        'El esquema usa oneOf, que el motor no soporta',
        'esquema_plantilla_invalido',
        422,
      ) as never,
    )

    const wrapper = await montar('/plantillas/nueva')

    await wrapper.find('#nombre').setValue('Riesgo creditico v1')
    await wrapper.find('#instruccion').setValue('Extrae los campos de riesgo.')
    await wrapper.find('#esquema').setValue('{"type":"object"}')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    const error = wrapper.find('#esquema-error')
    expect(error.exists()).toBe(true)
    expect(error.text()).toContain('oneOf')
  })

  it('un error que no es del esquema se muestra en el aviso de la pantalla', async () => {
    cliente.POST.mockResolvedValue(
      envelopeError('La organización no tiene permiso para editar', 'prohibido', 403) as never,
    )

    const wrapper = await montar('/plantillas/nueva')

    await wrapper.find('#nombre').setValue('Riesgo creditico v1')
    await wrapper.find('#instruccion').setValue('Extrae los campos de riesgo.')
    await wrapper.find('#esquema').setValue('{"type":"object"}')
    await wrapper.find('#guardar-plantilla').trigger('click')
    await flushPromises()

    expect(wrapper.find('#esquema-error').exists()).toBe(false)
    expect(wrapper.text()).toContain('La organización no tiene permiso para editar')
  })

  it('la version anterior queda listada en el historial', async () => {
    const wrapper = await montar(`/plantillas/${ID_PLANTILLA}`)

    expect(wrapper.text()).toContain('Versión 2')
    expect(wrapper.text()).toContain('Versión 1')
    // Cuantos analisis uso cada version.
    expect(wrapper.text()).toContain('3 análisis')
    expect(wrapper.text()).toContain('7 análisis')
  })

  it('activar llama a su endpoint', async () => {
    const wrapper = await montar(`/plantillas/${ID_PLANTILLA}`)

    await wrapper.find('#activar-version-1').trigger('click')
    await flushPromises()

    expect(cliente.PUT).toHaveBeenCalledWith(
      '/api/v1/plantillas/{plantilla_id}/versiones/{version}/activar',
      {
        params: { path: { plantilla_id: ID_PLANTILLA, version: 1 } },
      },
    )
  })

  it('desactivar pide confirmacion y luego llama a su endpoint', async () => {
    const wrapper = await montar(`/plantillas/${ID_PLANTILLA}`)

    await wrapper.find('#desactivar-version-2').trigger('click')
    await flushPromises()

    // Nada se desactiva sin confirmar.
    expect(cliente.PUT).not.toHaveBeenCalled()
    expect(wrapper.find('#confirmar-desactivar').exists()).toBe(true)

    await wrapper.find('#confirmar-desactivar').trigger('click')
    await flushPromises()

    expect(cliente.PUT).toHaveBeenCalledWith(
      '/api/v1/plantillas/{plantilla_id}/versiones/{version}/desactivar',
      {
        params: { path: { plantilla_id: ID_PLANTILLA, version: 2 } },
      },
    )
  })
})
