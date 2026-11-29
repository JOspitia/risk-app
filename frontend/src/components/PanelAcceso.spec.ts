import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import PanelAcceso from '@/components/PanelAcceso.vue'

describe('PanelAcceso', () => {
  it('dice las tres propiedades del analisis, con su texto', () => {
    const wrapper = mount(PanelAcceso)

    const texto = wrapper.text()
    expect(texto).toContain('El analisis ocurre en su equipo')
    expect(texto).toContain('Sin APIs de terceros')
    expect(texto).toContain('Archivo en almacenamiento privado')
  })

  it('explica el detalle de cada propiedad', () => {
    const wrapper = mount(PanelAcceso)

    const texto = wrapper.text()
    expect(texto).toContain('se ejecutan en el navegador')
    expect(texto).toContain('salen a ningun servicio externo')
    expect(texto).toContain('con acceso por permisos y borrado a peticion')
  })

  it('el titulo es un encabezado con nombre accesible', () => {
    const wrapper = mount(PanelAcceso)

    const titulo = wrapper.find('h2')
    expect(titulo.exists()).toBe(true)
    expect(wrapper.find('section').attributes('aria-labelledby')).toBe(
      titulo.attributes('id'),
    )
  })

  it('los iconos son decorativos y no se anuncian', () => {
    const wrapper = mount(PanelAcceso)

    const iconos = wrapper.findAll('svg')
    expect(iconos.length).toBe(3)
    for (const icono of iconos) {
      expect(icono.attributes('aria-hidden')).toBe('true')
    }
  })
})
