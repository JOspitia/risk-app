import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import Dialog from '@/components/Dialog.vue'

describe('Dialog', () => {
  it('shows the title and content when open', () => {
    const wrapper = mount(Dialog, {
      props: { open: true, title: 'Deactivate the account' },
      slots: { default: '<p>The account will no longer be able to sign in.</p>' },
    })

    expect(wrapper.text()).toContain('Deactivate the account')
    expect(wrapper.text()).toContain('The account will no longer be able to sign in.')
    expect(wrapper.find('[role="dialog"]').attributes('aria-modal')).toBe('true')
    expect(wrapper.find('[role="dialog"]').classes()).toContain('max-h-[calc(100dvh-2rem)]')
    expect(wrapper.find('[role="dialog"] > div').classes()).toContain('overflow-y-auto')
  })

  it('closes when Escape is pressed', async () => {
    const wrapper = mount(Dialog, {
      props: { open: true, title: 'Deactivate the account' },
    })

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()

    expect(wrapper.emitted('close')).toHaveLength(1)
  })
})
