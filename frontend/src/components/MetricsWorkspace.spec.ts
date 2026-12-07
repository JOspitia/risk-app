import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

// The chart is a canvas: the environment of the test has none. The stub keeps
// the component tree, and the values are asserted through the table that the
// chart publishes for the screen readers.
vi.mock('vue-chartjs', () => ({
  Bar: {
    name: 'Bar',
    props: ['data', 'options'],
    render() {
      return null
    },
  },
}))

vi.mock('@/stores/theme', () => ({
  useThemeStore: () => ({ isDark: true }),
}))

import MetricWidget from '@/components/MetricWidget.vue'
import MetricsWorkspace from '@/components/MetricsWorkspace.vue'
import type { MetricResult } from '@/services/metrics'
import type { MetricWidget as Widget } from '@/shared/metrics'

function widget(overrides: Partial<Widget> = {}): Widget {
  return {
    metric: 'open',
    dimension: 'none',
    scope: 'organization',
    period_days: 0,
    threshold_days: 0,
    service: null,
    ...overrides,
  }
}

function result(overrides: Partial<MetricResult> = {}): MetricResult {
  return {
    widget: widget(),
    total: 0,
    truncated: false,
    buckets: [],
    ...overrides,
  }
}

describe('MetricsWorkspace', () => {
  it('shows one widget per result of the layout', () => {
    const wrapper = mount(MetricsWorkspace, {
      props: {
        results: [
          result({ widget: widget({ metric: 'open' }), total: 4 }),
          result({ widget: widget({ metric: 'overdue' }), total: 1 }),
        ],
        configurable: true,
      },
    })

    const widgets = wrapper.findAllComponents(MetricWidget)
    expect(widgets).toHaveLength(2)
    expect(wrapper.text()).toContain('Open vulnerabilities')
    expect(wrapper.text()).toContain('Overdue')
  })

  it('offers the configuration only to a user who may arrange it', async () => {
    const wrapper = mount(MetricsWorkspace, {
      props: { results: [result()], configurable: false },
    })

    expect(wrapper.find('button').exists()).toBe(false)

    await wrapper.setProps({ configurable: true })
    expect(wrapper.text()).toContain('Customize')
  })

  it('asks to open the configuration when the user clicks the action', async () => {
    const wrapper = mount(MetricsWorkspace, {
      props: { results: [result()], configurable: true },
    })

    await wrapper.find('button').trigger('click')

    expect(wrapper.emitted('configure')).toHaveLength(1)
  })
})

describe('MetricWidget', () => {
  it('shows the total when the widget has no grouping', () => {
    const wrapper = mount(MetricWidget, {
      props: { result: result({ total: 7 }) },
    })

    expect(wrapper.text()).toContain('7')
    expect(wrapper.text()).toContain('Open vulnerabilities')
    expect(wrapper.text()).toContain('the organization')
  })

  it('shows every group with its count when the widget is grouped', () => {
    const wrapper = mount(MetricWidget, {
      props: {
        result: result({
          widget: widget({ metric: 'open', dimension: 'service' }),
          total: 5,
          buckets: [
            { bucket: 'API', count: 3 },
            { bucket: 'Web', count: 2 },
          ],
        }),
      },
    })

    expect(wrapper.text()).toContain('API')
    expect(wrapper.text()).toContain('Web')
    expect(wrapper.text()).toContain('by service')
    expect(wrapper.findComponent({ name: 'Bar' }).exists()).toBe(true)
  })

  it('publishes every count as text for the screen readers', () => {
    const wrapper = mount(MetricWidget, {
      props: {
        result: result({
          widget: widget({ metric: 'open', dimension: 'service' }),
          total: 5,
          buckets: [
            { bucket: 'API', count: 3 },
            { bucket: 'Web', count: 2 },
          ],
        }),
      },
    })

    const rows = wrapper.findAll('table tbody tr')
    expect(rows).toHaveLength(2)
    expect(rows[0]?.text()).toContain('API')
    expect(rows[0]?.text()).toContain('3')
    expect(rows[1]?.text()).toContain('Web')
    expect(rows[1]?.text()).toContain('2')
  })

  it('says when the answer was cut', () => {
    const wrapper = mount(MetricWidget, {
      props: {
        result: result({
          widget: widget({ dimension: 'service' }),
          truncated: true,
          buckets: [{ bucket: 'API', count: 3 }],
        }),
      },
    })

    expect(wrapper.text()).toContain('Only the first groups are shown.')
  })
})
