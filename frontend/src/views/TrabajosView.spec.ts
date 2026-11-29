import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ get: vi.fn(), push: vi.fn() }))

vi.mock('@/api/cliente', () => ({
  cliente: { GET: api.get },
  errorDeLaRespuesta: (_error: unknown, estado: number) => new Error(`Error ${estado}`),
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: api.push }) }))

import TrabajosView from '@/views/TrabajosView.vue'

function respuestaOk(data: unknown) {
  return { response: { ok: true, status: 200 }, data: { data } }
}

const trabajo = {
  id: 'a0b00000-0000-0000-0000-000000000000',
  documento_id: 'd0c00000-0000-0000-0000-000000000000',
  estado: 'en_proceso',
  progreso: 45,
  paso_actual: 'Bloque 2 de 4 analizado.',
  modo: 'navegador_local',
  iniciado_en: '2026-11-29T10:00:00Z',
  finalizado_en: null,
  duracion_ms: 12000,
  error_mensaje: null,
  creado_en: '2026-11-29T10:00:00Z',
  reintentos_reanudacion: 0,
  actividades: [],
}

describe('TrabajosView', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    api.get.mockReset()
    api.get.mockImplementation(async (ruta: string) => {
      if (ruta === '/api/v1/trabajos') return respuestaOk([trabajo])
      return respuestaOk({ ...trabajo, actividades: [{
        id_reporte: 'reporte-1',
        tipo: 'bloque',
        mensaje: 'Bloque 2 completado.',
        pagina_inicio: 4,
        pagina_fin: 6,
        duracion_ms: 3000,
        creado_en: '2026-11-29T10:00:12Z',
      }] })
    })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('lista progreso y abre las actividades del trabajo', async () => {
    const wrapper = mount(TrabajosView)
    await flushPromises()

    expect(wrapper.text()).toContain('Seguimiento de análisis')
    expect(wrapper.text()).toContain('En proceso')
    expect(wrapper.text()).toContain('Bloque 2 de 4 analizado.')
    expect(wrapper.text()).toContain('00:12')

    const verActividades = wrapper.findAll('button').find((boton) => boton.text() === 'Ver actividades')
    expect(verActividades).toBeDefined()
    await verActividades?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Bloque 2 completado.')
    expect(wrapper.text()).toContain('páginas 4–6')
  })

  it('muestra el estado vacío si todavía no hay trabajos', async () => {
    api.get.mockResolvedValue(respuestaOk([]))
    const wrapper = mount(TrabajosView)
    await flushPromises()

    expect(wrapper.text()).toContain('No hay análisis iniciados')
  })

  it('ofrece reintentar un trabajo interrumpido y oculta la acción al alcanzar el límite', async () => {
    api.get.mockResolvedValue(respuestaOk([
      { ...trabajo, estado: 'interrumpido', reintentos_reanudacion: 2 },
    ]))
    const wrapper = mount(TrabajosView)
    await flushPromises()

    const reintentar = wrapper.findAll('button').find((boton) => boton.text() === 'Reintentar análisis')
    expect(reintentar).toBeDefined()
    await reintentar?.trigger('click')
    expect(api.push).toHaveBeenCalledWith({
      name: 'documento-analisis',
      params: { id: trabajo.documento_id },
    })

    api.get.mockResolvedValue(respuestaOk([
      { ...trabajo, estado: 'interrumpido', reintentos_reanudacion: 3 },
    ]))
    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('button').some((boton) => boton.text() === 'Reintentar análisis')).toBe(false)
  })

  it('actualiza automáticamente el trabajo seleccionado cada dos segundos', async () => {
    let detalle = 0
    api.get.mockImplementation(async (ruta: string) => {
      if (ruta === '/api/v1/trabajos') {
        return respuestaOk([{ ...trabajo, progreso: detalle === 0 ? 45 : 70 }])
      }
      detalle += 1
      return respuestaOk({
        ...trabajo,
        progreso: detalle === 1 ? 45 : 70,
        actividades: [{
          id_reporte: `reporte-${detalle}`,
          tipo: 'bloque',
          mensaje: detalle === 1 ? 'Bloque 2 completado.' : 'Bloque 3 completado.',
          pagina_inicio: 4,
          pagina_fin: 6,
          duracion_ms: 3000,
          creado_en: '2026-11-29T10:00:12Z',
        }],
      })
    })
    const wrapper = mount(TrabajosView)
    await flushPromises()
    const verActividades = wrapper.findAll('button').find((boton) => boton.text() === 'Ver actividades')
    await verActividades?.trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Bloque 2 completado.')

    await vi.advanceTimersByTimeAsync(2000)
    await flushPromises()

    expect(wrapper.text()).toContain('Bloque 3 completado.')
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('70')
  })
})
