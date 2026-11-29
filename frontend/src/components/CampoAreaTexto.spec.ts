import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import CampoAreaTexto from '@/components/CampoAreaTexto.vue'

/**
 * El campo de varias lineas (HU-11).
 *
 * Aqui se comprueba el esqueleto que exige la seccion 10.1 de
 * `docs/ARQUITECTURA-FRONTEND.md`: la etiqueta conectada al campo, la ayuda
 * debajo, el error siempre visible y el `aria-describedby` con los dos.
 */
describe('CampoAreaTexto', () => {
  it('la etiqueta esta conectada al campo con for e id', () => {
    const wrapper = mount(CampoAreaTexto, {
      props: { etiqueta: 'Esquema' },
    })

    const etiqueta = wrapper.find('label')
    const campo = wrapper.find('textarea')

    expect(etiqueta.text()).toBe('Esquema')
    expect(campo.attributes('id')).toBeTruthy()
    expect(campo.attributes('id')).toBe(etiqueta.attributes('for'))
  })

  it('el id que se le pasa es el que usa el campo', () => {
    const wrapper = mount(CampoAreaTexto, {
      props: { id: 'esquema', etiqueta: 'Esquema' },
    })

    expect(wrapper.find('textarea').attributes('id')).toBe('esquema')
    expect(wrapper.find('label').attributes('for')).toBe('esquema')
  })

  it('la ayuda va debajo del campo', () => {
    const wrapper = mount(CampoAreaTexto, {
      props: { id: 'esquema', etiqueta: 'Esquema', ayuda: 'JSON Schema del motor' },
    })

    const html = wrapper.html()
    expect(html.indexOf('<textarea')).toBeLessThan(html.indexOf('JSON Schema del motor'))
    expect(wrapper.find('#esquema-ayuda').exists()).toBe(true)
  })

  it('el error se muestra debajo con role alert', () => {
    const wrapper = mount(CampoAreaTexto, {
      props: { etiqueta: 'Esquema', error: 'El esquema no es un JSON válido' },
    })

    const error = wrapper.find('[role="alert"]')
    expect(error.exists()).toBe(true)
    expect(error.text()).toBe('El esquema no es un JSON válido')

    const html = wrapper.html()
    expect(html.indexOf('<textarea')).toBeLessThan(html.indexOf('El esquema no es un JSON válido'))
  })

  it('el campo describe la ayuda y el error con aria-describedby', () => {
    const wrapper = mount(CampoAreaTexto, {
      props: {
        id: 'esquema',
        etiqueta: 'Esquema',
        ayuda: 'JSON Schema del motor',
        error: 'El esquema no es un JSON válido',
      },
    })

    expect(wrapper.find('textarea').attributes('aria-describedby')).toBe(
      'esquema-ayuda esquema-error',
    )
  })

  it('el campo se marca invalido cuando hay error', () => {
    const conError = mount(CampoAreaTexto, {
      props: { id: 'esquema', etiqueta: 'Esquema', error: 'El esquema no es un JSON válido' },
    })
    expect(conError.find('textarea').attributes('aria-invalid')).toBe('true')
    expect(conError.find('textarea').classes()).toContain('border-error')

    const sinError = mount(CampoAreaTexto, {
      props: { id: 'esquema', etiqueta: 'Esquema' },
    })
    expect(sinError.find('textarea').attributes('aria-invalid')).toBeUndefined()
    expect(sinError.find('textarea').classes()).toContain('border-borde-control')
  })

  it('el modelo se actualiza al escribir', async () => {
    const wrapper = mount(CampoAreaTexto, {
      props: { etiqueta: 'Esquema' },
    })

    await wrapper.find('textarea').setValue('{"type":"object"}')

    expect(wrapper.emitted('update:modelValue')).toEqual([['{"type":"object"}']])
  })

  it('el alto es de varias lineas y no se redimensiona a lo ancho', () => {
    const wrapper = mount(CampoAreaTexto, {
      props: { etiqueta: 'Esquema' },
    })

    const campo = wrapper.find('textarea')
    // Varias lineas: el alto es un parametro del componente.
    expect(Number(campo.attributes('rows'))).toBeGreaterThan(1)
    // La maqueta no se rompe: el campo no se estira a lo ancho.
    expect(campo.classes()).toContain('resize-none')
  })
})
