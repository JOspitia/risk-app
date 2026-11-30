import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import FormularioUsuario from '@/components/FormularioUsuario.vue'

const OPCIONES = [
  { valor: 'admin', texto: 'Administrador' },
  { valor: 'analista', texto: 'Analista' },
]

const ORGANIZACION = 'c41a0000-0000-0000-0000-000000000000'

function montar() {
  return mount(FormularioUsuario, {
    props: {
      organizacionId: ORGANIZACION,
      opciones: OPCIONES,
      enviando: false,
      error: null,
    },
  })
}

describe('FormularioUsuario', () => {
  it('no pide contrasena: la genera el sistema y se manda por correo', () => {
    const wrapper = montar()

    expect(wrapper.find('input[type="password"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('The system generates the password')
  })

  it('un campo obligatorio vacio se marca en su campo y no se manda nada', async () => {
    const wrapper = montar()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('#nombres-error').text()).toContain('Enter the names')
    expect(wrapper.find('#apellido_1-error').text()).toContain(
      'Enter the first surname',
    )
    expect(wrapper.find('#correo-error').text()).toContain('Enter the email')
    expect(wrapper.find('#rol-error').text()).toContain('Choose the role')
    expect(wrapper.emitted('crear')).toBeUndefined()
  })

  it('un correo sin formato valido se marca en el campo del correo', async () => {
    const wrapper = montar()

    await wrapper.find('#nombres').setValue('Luis')
    await wrapper.find('#apellido_1').setValue('Ramirez')
    await wrapper.find('#correo').setValue('luis@@ejemplo')
    await wrapper.find('#rol').setValue('analista')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('#correo-error').text()).toContain(
      'The email is not valid',
    )
    expect(wrapper.emitted('crear')).toBeUndefined()
  })

  it('con los datos completos se emite el alta con la organizacion del administrador', async () => {
    const wrapper = montar()

    await wrapper.find('#nombres').setValue('Luis')
    await wrapper.find('#apellido_1').setValue('Ramirez')
    await wrapper.find('#apellido_2').setValue('Osorio')
    await wrapper.find('#correo').setValue('luis@ejemplo.com')
    await wrapper.find('#rol').setValue('analista')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.emitted('crear')).toEqual([
      [
        {
          nombres: 'Luis',
          apellido_1: 'Ramirez',
          apellido_2: 'Osorio',
          correo: 'luis@ejemplo.com',
          rol: 'analista',
          organizacion_id: ORGANIZACION,
        },
      ],
    ])
  })
})
