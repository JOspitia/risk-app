import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  listarRiesgos: vi.fn(),
  listarSeguimientos: vi.fn(),
  listarAceptaciones: vi.fn(),
  obtenerRiesgo: vi.fn(),
  actualizarRiesgo: vi.fn(),
  listarRespuestasRiesgo: vi.fn(),
  subirRespuestaRiesgo: vi.fn(),
  abrirRespuestaRiesgo: vi.fn(),
  registrarSeguimiento: vi.fn(),
  replace: vi.fn(),
  routeQuery: {} as Record<string, string>,
}))

vi.mock('@/services/riesgos', () => ({
  listarRiesgos: api.listarRiesgos,
  listarSeguimientos: api.listarSeguimientos,
  listarAceptaciones: api.listarAceptaciones,
  obtenerRiesgo: api.obtenerRiesgo,
  actualizarRiesgo: api.actualizarRiesgo,
  registrarSeguimiento: api.registrarSeguimiento,
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: api.routeQuery }),
  useRouter: () => ({ replace: api.replace }),
}))
vi.mock('@/stores/permisos', () => ({
  usePermisosStore: () => ({ tiene: (permiso: string) => permiso === 'riesgos.editar' }),
}))
vi.mock('@/services/respuestasRiesgo', () => ({
  listarRespuestasRiesgo: api.listarRespuestasRiesgo,
  subirRespuestaRiesgo: api.subirRespuestaRiesgo,
  abrirRespuestaRiesgo: api.abrirRespuestaRiesgo,
}))

import PortafolioListaRiesgos from '@/components/PortafolioListaRiesgos.vue'
import type { Riesgo } from '@/services/riesgos'

const riesgo = {
  id: '00000000-0000-0000-0000-000000000001',
  documento_id: '00000000-0000-0000-0000-000000000002',
  documento_nombre: 'informe.pdf',
  servicio: 'API',
  version_servicio: '2',
  nombre_evaluacion: 'Pentest de prueba',
  owner_defecto_nombre: 'Owner de prueba',
  owner_defecto_email: null,
  fecha_vencimiento_pentest: null,
  analisis_id: null,
  clave: 'clave-opaca-estable',
  titulo: 'Hallazgo de prueba',
  descripcion: 'Descripcion',
  confianza: 'alta',
  evidencia: null,
  datos: { codigo: 'C.1', puntaje: 9.1, severidad: 'Critical' },
  detectado_en_analisis: true,
  estado: 'abierta',
  responsable: null,
  fecha_objetivo: null,
  decision: null,
  decision_fecha: null,
  notas: null,
  vencido: false,
  creado_en: '2026-11-29T10:00:00Z',
  actualizado_en: '2026-11-29T10:00:00Z',
} satisfies Riesgo

describe('PortafolioListaRiesgos', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.routeQuery = {}
    api.listarRiesgos.mockResolvedValue({ datos: [riesgo], page: 1, size: 20, total: 1 })
    api.listarSeguimientos.mockResolvedValue([])
    api.listarAceptaciones.mockResolvedValue([])
    api.listarRespuestasRiesgo.mockResolvedValue([])
  })

  it('muestra solo los datos clave en la tabla y deja el detalle al abrir la vulnerabilidad', async () => {
    const wrapper = mount(PortafolioListaRiesgos, { props: { modo: 'todos' } })
    await flushPromises()

    expect(wrapper.text()).toContain('C.1')
    expect(wrapper.text()).toContain('Hallazgo de prueba')
    expect(wrapper.text()).toContain('API · v2')
    expect(wrapper.text()).not.toContain('Score · severity')
    expect(wrapper.text()).not.toContain('9.1 · Critical')
    expect(wrapper.text()).not.toContain('informe.pdf')
    expect(wrapper.find('details').attributes('open')).toBeUndefined()
    expect(wrapper.text()).toContain('API · 2 — Pentest de prueba')
    expect(wrapper.text()).toContain('Open')
    expect(wrapper.text()).toContain('Unassigned')
    expect(api.listarRiesgos).toHaveBeenCalledWith({ page: 1, size: 20 })
  })

  it('presenta el estado vacio de la bandeja de aceptaciones', async () => {
    const wrapper = mount(PortafolioListaRiesgos, { props: { modo: 'aceptaciones' } })
    await flushPromises()

    expect(api.listarAceptaciones).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('No vulnerabilities to display')
  })

  it('agrupa aceptaciones por pentest y nunca muestra la clave UUID', async () => {
    api.listarAceptaciones.mockResolvedValue([
      {
        ...riesgo,
        clave: '12345678-1234-1234-1234-123456789012',
        datos: {},
      },
    ])
    const wrapper = mount(PortafolioListaRiesgos, { props: { modo: 'aceptaciones' } })
    await flushPromises()

    expect(wrapper.text()).toContain('API · 2 — Pentest de prueba')
    expect(wrapper.text()).toContain('Finding')
    expect(wrapper.text()).toContain('Hallazgo de prueba')
    expect(wrapper.text()).not.toContain('12345678-1234-1234-1234-123456789012')
  })

  it('abre directamente el detalle solicitado por riesgo_id sin depender de su posicion en el listado', async () => {
    api.routeQuery = {
      documento_id: riesgo.documento_id,
      riesgo_id: riesgo.id,
    }
    api.obtenerRiesgo.mockResolvedValue({ riesgo, historial: [] })

    mount(PortafolioListaRiesgos, { props: { modo: 'todos' } })
    await flushPromises()

    expect(api.listarRiesgos).toHaveBeenCalledWith(expect.objectContaining({
      documento_id: riesgo.documento_id,
      size: 20,
    }))
    expect(api.obtenerRiesgo).toHaveBeenCalledWith(riesgo.id)
  })

  it('muestra el PDF de aceptación y ofrece cargar evidencia sin abrir el detalle', async () => {
    api.listarAceptaciones.mockResolvedValue([
      {
        ...riesgo,
        estado: 'aceptada',
        decision: 'aceptacion',
        decision_fecha: '2027-06-30',
      },
    ])
    api.listarRespuestasRiesgo.mockResolvedValue([
      {
        id: 'archivo-1',
        nombre_archivo: 'risk-acceptance.pdf',
        ruta_archivo: 'user/risk/file.pdf',
        tamano_bytes: 1024,
        creado_en: '2026-11-29T10:00:00Z',
      },
    ])
    const wrapper = mount(PortafolioListaRiesgos, { props: { modo: 'aceptaciones' } })
    await flushPromises()

    expect(wrapper.text()).toContain('Acceptance · 2027-06-30')
    expect(wrapper.text()).toContain('risk-acceptance.pdf')
    expect(wrapper.text()).toContain('Add acceptance PDF')
    expect(wrapper.findAll('button').some((button) => button.text().includes('Add acceptance PDF'))).toBe(true)
    expect(wrapper.find('details').exists()).toBe(false)

    const input = wrapper.get('input[type="file"]')
    Object.defineProperty(input.element, 'files', {
      value: [new File(['%PDF-1.4'], 'new-acceptance.pdf', { type: 'application/pdf' })],
    })
    await input.trigger('change')
    await flushPromises()

    expect(api.subirRespuestaRiesgo).toHaveBeenCalledWith(
      riesgo.id,
      expect.objectContaining({ name: 'new-acceptance.pdf' }),
    )
  })
})
