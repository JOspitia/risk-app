import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import Cargando from '@/components/Cargando.vue'

describe('Cargando', () => {
  it('dice que esta cargando', () => {
    const wrapper = mount(Cargando)

    expect(wrapper.text()).toContain('Cargando...')
  })
})
