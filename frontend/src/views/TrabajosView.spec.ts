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
  nombre_archivo: 'pentest-report.pdf',
  servicio: 'Cloud platform',
  version_servicio: '2.4',
  nombre_evaluacion: 'Quarterly pentest',
  owner_defecto_nombre: 'Security team',
  fecha_reporte: '2026-11-28',
  fecha_vencimiento: null,
  estado: 'en_proceso',
  progreso: 45,
  paso_actual: 'Block 2 of 4 analyzed.',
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
        mensaje: 'Block 2 completed.',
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

    expect(wrapper.text()).toContain('Analysis tracking')
    expect(wrapper.text()).toContain('In progress')
    expect(wrapper.text()).toContain('Block 2 of 4 analyzed.')
    expect(wrapper.text()).toContain('00:12')
    expect(wrapper.text()).toContain('Quarterly pentest')
    expect(wrapper.text()).toContain('Cloud platform')
    expect(wrapper.text()).toContain('Security team')
    expect(wrapper.text()).not.toContain(trabajo.id)
    expect(wrapper.text()).not.toContain(trabajo.documento_id)

    const verActividades = wrapper.findAll('button').find((boton) => boton.text() === 'View activity')
    expect(verActividades).toBeDefined()
    await verActividades?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Block 2 completed.')
    expect(wrapper.text()).toContain('pages 4–6')
    expect(wrapper.text()).not.toContain(trabajo.id)
    expect(wrapper.text()).not.toContain(trabajo.documento_id)
  })

  it('muestra el estado vacío si todavía no hay trabajos', async () => {
    api.get.mockResolvedValue(respuestaOk([]))
    const wrapper = mount(TrabajosView)
    await flushPromises()

    expect(wrapper.text()).toContain('No analyses started')
  })

  it('ofrece reintentar un trabajo interrumpido y oculta la acción al alcanzar el límite', async () => {
    api.get.mockResolvedValue(respuestaOk([
      { ...trabajo, estado: 'interrumpido', reintentos_reanudacion: 2 },
    ]))
    const wrapper = mount(TrabajosView)
    await flushPromises()

    const reintentar = wrapper.findAll('button').find((boton) => boton.text() === 'Retry analysis')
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
    expect(wrapper.findAll('button').some((boton) => boton.text() === 'Retry analysis')).toBe(false)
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
          mensaje: detalle === 1 ? 'Block 2 completed.' : 'Block 3 completed.',
          pagina_inicio: 4,
          pagina_fin: 6,
          duracion_ms: 3000,
          creado_en: '2026-11-29T10:00:12Z',
        }],
      })
    })
    const wrapper = mount(TrabajosView)
    await flushPromises()
    const verActividades = wrapper.findAll('button').find((boton) => boton.text() === 'View activity')
    await verActividades?.trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Block 2 completed.')

    await vi.advanceTimersByTimeAsync(2000)
    await flushPromises()

    expect(wrapper.text()).toContain('Block 3 completed.')
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('70')
  })
})
