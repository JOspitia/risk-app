import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import SignInPanel from '@/components/SignInPanel.vue'

describe('SignInPanel', () => {
  it('shows the three analysis properties and their titles', () => {
    const wrapper = mount(SignInPanel)

    const texto = wrapper.text()
    expect(texto).toContain('Analysis runs on your device')
    expect(texto).toContain('No third-party APIs')
    expect(texto).toContain('File stored privately')
  })

  it('explains each property in detail', () => {
    const wrapper = mount(SignInPanel)

    const texto = wrapper.text()
    expect(texto).toContain('run in your browser')
    expect(texto).toContain('is sent to an external service')
    expect(texto).toContain('protected by permissions and deleted on request')
  })

  it('provides an accessible name for the heading', () => {
    const wrapper = mount(SignInPanel)

    const titulo = wrapper.find('h2')
    expect(titulo.exists()).toBe(true)
    expect(wrapper.find('section').attributes('aria-labelledby')).toBe(
      titulo.attributes('id'),
    )
  })

  it('marks the icons as decorative so they are not announced', () => {
    const wrapper = mount(SignInPanel)

    const iconos = wrapper.findAll('svg')
    expect(iconos.length).toBe(3)
    for (const icono of iconos) {
      expect(icono.attributes('aria-hidden')).toBe('true')
    }
  })
})
