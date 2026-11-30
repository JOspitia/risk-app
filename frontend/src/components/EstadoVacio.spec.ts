import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import EstadoVacio from '@/components/EstadoVacio.vue'

describe('EstadoVacio', () => {
  it('dice que no hay datos y que se puede hacer', () => {
    const wrapper = mount(EstadoVacio, {
      props: {
        titulo: 'The role catalog is empty',
        texto: 'Todavia no hay roles en esta organizacion.',
      },
    })

    expect(wrapper.text()).toContain('The role catalog is empty')
    expect(wrapper.text()).toContain(
      'Todavia no hay roles en esta organizacion.',
    )
  })
})
