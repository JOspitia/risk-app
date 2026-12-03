import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import SignInPanel from '@/components/SignInPanel.vue'

describe('SignInPanel', () => {
  it('shows the three analysis properties and their titles', () => {
    const wrapper = mount(SignInPanel)

    const text = wrapper.text()
    expect(text).toContain('Analysis runs on your device')
    expect(text).toContain('No third-party APIs')
    expect(text).toContain('File stored privately')
  })

  it('explains each property in detail', () => {
    const wrapper = mount(SignInPanel)

    const text = wrapper.text()
    expect(text).toContain('run in your browser')
    expect(text).toContain('is sent to an external service')
    expect(text).toContain('protected by permissions and deleted on request')
  })

  it('provides an accessible name for the heading', () => {
    const wrapper = mount(SignInPanel)

    const heading = wrapper.find('h2')
    expect(heading.exists()).toBe(true)
    expect(wrapper.find('section').attributes('aria-labelledby')).toBe(
      heading.attributes('id'),
    )
  })

  it('marks the icons as decorative so they are not announced', () => {
    const wrapper = mount(SignInPanel)

    const icons = wrapper.findAll('svg')
    expect(icons.length).toBe(3)
    for (const icon of icons) {
      expect(icon.attributes('aria-hidden')).toBe('true')
    }
  })
})
