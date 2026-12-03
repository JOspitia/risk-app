import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import EmptyState from '@/components/EmptyState.vue'

describe('EmptyState', () => {
  it('describes the empty state and the available next step', () => {
    const wrapper = mount(EmptyState, {
      props: {
        title: 'The role catalog is empty',
        text: 'There are no roles in this organization yet.',
      },
    })

    expect(wrapper.text()).toContain('The role catalog is empty')
    expect(wrapper.text()).toContain(
      'There are no roles in this organization yet.',
    )
  })
})
