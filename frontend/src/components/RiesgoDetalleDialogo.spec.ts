import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import RiesgoDetalleDialogo from '@/components/RiesgoDetalleDialogo.vue'
import type { RiesgoDetalle } from '@/services/riesgos'

const detalle = {
  riesgo: {
    id: 'risk-1',
    documento_id: 'document-1',
    documento_nombre: 'report.pdf',
    servicio: null,
    version_servicio: null,
    nombre_evaluacion: null,
    owner_defecto_nombre: null,
    owner_defecto_email: null,
    fecha_vencimiento_pentest: null,
    analisis_id: null,
    clave: 'C.1',
    titulo: 'Authorization issue',
    descripcion: null,
    confianza: null,
    evidencia: null,
    datos: {},
    detectado_en_analisis: true,
    estado: 'en_remediacion',
    responsable: 'Alex Owner',
    fecha_objetivo: null,
    decision: null,
    decision_fecha: null,
    notas: null,
    vencido: false,
    creado_en: '2026-11-30T10:00:00Z',
    actualizado_en: '2026-11-30T10:00:00Z',
  },
  historial: [{
    id: 'event-1',
    usuario_id: 'actor-1',
    usuario_nombre: 'Jordan Example',
    tipo: 'estado',
    nota: 'Started remediation',
    estado_anterior: 'abierta',
    estado_nuevo: 'en_remediacion',
    creado_en: '2026-11-30T10:08:56Z',
  }],
} as RiesgoDetalle

describe('RiesgoDetalleDialogo', () => {
  it('shows status history as a read-only transition timeline with the actor name', () => {
    const wrapper = mount(RiesgoDetalleDialogo, {
      props: { abierto: true, detalle, editable: false },
    })

    expect(wrapper.text()).toContain('Open')
    expect(wrapper.text()).toContain('In remediation')
    expect(wrapper.text()).toContain('Jordan Example')
    expect(wrapper.text()).not.toContain('actor-1')
    expect(wrapper.find('[aria-labelledby="riesgo-historial"] ol').exists()).toBe(true)
  })

  it('groups management events saved together and shows the shared note only once', () => {
    const detalleConCambiosJuntos = {
      ...detalle,
      historial: [
        { ...detalle.historial[0], id: 'event-decision', tipo: 'decision' },
        { ...detalle.historial[0], id: 'event-owner', tipo: 'asignacion' },
        { ...detalle.historial[0], id: 'event-status' },
      ],
    } as RiesgoDetalle
    const wrapper = mount(RiesgoDetalleDialogo, {
      props: { abierto: true, detalle: detalleConCambiosJuntos, editable: false },
    })

    expect(wrapper.text()).toContain('Management changes')
    expect(wrapper.text()).toContain('Decision updated')
    expect(wrapper.text()).toContain('Owner or target date updated')
    expect(wrapper.text().match(/Started remediation/g)).toHaveLength(1)
  })

  it('filters history and initially limits the timeline to five grouped entries', async () => {
    const detalleLargo = {
      ...detalle,
      historial: Array.from({ length: 7 }, (_, indice) => ({
        ...detalle.historial[0],
        id: `event-${indice}`,
        tipo: indice === 0 ? 'seguimiento' : 'estado',
        creado_en: `2026-11-30T10:${String(indice).padStart(2, '0')}:00Z`,
      })),
    } as RiesgoDetalle
    const wrapper = mount(RiesgoDetalleDialogo, {
      props: { abierto: true, detalle: detalleLargo, editable: false },
    })

    expect(wrapper.findAll('[aria-labelledby="riesgo-historial"] ol > li')).toHaveLength(5)
    await wrapper.get('[aria-label="Filter history"] button:nth-child(2)').trigger('click')
    expect(wrapper.findAll('[aria-labelledby="riesgo-historial"] ol > li')).toHaveLength(5)
    expect(wrapper.text()).toContain('View full history (1 older)')
  })
})
