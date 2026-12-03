import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ProgressBar from '@/components/ProgressBar.vue'

describe('ProgressBar', () => {
  it('exposes progress and an accessible label', () => {
    const wrapper = mount(ProgressBar, {
      props: { percentage: 43, label: 'Model download' },
    })

    const barra = wrapper.get('[role="progressbar"]')
    expect(barra.attributes('aria-label')).toBe('Model download')
    expect(barra.attributes('aria-valuenow')).toBe('43')
    expect(barra.find('div').attributes('style')).toContain('width: 43%')
  })
})
