import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'

describe('AvisoEnLinea', () => {
  it('muestra el mensaje y se anuncia como error', () => {
    const wrapper = mount(AvisoEnLinea, {
      props: { mensaje: 'El permiso organizacion.gestionar es obligatorio' },
    })

    expect(wrapper.text()).toContain(
      'El permiso organizacion.gestionar es obligatorio',
    )
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })
})
