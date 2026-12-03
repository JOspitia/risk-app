import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import StatusBadge from '@/components/StatusBadge.vue'

describe('StatusBadge', () => {
  it('shows the label with the semantic color for its tone', () => {
    const wrapper = mount(StatusBadge, {
      props: { text: 'Active', tone: 'success' },
    })

    expect(wrapper.text()).toBe('Active')
    expect(wrapper.classes()).toContain('bg-success-subtle')
    expect(wrapper.classes()).toContain('text-success-text')
    // The status dot is circular; the 2 px radius belongs to the badge.
    expect(wrapper.classes()).toContain('rounded-badge')
  })
})
