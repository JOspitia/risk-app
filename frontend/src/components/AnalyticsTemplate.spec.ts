import { mount } from '@vue/test-utils'
import { defineComponent, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import AnalyticsTemplate from '@/components/AnalyticsTemplate.vue'
import type { WidgetResult, WidgetRow } from '@/services/metrics'
import { defaultVisual, emptyWidget, widgetKey, type ReportWidget } from '@/shared/metrics'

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

const ReportDataTableStub = defineComponent({
  name: 'ReportDataTable',
  props: {
    rows: { type: Array, required: true },
    loading: { type: Boolean, required: true },
    truncated: { type: Boolean, required: true },
    title: { type: String, required: true },
  },
  template: '<div data-testid="report-data-table">{{ title }}</div>',
})

function widget(overrides: Partial<ReportWidget> = {}): ReportWidget {
  return {
    ...emptyWidget(),
    ...overrides,
    visual: {
      ...defaultVisual(),
      ...overrides.visual,
    },
  }
}

function result(value: ReportWidget, total = 1): WidgetResult {
  return {
    widget: value,
    total,
    truncated: false,
    buckets: [{ bucket: 'API', count: total }],
  }
}

function mountTemplate(options: {
  widgets?: ReportWidget[]
  results?: WidgetResult[]
  selectedKey?: string | null
  editable?: boolean
  drilledKey?: string | null
  drilledBucket?: string | null
  rows?: WidgetRow[]
  rowsLoading?: boolean
  rowsTruncated?: boolean
} = {}) {
  const widgets = options.widgets ?? [widget()]
  return mount(AnalyticsTemplate, {
    attachTo: document.body,
    props: {
      widgets,
      results: options.results ?? widgets.map((value) => result(value)),
      selectedKey: options.selectedKey ?? null,
      editable: options.editable ?? true,
      drilledKey: options.drilledKey ?? null,
      drilledBucket: options.drilledBucket ?? null,
      rows: options.rows ?? [],
      rowsLoading: options.rowsLoading ?? false,
      rowsTruncated: options.rowsTruncated ?? false,
    },
    global: {
      stubs: {
        MetricChart: MetricChartStub,
        ReportDataTable: ReportDataTableStub,
      },
    },
  })
}

function cell(wrapper: ReturnType<typeof mountTemplate>, index: number) {
  return wrapper.get(`[data-widget-index="${index}"]`)
}

function card(wrapper: ReturnType<typeof mountTemplate>, index: number) {
  return cell(wrapper, index).get('[data-widget-card]')
}

async function openMenu(wrapper: ReturnType<typeof mountTemplate>, index: number) {
  await cell(wrapper, index).get('[data-widget-menu-trigger]').trigger('click')
  return cell(wrapper, index).findAll('[role="menuitem"]')
}

afterEach(() => {
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})

/** A viewport of the given width, answering the breakpoints of the canvas. */
function stubViewport(width: number): void {
  vi.stubGlobal('matchMedia', (query: string) => {
    const found = /max-width:\s*(\d+)px/.exec(query)
    const maxWidth = found === null ? Number.POSITIVE_INFINITY : Number(found[1])
    return {
      media: query,
      matches: width <= maxWidth,
      addEventListener: () => {},
      removeEventListener: () => {},
    }
  })
}

describe('AnalyticsTemplate', () => {
  it('renders every widget in a four-column grid with its configured size', () => {
    const widgets = [
      widget({ metric: 'open', width: 2, height: 2 }),
      widget({ metric: 'overdue', width: 1, height: 3 }),
    ]
    const wrapper = mountTemplate({ widgets })

    const canvas = wrapper.get('[aria-label="Report canvas"]')
    expect(canvas.attributes('role')).toBe('region')
    expect(canvas.attributes('style')).toContain('grid-template-columns: repeat(4, minmax(0px, 1fr))')
    expect(cell(wrapper, 0).attributes('data-grid-width')).toBe('2')
    expect(cell(wrapper, 0).attributes('data-grid-height')).toBe('2')
    expect(cell(wrapper, 0).attributes('data-grid-column')).toBe('0')
    expect(cell(wrapper, 0).attributes('data-grid-row')).toBe('0')
    // Vue writes the two longhands as `grid-area: row / column / rows / columns`.
    expect(cell(wrapper, 0).attributes('style')).toContain('grid-area: 1 / 1 / span 2 / span 2')
    expect(cell(wrapper, 1).attributes('data-grid-width')).toBe('1')
    expect(cell(wrapper, 1).attributes('data-grid-height')).toBe('3')
    expect(cell(wrapper, 1).attributes('style')).toContain('grid-area: 1 / 3 / span 3 / span 1')
  })

  it('places the guide of the studio inside the canvas, so it never covers the block below', () => {
    const wrapper = mountTemplate({ widgets: [widget({ metric: 'open', width: 2, height: 2 })] })

    const canvas = wrapper.get('[aria-label="Report canvas"]')
    const guide = wrapper.get('[data-studio-grid]')
    // The guide is a child of the grid itself, not a layer over it: it cannot
    // be taller than the canvas, and it can never reach the section below.
    expect(canvas.element.contains(guide.element)).toBe(true)
    expect(guide.classes()).toContain('contents')

    // Two rows of four columns hold eight cells; the widget covers four of
    // them, so four stay empty for the studio guide.
    expect(guide.findAll('div')).toHaveLength(4)
  })

  it('offers one column on a phone and never lets a widget overflow it', async () => {
    stubViewport(390)
    const widgets = [
      widget({ metric: 'open', width: 2, height: 2 }),
      widget({ metric: 'overdue', width: 4, height: 1 }),
    ]
    const wrapper = mountTemplate({ widgets })
    await nextTick()

    const canvas = wrapper.get('[aria-label="Report canvas"]')
    expect(canvas.attributes('style')).toContain('grid-template-columns: repeat(1, minmax(0px, 1fr))')
    expect(cell(wrapper, 0).attributes('data-grid-width')).toBe('1')
    expect(cell(wrapper, 1).attributes('data-grid-width')).toBe('1')
    // The first widget takes two rows, so the second one starts below it.
    expect(cell(wrapper, 1).attributes('data-grid-row')).toBe('2')
  })

  it('offers two columns on a tablet', async () => {
    stubViewport(1024)
    const wrapper = mountTemplate({ widgets: [widget({ metric: 'open', width: 4, height: 1 })] })
    await nextTick()

    const canvas = wrapper.get('[aria-label="Report canvas"]')
    expect(canvas.attributes('style')).toContain('grid-template-columns: repeat(2, minmax(0px, 1fr))')
    expect(cell(wrapper, 0).attributes('data-grid-width')).toBe('2')
  })

  it('shows the studio grid and marks the selected widget', async () => {
    const first = widget({ metric: 'open' })
    const second = widget({ metric: 'overdue' })
    const wrapper = mountTemplate({ widgets: [first, second], selectedKey: widgetKey(first) })

    expect(wrapper.find('[data-studio-grid]').exists()).toBe(true)
    expect(card(wrapper, 0).classes()).toContain('outline-primary-border')
    expect(card(wrapper, 1).classes()).not.toContain('outline-primary-border')

    await card(wrapper, 1).trigger('click')
    expect(wrapper.emitted('select')).toEqual([[widgetKey(second)]])
  })

  it('announces the selected widget', async () => {
    const first = widget({ metric: 'open' })
    const wrapper = mountTemplate({ widgets: [first] })

    await wrapper.setProps({ selectedKey: widgetKey(first) })

    const status = wrapper.get('[role="status"]')
    expect(status.text()).toBe('Widget 1 selected.')
  })

  it('renders the view mode without the grid, selection, or menu', () => {
    const wrapper = mountTemplate({ editable: false, selectedKey: 'open|none' })

    expect(wrapper.find('[data-studio-grid]').exists()).toBe(false)
    expect(wrapper.find('[data-widget-menu-trigger]').exists()).toBe(false)
    expect(card(wrapper, 0).attributes('tabindex')).toBeUndefined()
    expect(card(wrapper, 0).classes()).not.toContain('outline-primary-border')
  })

  it('duplicates a widget after the original', async () => {
    const first = widget({ metric: 'open' })
    const second = widget({ metric: 'overdue' })
    const wrapper = mountTemplate({ widgets: [first, second] })

    const actions = await openMenu(wrapper, 0)
    await actions[2]?.trigger('click')

    const updates = wrapper.emitted('update:widgets')
    expect(updates).toHaveLength(1)
    expect(updates?.[0]?.[0]).toEqual([first, first, second])
  })

  it('deletes a widget', async () => {
    const first = widget({ metric: 'open' })
    const second = widget({ metric: 'overdue' })
    const wrapper = mountTemplate({ widgets: [first, second] })

    const actions = await openMenu(wrapper, 1)
    await actions[3]?.trigger('click')

    expect(wrapper.emitted('update:widgets')?.[0]?.[0]).toEqual([first])
  })

  it('moves a widget with the keyboard actions of the corner menu', async () => {
    const first = widget({ metric: 'open' })
    const second = widget({ metric: 'overdue' })
    const third = widget({ metric: 'closed' })
    const wrapper = mountTemplate({ widgets: [first, second, third] })

    let actions = await openMenu(wrapper, 1)
    await actions[0]?.trigger('click')
    const movedUp = wrapper.emitted('update:widgets')?.[0]?.[0] as ReportWidget[]
    expect(movedUp).toEqual([second, first, third])

    await wrapper.setProps({ widgets: movedUp })
    actions = await openMenu(wrapper, 0)
    await actions[1]?.trigger('click')

    expect(wrapper.emitted('update:widgets')?.[1]?.[0]).toEqual([first, second, third])
  })

  it('reorders the widgets when one is dragged onto another', async () => {
    const first = widget({ metric: 'open' })
    const second = widget({ metric: 'overdue' })
    const third = widget({ metric: 'closed' })
    const wrapper = mountTemplate({ widgets: [first, second, third] })

    expect(cell(wrapper, 0).attributes('draggable')).toBe('true')
    await cell(wrapper, 0).trigger('dragstart')
    await cell(wrapper, 2).trigger('dragover')
    await cell(wrapper, 2).trigger('drop')
    await cell(wrapper, 0).trigger('dragend')

    expect(wrapper.emitted('update:widgets')?.[0]?.[0]).toEqual([second, third, first])
  })

  it('changes the size of a widget with the size controls', async () => {
    const first = widget({ metric: 'open', width: 2, height: 2 })
    const wrapper = mountTemplate({
      widgets: [first],
      selectedKey: widgetKey(first),
    })

    await cell(wrapper, 0).get('[aria-label="Make widget wider"]').trigger('click')
    const wider = wrapper.emitted('update:widgets')?.[0]?.[0] as ReportWidget[]
    expect(wider[0]).toMatchObject({ width: 3, height: 2 })

    await wrapper.setProps({ widgets: wider })
    await cell(wrapper, 0).get('[aria-label="Make widget shorter"]').trigger('click')
    const shorter = wrapper.emitted('update:widgets')?.[1]?.[0] as ReportWidget[]
    expect(shorter[0]).toMatchObject({ width: 3, height: 1 })
  })

  it('drills into the widget and the group whose mark was clicked', async () => {
    const first = widget({ metric: 'open' })
    const second = widget({ metric: 'overdue' })
    const wrapper = mountTemplate({ widgets: [first, second], editable: false })

    await cell(wrapper, 1).get('[data-testid="chart-drill"]').trigger('click')

    expect(wrapper.emitted('drill')).toEqual([[second, 'API']])
  })

  it('marks the drilled widget and shows its rows below the canvas', () => {
    const first = widget({ metric: 'open' })
    const second = widget({ metric: 'overdue' })
    const wrapper = mountTemplate({
      widgets: [first, second],
      editable: false,
      drilledKey: widgetKey(second),
      rows: [
        {
          id: '00000000-0000-0000-0000-000000000001',
          key: 'RISK-1',
          title: 'A finding',
          status: 'open',
          assignee: null,
          target_date: null,
          service: 'API',
          service_version: null,
          severity: null,
          score: null,
        },
      ],
      rowsLoading: true,
      rowsTruncated: true,
    })

    expect(cell(wrapper, 0).attributes('data-drilled')).toBe('false')
    expect(cell(wrapper, 1).attributes('data-drilled')).toBe('true')
    expect(cell(wrapper, 1).text()).toContain('Underlying data open')
    expect(wrapper.get('[data-testid="report-data-table"]').text()).toBe('Widget 2')
  })

  it('names the group whose rows are open', () => {
    const first = widget({ metric: 'open', dimension: 'service' })
    const wrapper = mountTemplate({
      widgets: [first],
      editable: false,
      drilledKey: widgetKey(first),
      drilledBucket: 'Web',
    })

    expect(cell(wrapper, 0).text().replace(/\s+/g, ' ')).toContain('Underlying data open · Web')
    expect(wrapper.get('[data-testid="report-data-table"]').text()).toBe('Widget 1 · Web')
  })

  it('keeps the underlying rows closed when no widget is drilled into', () => {
    const wrapper = mountTemplate({ editable: false })

    expect(wrapper.find('[data-testid="report-data-table"]').exists()).toBe(false)
  })
})
