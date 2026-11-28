import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import InsigniaEstado from '@/components/InsigniaEstado.vue'

describe('InsigniaEstado', () => {
  it('muestra el texto con el color semantico del tono', () => {
    const wrapper = mount(InsigniaEstado, {
      props: { texto: 'Activo', tono: 'exito' },
    })

    expect(wrapper.text()).toBe('Activo')
    expect(wrapper.classes()).toContain('bg-exito-tenue')
    expect(wrapper.classes()).toContain('text-exito-texto')
    // El punto es un circulo: el radio 2 px es el de la insignia.
    expect(wrapper.classes()).toContain('rounded-insignia')
  })
})
