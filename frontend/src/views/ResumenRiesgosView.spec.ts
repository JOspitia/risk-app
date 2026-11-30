import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ obtenerResumenRiesgos: vi.fn() }))

vi.mock('@/services/riesgos', () => ({ obtenerResumenRiesgos: api.obtenerResumenRiesgos }))
vi.mock('@/services/informeRiesgos', () => ({ descargarInformeRiesgos: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))

import ResumenRiesgosView from '@/views/ResumenRiesgosView.vue'
import type { ResumenRiesgos } from '@/services/riesgos'

const riesgoBase = {
  id: 'risk-1',
  documento_id: 'document-1',
  documento_nombre: 'pentest.pdf',
  servicio: 'Payments API',
  version_servicio: '2.1',
  nombre_evaluacion: 'Payments API assessment',
  owner_defecto_nombre: 'Service owner',
  owner_defecto_email: null,
  fecha_vencimiento_pentest: null,
  analisis_id: null,
  clave: 'C.1',
  titulo: 'Authorization issue',
  descripcion: null,
  confianza: null,
  evidencia: null,
  datos: { codigo: 'C.1' },
  detectado_en_analisis: true,
  estado: 'en_remediacion',
  responsable: 'Alex Owner',
  fecha_objetivo: '2099-12-31',
  decision: null,
  decision_fecha: null,
  notas: null,
  vencido: false,
  creado_en: '2026-11-29T10:00:00Z',
  actualizado_en: '2026-11-29T10:00:00Z',
} as ResumenRiesgos['requieren_atencion'][number]

describe('ResumenRiesgosView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.obtenerResumenRiesgos.mockResolvedValue({
      abiertos: 1,
      vencidos: 0,
      seguimientos_pendientes: 1,
      aceptaciones_vigentes: 0,
      requieren_atencion: [riesgoBase],
      por_estado: { en_remediacion: 1 },
      por_pentest: [],
    })
  })

  it('shows management status and deadline context in Needs attention', async () => {
    const wrapper = mount(ResumenRiesgosView, {
      global: {
        stubs: {
          RouterLink: {
            props: ['to'],
            template: '<a :data-destination="JSON.stringify(to)"><slot /></a>',
          },
        },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Ordered by overdue status and nearest remediation target.')
    expect(wrapper.text()).toContain('pentest.pdf · In remediation · Alex Owner')
    expect(wrapper.text()).toContain('Due in')
    expect(wrapper.text()).toContain('Dec 31, 2099')
    const vulnerabilityLink = wrapper.findAll('a').find((link) => link.text().includes('Authorization issue'))
    expect(vulnerabilityLink?.attributes('data-destination')).toContain(riesgoBase.documento_id)
    expect(vulnerabilityLink?.attributes('data-destination')).toContain(riesgoBase.id)
  })

  it('explains when an attention item has no target date', async () => {
    api.obtenerResumenRiesgos.mockResolvedValue({
      abiertos: 1,
      vencidos: 0,
      seguimientos_pendientes: 1,
      aceptaciones_vigentes: 0,
      requieren_atencion: [{ ...riesgoBase, fecha_objetivo: null }],
      por_estado: { abierta: 1 },
      por_pentest: [],
    })
    const wrapper = mount(ResumenRiesgosView, {
      global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Follow-up required · No target date')
  })

  it('highlights upcoming deadlines and displays severity without using it as priority', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-30T12:00:00Z'))
    api.obtenerResumenRiesgos.mockResolvedValue({
      abiertos: 1,
      vencidos: 0,
      seguimientos_pendientes: 1,
      aceptaciones_vigentes: 0,
      requieren_atencion: [{
        ...riesgoBase,
        fecha_objetivo: '2026-12-02',
        datos: { codigo: 'C.1', severity: 'Critical' },
      }],
      por_estado: { abierta: 1 },
      por_pentest: [],
    })
    const wrapper = mount(ResumenRiesgosView, {
      global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Due in 2 days · Dec 2, 2026')
    expect(wrapper.text()).toContain('Severity as reported: Critical')
    expect(wrapper.text()).toContain('does not determine priority')
    const vulnerabilityRow = wrapper.findAll('li').find((item) => item.text().includes('Authorization issue'))
    expect(vulnerabilityRow?.classes()).toContain('border-error')
    vi.useRealTimers()
  })

})
