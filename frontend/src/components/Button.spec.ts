import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import Button from '@/components/Button.vue'

/**
 * Button.
 *
 * The visual variant is chosen with the `variant` prop: the English name the
 * whole project uses (`LinkButton.vue` uses the same one). The Spanish
 * `variante` is gone: there is one name for the same thing.
 */
describe('Button', () => {
  it('renders the secondary variant by default', () => {
    const wrapper = mount(Button, { slots: { default: 'Save' } })

    expect(wrapper.text()).toBe('Save')
    expect(wrapper.classes()).toContain('border-control-border')
    expect(wrapper.classes()).not.toContain('bg-primary')
  })

  it('renders the variant that the `variant` prop selects', () => {
    const wrapper = mount(Button, {
      props: { variant: 'danger' },
      slots: { default: 'Delete' },
    })

    expect(wrapper.classes()).toContain('bg-error')
    expect(wrapper.classes()).toContain('text-white')
  })

  it('declares the `variant` prop and no Spanish alias', () => {
    expect(Object.keys(Button.props ?? {})).toContain('variant')
    expect(Object.keys(Button.props ?? {})).not.toContain('variante')
  })

  it('keeps the square corners and the height of the design system', () => {
    const wrapper = mount(Button, { slots: { default: 'Save' } })

    expect(wrapper.classes()).toContain('h-8')
    expect(wrapper.classes()).not.toContain('rounded')
  })
})
