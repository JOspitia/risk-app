import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import BarraProgreso from '@/components/BarraProgreso.vue'

describe('BarraProgreso', () => {
  it('expone el avance y una etiqueta accesible', () => {
    const wrapper = mount(BarraProgreso, {
      props: { porcentaje: 43, etiqueta: 'Descarga del modelo' },
    })

    const barra = wrapper.get('[role="progressbar"]')
    expect(barra.attributes('aria-label')).toBe('Descarga del modelo')
    expect(barra.attributes('aria-valuenow')).toBe('43')
    expect(barra.find('div').attributes('style')).toContain('width: 43%')
  })
})
