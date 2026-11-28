import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import EstadoVacio from '@/components/EstadoVacio.vue'

describe('EstadoVacio', () => {
  it('dice que no hay datos y que se puede hacer', () => {
    const wrapper = mount(EstadoVacio, {
      props: {
        titulo: 'El catalogo de roles esta vacio',
        texto: 'Todavia no hay roles en esta organizacion.',
      },
    })

    expect(wrapper.text()).toContain('El catalogo de roles esta vacio')
    expect(wrapper.text()).toContain(
      'Todavia no hay roles en esta organizacion.',
    )
  })
})
