import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'

const doubles = vi.hoisted(() => ({
  actualizarPentest: vi.fn(),
  listarRiesgos: vi.fn(),
  listarArchivosRespuestaPentest: vi.fn(),
  listarRespuestasRiesgo: vi.fn(),
  get: vi.fn(),
}))

vi.mock('@/api/cliente', () => ({
  cliente: { GET: doubles.get },
  errorDeLaRespuesta: (_error: unknown, status: number) => new Error(`API ${status}`),
}))
vi.mock('@/services/riesgos', () => ({
  actualizarPentest: doubles.actualizarPentest,
  listarRiesgos: doubles.listarRiesgos,
  registrarSeguimientoPentest: vi.fn(),
}))
vi.mock('@/services/respuestasRiesgo', () => ({
  abrirRespuestaRiesgo: vi.fn(),
  listarArchivosRespuestaPentest: doubles.listarArchivosRespuestaPentest,
  listarRespuestasRiesgo: doubles.listarRespuestasRiesgo,
  subirRespuestaPentest: vi.fn(),
  subirRespuestaRiesgo: vi.fn(),
}))

import RiesgosView from '@/views/RiesgosView.vue'

const DOCUMENTO_ID = '3dea190a-b641-58ec-ad56-8c4e88daff71'
const PENTEST = {
  documento_id: DOCUMENTO_ID,
  nombre_archivo: 'report.pdf',
  servicio: 'Synthetic web application',
  version_servicio: '1.0',
  nombre_evaluacion: 'Synthetic vulnerability assessment',
  owner_defecto_nombre: 'Admin de Prueba',
  owner_defecto_email: 'admin@example.test',
  fecha_reporte: null,
  fecha_vencimiento: null,
}

describe('RiesgosView pentest metadata', () => {
  it('edits and saves report fields and updates the selected pentest', async () => {
    doubles.get.mockResolvedValue({
      response: { ok: true },
      data: { data: { documentos: [PENTEST] } },
    })
    doubles.listarRiesgos.mockResolvedValue({ datos: [] })
    doubles.listarArchivosRespuestaPentest.mockResolvedValue([])
    doubles.listarRespuestasRiesgo.mockResolvedValue([])
    doubles.actualizarPentest.mockImplementation(async (_id, values) => ({
      documento_id: DOCUMENTO_ID,
      ...values,
    }))

    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/riesgos', component: RiesgosView },
        { path: '/resumen', component: { template: '<div />' } },
        { path: '/seguimientos', component: { template: '<div />' } },
        { path: '/aceptaciones', component: { template: '<div />' } },
      ],
    })
    await router.push(`/riesgos?documento_id=${DOCUMENTO_ID}`)
    await router.isReady()
    const wrapper = mount(RiesgosView, {
      global: { plugins: [router], stubs: { PortafolioListaRiesgos: true } },
    })
    await flushPromises()

    const botonEditar = wrapper.findAll('button').find((button) =>
      button.text().includes('Edit pentest details'),
    )
    expect(botonEditar).toBeDefined()
    await botonEditar?.trigger('click')
    await flushPromises()
    const campos = wrapper.findAll('input')
    await campos[3]?.setValue('New owner')
    await campos[4]?.setValue('new.owner@example.test')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(doubles.actualizarPentest).toHaveBeenCalledWith(
      DOCUMENTO_ID,
      expect.objectContaining({
        owner_defecto_nombre: 'New owner',
        owner_defecto_email: 'new.owner@example.test',
      }),
    )
    expect(wrapper.text()).toContain('New owner')
    expect(wrapper.text()).toContain('Pentest details updated.')
  })
})
