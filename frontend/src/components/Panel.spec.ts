import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import Panel from '@/components/Panel.vue'

describe('Panel', () => {
  it('shows the title and content', () => {
    const wrapper = mount(Panel, {
      props: { title: 'Role and permission matrix' },
      slots: { default: '<p>Content goes here</p>' },
    })

    expect(wrapper.text()).toContain('Role and permission matrix')
    expect(wrapper.text()).toContain('Content goes here')
  })
})
