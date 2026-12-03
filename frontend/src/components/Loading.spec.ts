import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import Loading from '@/components/Loading.vue'

describe('Loading', () => {
  it('shows the loading message', () => {
    const wrapper = mount(Loading)

    expect(wrapper.text()).toContain('Loading...')
  })
})
