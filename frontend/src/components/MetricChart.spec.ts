import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'

// The chart is a canvas: the environment of the test has none. The stubs keep
// the component tree, and the values are asserted through the table that the
// chart publishes for the screen readers and through the options it hands to
// Chart.js.
vi.mock('vue-chartjs', () => ({
  Bar: {
    name: 'Bar',
    props: ['data', 'options', 'plugins'],
    render() {
      return null
    },
  },
  Line: {
    name: 'Line',
    props: ['data', 'options', 'plugins'],
    render() {
      return null
    },
  },
  Doughnut: {
    name: 'Doughnut',
    props: ['data', 'options', 'plugins'],
    render() {
      return null
    },
  },
}))

const theme = { isDark: true }

vi.mock('@/stores/theme', () => ({
  useThemeStore: () => theme,
}))

import MetricChart from '@/components/MetricChart.vue'
import { defaultVisual, type WidgetVisual } from '@/shared/metrics'

const BUCKETS = [
  { bucket: 'API', count: 3 },
  { bucket: 'Web', count: 2 },
]

function visual(overrides: Partial<WidgetVisual> = {}): WidgetVisual {
  return { ...defaultVisual(), ...overrides }
}

function chart(overrides: Partial<WidgetVisual> = {}, total = 5) {
  return mount(MetricChart, {
    props: { buckets: BUCKETS, total, visual: visual(overrides), label: 'Open by service' },
  })
}

describe('MetricChart', () => {
  it('shows the number and its context for the KPI type', () => {
    const wrapper = chart({ type: 'kpi' })

    expect(wrapper.text()).toContain('5')
    expect(wrapper.text()).toContain('2 groups')
    expect(wrapper.text()).toContain('Largest: API (3)')
    expect(wrapper.find('canvas').exists()).toBe(false)
    expect(wrapper.findComponent({ name: 'Bar' }).exists()).toBe(false)
  })

  it('shows the summary table for the table type', () => {
    const wrapper = chart({ type: 'table' })
    const rows = wrapper.findAll('table tbody tr')

    expect(rows).toHaveLength(2)
    expect(rows[0]?.text()).toContain('API')
    expect(rows[0]?.text()).toContain('3')
    expect(rows[0]?.text()).toContain('60%')
    expect(rows[1]?.text()).toContain('Web')
    expect(rows[1]?.text()).toContain('2')
    expect(wrapper.findComponent({ name: 'Bar' }).exists()).toBe(false)
  })

  it('shows one cell per group for the heatmap type, with its count as text', () => {
    const wrapper = chart({ type: 'heatmap', palette: 'sequential' })
    const cells = wrapper.findAll('[role="group"] button')

    expect(cells).toHaveLength(2)
    expect(cells[0]?.text()).toContain('API')
    expect(cells[0]?.text()).toContain('3')
    expect(cells[1]?.text()).toContain('Web')
    expect(cells[1]?.text()).toContain('2')
    expect(wrapper.findComponent({ name: 'Bar' }).exists()).toBe(false)
  })

  it('draws the column with the bar of Chart.js', () => {
    const wrapper = chart({ type: 'bar' })
    const bar = wrapper.findComponent({ name: 'Bar' })

    expect(bar.exists()).toBe(true)
    expect(bar.props('options').indexAxis).toBe('x')
    expect(bar.props('data').datasets[0].data).toEqual([3, 2])
    expect(bar.props('data').labels).toEqual(['API', 'Web'])
  })

  it('draws the horizontal bar with the index axis turned', () => {
    const wrapper = chart({ type: 'bar_horizontal' })
    const bar = wrapper.findComponent({ name: 'Bar' })

    expect(bar.exists()).toBe(true)
    expect(bar.props('options').indexAxis).toBe('y')
  })

  it('stacks the segments of the stacked column', () => {
    const wrapper = chart({ type: 'bar_stacked' })
    const bar = wrapper.findComponent({ name: 'Bar' })

    expect(bar.props('options').scales.x.stacked).toBe(true)
    expect(bar.props('options').scales.y.stacked).toBe(true)
    expect(bar.props('data').datasets).toHaveLength(2)
    expect(bar.props('data').datasets[0].data).toEqual([3])
    expect(bar.props('data').datasets[1].data).toEqual([2])
  })

  it('draws the donut and the line with their own component', () => {
    const donut = chart({ type: 'donut' })
    const line = chart({ type: 'line' })

    expect(donut.findComponent({ name: 'Doughnut' }).exists()).toBe(true)
    expect(donut.findComponent({ name: 'Bar' }).exists()).toBe(false)
    expect(line.findComponent({ name: 'Line' }).exists()).toBe(true)
    expect(line.findComponent({ name: 'Bar' }).exists()).toBe(false)
  })

  it('fills the surface under the line for the area type', () => {
    const line = chart({ type: 'line' }).findComponent({ name: 'Line' })
    const area = chart({ type: 'area' }).findComponent({ name: 'Line' })

    expect(line.props('data').datasets[0].fill).toBe(false)
    expect(area.props('data').datasets[0].fill).toBe(true)
    // The surface is a solid token of the ramp of the mode, never a translucent color.
    expect(area.props('data').datasets[0].backgroundColor).toBe('#16294a')
  })

  it('draws without animation and with a thin grid', () => {
    const bar = chart({ type: 'bar' }).findComponent({ name: 'Bar' })

    expect(bar.props('options').animation).toBe(false)
    expect(bar.props('options').scales.x.grid.color).toBe('#26364f')
  })

  it('publishes every value as text next to the canvas', () => {
    const wrapper = chart({ type: 'bar' })
    const rows = wrapper.findAll('table.sr-only tbody tr')

    expect(rows).toHaveLength(2)
    expect(rows[0]?.text()).toContain('API')
    expect(rows[0]?.text()).toContain('3')
    expect(rows[1]?.text()).toContain('Web')
    expect(rows[1]?.text()).toContain('2')
  })

  it('emits the drill of the group whose mark was clicked', async () => {
    const wrapper = chart({ type: 'bar' })
    const options = wrapper.findComponent({ name: 'Bar' }).props('options')

    options.onClick({}, [{ datasetIndex: 0, index: 1 }])

    expect(wrapper.emitted('drill')).toEqual([['Web']])
  })

  it('emits the drill of the segment of a stacked column', async () => {
    const wrapper = chart({ type: 'bar_stacked' })
    const options = wrapper.findComponent({ name: 'Bar' }).props('options')

    options.onClick({}, [{ datasetIndex: 1, index: 0 }])

    expect(wrapper.emitted('drill')).toEqual([['Web']])
  })

  it('emits no drill when the click misses every mark', () => {
    const wrapper = chart({ type: 'bar' })
    const options = wrapper.findComponent({ name: 'Bar' }).props('options')

    options.onClick({}, [])

    expect(wrapper.emitted('drill')).toBeUndefined()
  })

  it('emits the drill from the keyboard, through the button of the published table', async () => {
    const wrapper = chart({ type: 'bar' })

    await wrapper.findAll('table.sr-only tbody button')[1]?.trigger('click')

    expect(wrapper.emitted('drill')).toEqual([['Web']])
  })

  it('emits the drill from a cell of the heatmap', async () => {
    const wrapper = chart({ type: 'heatmap' })

    await wrapper.findAll('[role="group"] button')[0]?.trigger('click')

    expect(wrapper.emitted('drill')).toEqual([['API']])
  })

  it('emits the drill from a row of the summary table', async () => {
    const wrapper = chart({ type: 'table' })

    await wrapper.findAll('table tbody tr')[1]?.trigger('click')

    expect(wrapper.emitted('drill')).toEqual([['Web']])
  })

  it('applies the palette of the visual to the marks', () => {
    const single = chart({ type: 'bar', palette: 'single' }).findComponent({ name: 'Bar' })
    const category = chart({ type: 'bar', palette: 'category' }).findComponent({ name: 'Bar' })

    expect(single.props('data').datasets[0].backgroundColor).toEqual(['#2a6fd4', '#2a6fd4'])
    expect(category.props('data').datasets[0].backgroundColor).toEqual(['#2a6fd4', '#e3bc63'])
  })

  it('applies the palette of the light mode when the mode changes', () => {
    theme.isDark = false
    try {
      const bar = chart({ type: 'bar', palette: 'single' }).findComponent({ name: 'Bar' })

      expect(bar.props('data').datasets[0].backgroundColor).toEqual(['#1d5fbf', '#1d5fbf'])
    } finally {
      theme.isDark = true
    }
  })

  it('draws the data labels only when the visual asks for them', () => {
    const without = chart({ type: 'bar', show_labels: false }).findComponent({ name: 'Bar' })
    const withLabels = chart({ type: 'bar', show_labels: true }).findComponent({ name: 'Bar' })

    expect(without.props('plugins')).toEqual([])
    expect(withLabels.props('plugins')).toHaveLength(1)
    expect(withLabels.props('plugins')[0].id).toBe('value-labels')
  })

  it('keeps the marks square unless the visual asks for a radius', () => {
    const square = chart({ type: 'bar' }).findComponent({ name: 'Bar' })
    const rounded = chart({ type: 'bar', border_radius: 2 }).findComponent({ name: 'Bar' })

    expect(square.props('data').datasets[0].borderRadius).toBe(0)
    expect(rounded.props('data').datasets[0].borderRadius).toBe(2)
  })

  it('adds the counts of the groups when no total is given', () => {
    const wrapper = mount(MetricChart, {
      props: { buckets: BUCKETS, visual: visual({ type: 'kpi' }) },
    })

    expect(wrapper.text()).toContain('5')
  })
})
