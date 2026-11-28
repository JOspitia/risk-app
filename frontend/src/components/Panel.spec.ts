import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import Panel from '@/components/Panel.vue'

describe('Panel', () => {
  it('muestra el titulo y el contenido', () => {
    const wrapper = mount(Panel, {
      props: { titulo: 'Matriz de roles y permisos' },
      slots: { default: '<p>El contenido va aqui</p>' },
    })

    expect(wrapper.text()).toContain('Matriz de roles y permisos')
    expect(wrapper.text()).toContain('El contenido va aqui')
  })
})
