import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import CampoSeleccion from '@/components/CampoSeleccion.vue'

const OPCIONES = [
  { valor: 'admin', texto: 'Administrador' },
  { valor: 'analista', texto: 'Analista' },
]

describe('CampoSeleccion', () => {
  it('la etiqueta esta conectada al campo y el valor elegido se emite', async () => {
    const wrapper = mount(CampoSeleccion, {
      props: {
        etiqueta: 'Rol',
        opciones: OPCIONES,
        placeholder: 'Choose the role',
      },
    })

    const etiqueta = wrapper.find('label')
    const campo = wrapper.find('select')
    expect(campo.attributes('id')).toBe(etiqueta.attributes('for'))
    expect(wrapper.findAll('option')).toHaveLength(3)

    await campo.setValue('admin')

    expect(wrapper.emitted('update:modelValue')).toEqual([['admin']])
  })

  it('el error se marca en el campo y se muestra debajo', () => {
    const wrapper = mount(CampoSeleccion, {
      props: {
        etiqueta: 'Rol',
        opciones: OPCIONES,
        error: 'Choose the role',
      },
    })

    const campo = wrapper.find('select')
    expect(campo.attributes('aria-invalid')).toBe('true')
    expect(campo.classes()).toContain('border-error')
    expect(wrapper.text()).toContain('Choose the role')
  })
})
