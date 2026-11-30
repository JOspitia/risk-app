import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  listarRiesgos: vi.fn(),
  listarSeguimientos: vi.fn(),
  listarAceptaciones: vi.fn(),
  obtenerRiesgo: vi.fn(),
  actualizarRiesgo: vi.fn(),
  registrarSeguimiento: vi.fn(),
  replace: vi.fn(),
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
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ replace: api.replace }),
}))
vi.mock('@/stores/permisos', () => ({
  usePermisosStore: () => ({ tiene: (permiso: string) => permiso === 'riesgos.editar' }),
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
    api.listarRiesgos.mockResolvedValue({ datos: [riesgo], page: 1, size: 20, total: 1 })
    api.listarSeguimientos.mockResolvedValue([])
    api.listarAceptaciones.mockResolvedValue([])
  })

  it('muestra el codigo de negocio sin reemplazar la clave estable, el documento y la gestion', async () => {
    const wrapper = mount(PortafolioListaRiesgos, { props: { modo: 'todos' } })
    await flushPromises()

    expect(wrapper.text()).toContain('C.1')
    expect(wrapper.text()).toContain('Hallazgo de prueba')
    expect(wrapper.text()).toContain('API · v2')
    expect(wrapper.text()).toContain('Score · severity')
    expect(wrapper.text()).toContain('9.1 · Critical')
    expect(wrapper.text()).toContain('informe.pdf')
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
})
