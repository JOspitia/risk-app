import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import InlineNotice from '@/components/InlineNotice.vue'

describe('InlineNotice', () => {
  it('shows the message and announces it as an error', () => {
    const wrapper = mount(InlineNotice, {
      props: { message: 'The organization.manage permission is required' },
    })

    expect(wrapper.text()).toContain(
      'The organization.manage permission is required',
    )
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })
})
