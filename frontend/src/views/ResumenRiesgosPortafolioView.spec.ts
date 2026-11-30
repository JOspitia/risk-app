import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ obtenerResumenRiesgos: vi.fn() }))

vi.mock('@/services/riesgos', () => ({ obtenerResumenRiesgos: api.obtenerResumenRiesgos }))
vi.mock('@/services/informeRiesgos', () => ({ descargarInformeRiesgos: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))

import ResumenRiesgosView from '@/views/ResumenRiesgosView.vue'

describe('ResumenRiesgosView portfolio', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.obtenerResumenRiesgos.mockResolvedValue({
      abiertos: 8,
      vencidos: 0,
      seguimientos_pendientes: 1,
      aceptaciones_vigentes: 1,
      requieren_atencion: [],
      por_estado: { abierta: 8, aceptada: 1 },
      por_pentest: [
        {
          documento_id: 'document-portfolio-11',
          servicio: 'Synthetic web application',
          version_servicio: '1.1',
          nombre_evaluacion: 'Synthetic vulnerability assessment 1.1',
          total_vulnerabilidades: 4,
          owner: 'Admin de Prueba',
          fecha_vencimiento: '2026-12-12',
          por_estado: { abierta: 3, en_remediacion: 1 },
        },
        {
          documento_id: 'document-portfolio-10',
          servicio: 'Synthetic web application',
          version_servicio: '1.0',
          nombre_evaluacion: 'Synthetic vulnerability assessment 1.0',
          total_vulnerabilidades: 6,
          owner: 'Admin de Prueba',
          fecha_vencimiento: '2026-12-12',
          por_estado: { abierta: 5, aceptada: 1 },
        },
      ],
    })
  })

  it('keeps portfolio status and pentest breakdown visible without a disclosure click', async () => {
    const wrapper = mount(ResumenRiesgosView, {
      global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
    })
    await flushPromises()

    expect(wrapper.find('details').exists()).toBe(false)
    expect(wrapper.text()).toContain('Portfolio breakdown')
    expect(wrapper.text()).toContain('Vulnerability status')
    expect(wrapper.text()).toContain('Synthetic web application')
    expect(wrapper.text()).toContain('Version 1.1')
    expect(wrapper.text()).toContain('Version 1.0')
    expect(wrapper.text()).toContain('Open')
    expect(wrapper.text()).toContain('Accepted')
    expect(wrapper.text()).toContain('Expires 2026-12-12')
    const texto = wrapper.text()
    expect(texto.indexOf('Portfolio breakdown')).toBeLessThan(texto.indexOf('Open vulnerabilities'))
    expect(texto.indexOf('Open vulnerabilities')).toBeLessThan(texto.indexOf('Needs attention'))
  })
})
