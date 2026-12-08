import { mount } from '@vue/test-utils'
import { defineComponent } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'

import MetricWidget from '@/components/MetricWidget.vue'
import type { WidgetResult } from '@/services/metrics'
import {
  defaultVisual,
  emptyWidget,
  type ReportWidget,
  type WidgetVisual,
} from '@/shared/metrics'

const MetricChartStub = defineComponent({
  name: 'MetricChart',
  props: {
    buckets: { type: Array, required: true },
    total: { type: Number, required: true },
    visual: { type: Object, required: true },
  },
  emits: ['drill'],
  template:
    '<button type="button" data-testid="chart-drill" @click="$emit(\'drill\', \'API\')">Open data</button>',
})

function widget(overrides: Partial<ReportWidget> = {}, visual: Partial<WidgetVisual> = {}): ReportWidget {
  return {
    ...emptyWidget(),
    ...overrides,
    visual: {
      ...defaultVisual(),
      ...visual,
    },
  }
}

function result(value: ReportWidget, overrides: Partial<WidgetResult> = {}): WidgetResult {
  return {
    widget: value,
    total: 4,
    truncated: false,
    buckets: [{ bucket: 'API', count: 4 }],
    ...overrides,
  }
}

function mountWidget(options: {
  widget?: ReportWidget
  result?: WidgetResult | null
  selected?: boolean
  editable?: boolean
} = {}) {
  const value = options.widget ?? widget()
  return mount(MetricWidget, {
    attachTo: document.body,
    props: {
      widget: value,
      result: options.result === undefined ? result(value) : options.result,
      selected: options.selected ?? false,
      editable: options.editable ?? false,
    },
    global: {
      stubs: { MetricChart: MetricChartStub },
    },
  })
}

afterEach(() => {
  document.body.innerHTML = ''
})

describe('MetricWidget', () => {
  it('applies the title, background, opacity, and border of the visual', () => {
    const value = widget(
      { width: 2, height: 2 },
      {
        title: 'Open by service',
        title_color: '#123456',
        background: '#abcdef',
        opacity: 80,
        border_color: '#654321',
        border_width: 3,
        border_sides: ['top', 'left'],
      },
    )
    const wrapper = mountWidget({ widget: value })

    const card = wrapper.get('[data-widget-card]')
    const title = wrapper.get('[data-widget-title]')
    const cardStyle = getComputedStyle(card.element)
    expect(title.text()).toBe('Open by service')
    expect(getComputedStyle(title.element).color).toBe('rgb(18, 52, 86)')
    expect(cardStyle.backgroundColor).toBe('rgb(171, 205, 239)')
    expect(cardStyle.opacity).toBe('0.8')
    expect(cardStyle.borderTopColor).toBe('rgb(101, 67, 33)')
    expect(cardStyle.borderTopWidth).toBe('3px')
    expect(cardStyle.borderLeftWidth).toBe('3px')
    expect(cardStyle.borderRightWidth).toBe('0px')
    expect(cardStyle.borderBottomWidth).toBe('0px')
  })

  it('keeps the design tokens and square corners when the visual overrides nothing', () => {
    const wrapper = mountWidget({
      widget: widget({}, { border_radius: 2 }),
    })

    const card = wrapper.get('[data-widget-card]')
    expect(card.classes()).toContain('bg-surface')
    expect(card.classes()).toContain('border-border')
    expect(card.attributes('style')).not.toContain('border-radius')
    expect(getComputedStyle(card.element).borderTopWidth).toBe('1px')
  })

  it('hides the title when the visual asks for it', () => {
    const wrapper = mountWidget({
      widget: widget({}, { title: 'Hidden title', show_title: false }),
    })

    expect(wrapper.find('[data-widget-title]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Hidden title')
  })

  it('opens the corner menu with the pointer and emits its actions', async () => {
    const wrapper = mountWidget({ editable: true })
    const trigger = wrapper.get('[data-widget-menu-trigger]')

    await trigger.trigger('click')
    expect(wrapper.get('[role="menu"]').attributes('aria-label')).toBe('Widget actions')
    expect(wrapper.emitted('menu')?.[0]).toEqual(['open'])

    await wrapper.get('[role="menuitem"]').trigger('click')
    expect(wrapper.emitted('menu')?.[1]).toEqual(['move-up'])
    expect(wrapper.find('[role="menu"]').exists()).toBe(false)

    await trigger.trigger('click')
    const actions = wrapper.findAll('[role="menuitem"]')
    await actions[1]?.trigger('click')
    await trigger.trigger('click')
    await wrapper.findAll('[role="menuitem"]')[2]?.trigger('click')
    await trigger.trigger('click')
    await wrapper.findAll('[role="menuitem"]')[3]?.trigger('click')

    expect(wrapper.emitted('menu')).toEqual([
      ['open'],
      ['move-up'],
      ['close'],
      ['open'],
      ['move-down'],
      ['close'],
      ['open'],
      ['duplicate'],
      ['close'],
      ['open'],
      ['delete'],
      ['close'],
    ])
  })

  it('reaches and operates the corner menu with the keyboard', async () => {
    const wrapper = mountWidget({ editable: true })
    const trigger = wrapper.get('[data-widget-menu-trigger]')

    const triggerElement = trigger.element as HTMLElement
    triggerElement.focus()
    await trigger.trigger('keydown', { key: 'ArrowDown' })
    const items = wrapper.findAll('[role="menuitem"]')
    expect(document.activeElement).toBe(items[0]?.element)

    await items[0]?.trigger('keydown', { key: 'ArrowDown' })
    expect(document.activeElement).toBe(items[1]?.element)

    await items[1]?.trigger('keydown', { key: 'End' })
    expect(document.activeElement).toBe(items[3]?.element)

    await items[3]?.trigger('keydown', { key: 'Home' })
    expect(document.activeElement).toBe(items[0]?.element)

    await items[0]?.trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('[role="menu"]').exists()).toBe(false)
    expect(document.activeElement).toBe(trigger.element)
    expect(wrapper.emitted('menu')?.at(-1)).toEqual(['close'])
  })

  it('changes the widget size with the keyboard controls', async () => {
    const wrapper = mountWidget({
      widget: widget({ width: 2, height: 2 }),
      editable: true,
      selected: true,
    })

    await wrapper.get('[aria-label="Make widget wider"]').trigger('click')
    await wrapper.get('[aria-label="Make widget taller"]').trigger('click')
    await wrapper.get('[aria-label="Make widget narrower"]').trigger('click')
    await wrapper.get('[aria-label="Make widget shorter"]').trigger('click')

    expect(wrapper.emitted('resize')).toEqual([
      [{ width: 3, height: 2 }],
      [{ width: 2, height: 3 }],
      [{ width: 1, height: 2 }],
      [{ width: 2, height: 1 }],
    ])
  })

  it('selects the widget with the pointer and with the keyboard only in studio mode', async () => {
    const view = mountWidget()
    await view.get('[data-widget-card]').trigger('click')
    expect(view.emitted('select')).toBeUndefined()
    view.unmount()

    const studio = mountWidget({ editable: true })
    const card = studio.get('[data-widget-card]')
    expect(card.attributes('tabindex')).toBe('0')
    await card.trigger('click')
    await card.trigger('keydown', { key: 'Enter' })
    await card.trigger('keydown', { key: ' ' })

    expect(studio.emitted('select')).toHaveLength(3)
  })

  it('emits drill with the group the chart pressed', async () => {
    const wrapper = mountWidget()

    await wrapper.get('[data-testid="chart-drill"]').trigger('click')

    expect(wrapper.emitted('drill')).toEqual([['API']])
  })

  it('does not draw a value when the result is not available', () => {
    const wrapper = mountWidget({ result: null })

    expect(wrapper.findComponent(MetricChartStub).exists()).toBe(false)
    expect(wrapper.text()).toContain('No data available.')
  })
})
