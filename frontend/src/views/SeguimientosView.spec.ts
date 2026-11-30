import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const dobles = vi.hoisted(() => ({
  get: vi.fn(),
  listarSeguimientos: vi.fn(),
  listarSeguimientosPentest: vi.fn(),
  registrarSeguimientoPentest: vi.fn(),
}))

vi.mock('@/api/cliente', () => ({
  cliente: { GET: dobles.get },
  errorDeLaRespuesta: (_error: unknown, estado: number) => new Error(`API ${estado}`),
}))

vi.mock('@/services/riesgos', () => ({
  listarSeguimientos: dobles.listarSeguimientos,
  listarSeguimientosPentest: dobles.listarSeguimientosPentest,
  registrarSeguimientoPentest: dobles.registrarSeguimientoPentest,
}))

vi.mock('@/services/respuestasRiesgo', () => ({
  abrirRespuestaRiesgo: vi.fn(),
  listarRespuestasPentest: vi.fn(),
}))

import SeguimientosView from '@/views/SeguimientosView.vue'

describe('SeguimientosView history', () => {
  beforeEach(() => {
    dobles.get.mockResolvedValue({
      response: { ok: true },
      data: { data: { documentos: [] } },
    })
    dobles.listarSeguimientos.mockResolvedValue([])
    dobles.listarSeguimientosPentest.mockResolvedValue([
      {
        id: 'follow-up-1',
        documento_id: 'document-1',
        usuario_id: 'user-1',
        servicio: 'Synthetic web application',
        version_servicio: '1.0',
        nombre_evaluacion: 'Synthetic vulnerability assessment',
        documento_nombre: 'report.pdf',
        nota: 'This is a local Mailpit delivery test.',
        destinatarios: [],
        correo_estado: 'error',
        creado_en: '2026-11-30T10:23:10Z',
        vulnerabilidades: [
          {
            riesgo_id: 'risk-1',
            clave: 'C.1',
            titulo: 'Broken object-level authorization in invoice API',
          },
          {
            riesgo_id: 'risk-2',
            clave: 'C.2',
            titulo: 'Password-reset tokens not invalidated after use',
          },
        ],
      },
      {
        id: 'follow-up-2',
        documento_id: 'document-1',
        usuario_id: 'user-1',
        servicio: 'Synthetic web application',
        version_servicio: '1.0',
        nombre_evaluacion: 'Synthetic vulnerability assessment',
        documento_nombre: 'report.pdf',
        nota: 'A local SMTP connectivity check.',
        destinatarios: [],
        correo_estado: 'enviado',
        creado_en: '2026-11-30T10:12:02Z',
        vulnerabilidades: [
          { riesgo_id: 'risk-1', clave: 'C.1', titulo: 'Broken object-level authorization in invoice API' },
        ],
      },
      {
        id: 'follow-up-3',
        documento_id: 'document-1',
        usuario_id: 'user-1',
        servicio: 'Synthetic web application',
        version_servicio: '1.0',
        nombre_evaluacion: 'Synthetic vulnerability assessment',
        documento_nombre: 'report.pdf',
        nota: 'Example follow up',
        destinatarios: [],
        correo_estado: 'error',
        creado_en: '2026-11-30T09:57:31Z',
        vulnerabilidades: [
          { riesgo_id: 'risk-2', clave: 'C.2', titulo: 'Password-reset tokens not invalidated after use' },
        ],
      },
    ])
  })

  it('presents each follow-up as a timeline entry with distinct sections', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/seguimientos', component: SeguimientosView },
        { path: '/resumen', component: { template: '<div />' } },
        { path: '/riesgos', component: { template: '<div />' } },
        { path: '/aceptaciones', component: { template: '<div />' } },
        { path: '/reportes', component: { template: '<div />' } },
      ],
    })
    await router.push('/seguimientos')
    await router.isReady()
    const wrapper = mount(SeguimientosView, { global: { plugins: [router] } })
    await flushPromises()

    const historial = wrapper.find('[aria-label="Follow-up history for Synthetic web application"]')
    expect(historial.find('ol').exists()).toBe(true)
    expect(historial.text()).toContain('Synthetic vulnerability assessment')
    expect(historial.text()).toContain('Follow-up')
    expect(historial.text()).toContain('Selected vulnerabilities (2)')
    expect(historial.text()).toContain('C.1')
    expect(historial.text()).toContain('Broken object-level authorization in invoice API')
    expect(historial.text()).toContain('C.2')
    expect(historial.text()).toContain('Follow-up note')
    expect(historial.text()).toContain('This is a local Mailpit delivery test.')
    expect(historial.text()).toContain('Email delivery failed')
    expect(historial.text()).toContain('Edit and retry email')
  })

  it('filters history entries and reports the visible result count', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/seguimientos', component: SeguimientosView },
        { path: '/resumen', component: { template: '<div />' } },
        { path: '/riesgos', component: { template: '<div />' } },
        { path: '/aceptaciones', component: { template: '<div />' } },
        { path: '/reportes', component: { template: '<div />' } },
      ],
    })
    await router.push('/seguimientos')
    await router.isReady()
    const wrapper = mount(SeguimientosView, { global: { plugins: [router] } })
    await flushPromises()

    await wrapper.get('input[placeholder="Report, vulnerability, or note"]').setValue('broken')
    await flushPromises()

    expect(wrapper.text()).toContain('Follow-up history (2 of 3)')
    expect(wrapper.findAll('[aria-label="Follow-up history for Synthetic web application"] ol > li'))
      .toHaveLength(2)
    expect(wrapper.text()).toContain('Broken object-level authorization in invoice API')
    // The first matching follow-up retains all its selected vulnerabilities.
    expect(wrapper.text()).toContain('Password-reset tokens not invalidated after use')
    expect(wrapper.text()).not.toContain('Example follow up')
  })
})
