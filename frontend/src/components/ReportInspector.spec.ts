import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ReportInspector from '@/components/ReportInspector.vue'
import SelectField from '@/components/SelectField.vue'
import TextField from '@/components/TextField.vue'
import type { WidgetResult } from '@/services/metrics'
import { emptyWidget, type ReportWidget } from '@/shared/metrics'

function widget(overrides: Partial<ReportWidget> = {}): ReportWidget {
  return { ...emptyWidget(), ...overrides }
}

function result(buckets: string[] = []): WidgetResult {
  return {
    widget: widget(),
    total: buckets.length,
    truncated: false,
    buckets: buckets.map((bucket) => ({ bucket, count: 1 })),
  }
}

function mountInspector(
  selected: ReportWidget | null = widget(),
  answered: WidgetResult | null = result(),
) {
  return mount(ReportInspector, { props: { widget: selected, result: answered } })
}

function selectByLabel(wrapper: ReturnType<typeof mountInspector>, label: string) {
  const field = wrapper
    .findAllComponents(SelectField)
    .find((candidate) => candidate.props('label') === label)
  if (field === undefined) throw new Error(`There is no selector labeled "${label}"`)
  return field
}

function textByLabel(wrapper: ReturnType<typeof mountInspector>, label: string) {
  const field = wrapper
    .findAllComponents(TextField)
    .find((candidate) => candidate.props('label') === label)
  if (field === undefined) throw new Error(`There is no field labeled "${label}"`)
  return field
}

function lastUpdate(wrapper: ReturnType<typeof mountInspector>): ReportWidget {
  const emitted = wrapper.emitted('update')
  if (emitted === undefined) throw new Error('The panel emitted no update')
  const last = emitted[emitted.length - 1]
  const value = last?.[0]
  if (value === undefined) throw new Error('The panel emitted an empty update')
  return value as ReportWidget
}

describe('ReportInspector', () => {
  it('shows the three tabs as a tablist and keeps the open tab', async () => {
    const wrapper = mountInspector()

    const tabs = wrapper.findAll('[role="tab"]')
    expect(tabs.map((tab) => tab.text().trim())).toEqual(['Visualizations', 'Data', 'Format'])
    expect(tabs[0]?.attributes('aria-selected')).toBe('true')

    await tabs[1]?.trigger('click')
    expect(wrapper.find('[role="tabpanel"]').attributes('aria-labelledby')).toBe(
      tabs[1]?.attributes('id'),
    )

    // The tab stays open when the selection changes.
    await wrapper.setProps({ widget: widget({ metric: 'overdue' }) })
    expect(wrapper.findAll('[role="tab"]')[1]?.attributes('aria-selected')).toBe('true')
  })

  it('moves between the tabs with the keyboard', async () => {
    const wrapper = mountInspector()
    const tabs = wrapper.findAll('[role="tab"]')

    await tabs[0]?.trigger('keydown', { key: 'ArrowRight' })
    expect(wrapper.findAll('[role="tab"]')[1]?.attributes('aria-selected')).toBe('true')

    await wrapper.findAll('[role="tab"]')[1]?.trigger('keydown', { key: 'End' })
    expect(wrapper.findAll('[role="tab"]')[2]?.attributes('aria-selected')).toBe('true')

    await wrapper.findAll('[role="tab"]')[2]?.trigger('keydown', { key: 'Home' })
    expect(wrapper.findAll('[role="tab"]')[0]?.attributes('aria-selected')).toBe('true')
  })

  it('shows an empty state when no widget is selected', () => {
    const wrapper = mountInspector(null, null)

    expect(wrapper.text()).toContain('No widget selected')
    expect(wrapper.findAll('[role="tab"]')).toHaveLength(0)
  })

  it('changes the chart type with one click and marks the selected type', async () => {
    const wrapper = mountInspector()

    const buttons = wrapper.findAll('[role="group"] button')
    expect(buttons).toHaveLength(9)
    expect(buttons.map((candidate) => candidate.attributes('aria-label'))).toEqual([
      'Number',
      'Column',
      'Bar',
      'Stacked column',
      'Donut',
      'Line',
      'Area',
      'Heatmap',
      'Table',
    ])
    expect(buttons[0]?.attributes('aria-pressed')).toBe('true')

    await buttons[4]?.trigger('click')

    expect(lastUpdate(wrapper).visual.type).toBe('donut')
  })

  it('never mutates the widget it receives', async () => {
    const selected = widget()
    const wrapper = mountInspector(selected)

    await wrapper.findAll('[role="group"] button')[4]?.trigger('click')

    expect(selected.visual.type).toBe('kpi')
  })

  it('changes the metric and the grouping in the data wells', async () => {
    const wrapper = mountInspector()
    await wrapper.findAll('[role="tab"]')[1]?.trigger('click')

    await selectByLabel(wrapper, 'Metric').find('select').setValue('overdue')
    expect(lastUpdate(wrapper).metric).toBe('overdue')

    await selectByLabel(wrapper, 'Group by').find('select').setValue('service')
    expect(lastUpdate(wrapper).dimension).toBe('service')
  })

  it('adds and removes a value of a filter', async () => {
    const wrapper = mountInspector(widget(), result(['Payments API']))
    await wrapper.findAll('[role="tab"]')[1]?.trigger('click')

    // A value the backend already answered in the buckets of the widget.
    const statusKnown = wrapper
      .findAllComponents(SelectField)
      .find((candidate) => candidate.props('label') === 'Known values')
    expect(statusKnown?.props('options')).toEqual([{ value: 'Payments API', text: 'Payments API' }])
    await statusKnown?.find('select').setValue('Payments API')
    expect(lastUpdate(wrapper).filters).toEqual({ status: ['Payments API'] })

    // The studio applies the change, and the panel reads the stored widget.
    await wrapper.setProps({ widget: widget({ filters: { status: ['Payments API'] } }) })

    // A value that is not known yet is offered as free text.
    await textByLabel(wrapper, 'Other value').find('input').setValue('open')
    await wrapper
      .findAll('button')
      .find((candidate) => candidate.text() === 'Add')
      ?.trigger('click')
    expect(lastUpdate(wrapper).filters).toEqual({ status: ['Payments API', 'open'] })

    await wrapper.setProps({
      widget: widget({ filters: { status: ['Payments API', 'open'] } }),
    })
    await wrapper
      .findAll('button')
      .find((candidate) => candidate.attributes('aria-label')?.startsWith('Remove open'))
      ?.trigger('click')
    expect(lastUpdate(wrapper).filters).toEqual({ status: ['Payments API'] })

    // Removing the last value of a filter removes the filter itself.
    await wrapper.setProps({ widget: widget({ filters: { status: ['Payments API'] } }) })
    await wrapper
      .findAll('button')
      .find((candidate) => candidate.attributes('aria-label')?.startsWith('Remove Payments API'))
      ?.trigger('click')
    expect(lastUpdate(wrapper).filters).toEqual({})
  })

  it('changes the title, the background, and the border in the accordions', async () => {
    const wrapper = mountInspector()
    await wrapper.findAll('[role="tab"]')[2]?.trigger('click')

    const accordions = wrapper.findAll('[aria-expanded]')
    expect(accordions).toHaveLength(5)
    expect(accordions.map((accordion) => accordion.attributes('aria-controls'))).toHaveLength(5)
    expect(accordions[0]?.text()).toContain('Title')
    expect(accordions[1]?.text()).toContain('Background and opacity')
    expect(accordions[2]?.text()).toContain('Border and corner radius')
    expect(accordions[3]?.text()).toContain('Chart palette')
    expect(accordions[4]?.text()).toContain('Data labels')
    expect(accordions[0]?.attributes('aria-expanded')).toBe('true')
    expect(accordions[1]?.attributes('aria-expanded')).toBe('false')

    await textByLabel(wrapper, 'Title text').find('input').setValue('Findings by service')
    expect(lastUpdate(wrapper).visual.title).toBe('Findings by service')

    await accordions[1]?.trigger('click')
    expect(wrapper.findAll('[aria-expanded]')[1]?.attributes('aria-expanded')).toBe('true')
    await textByLabel(wrapper, 'Background color').find('input').setValue('#15223a')
    expect(lastUpdate(wrapper).visual.background).toBe('#15223a')

    await wrapper.findAll('[aria-expanded]')[2]?.trigger('click')
    await textByLabel(wrapper, 'Border color').find('input').setValue('#26364f')
    expect(lastUpdate(wrapper).visual.border_color).toBe('#26364f')
    await textByLabel(wrapper, 'Border width').find('input').setValue('2')
    expect(lastUpdate(wrapper).visual.border_width).toBe(2)
  })

  it('rejects a color that is not one, with a message next to the field', async () => {
    const wrapper = mountInspector()
    await wrapper.findAll('[role="tab"]')[2]?.trigger('click')

    const field = textByLabel(wrapper, 'Background color')
    await field.find('input').setValue('blue')

    expect(wrapper.emitted('update')).toBeUndefined()
    expect(textByLabel(wrapper, 'Background color').props('error')).toBe(
      'Enter a color in hexadecimal, for example #2a6fd4.',
    )
    expect(wrapper.text()).toContain('Enter a color in hexadecimal, for example #2a6fd4.')

    // A valid color is accepted and clears the message.
    await field.find('input').setValue('#2a6fd4')
    expect(lastUpdate(wrapper).visual.background).toBe('#2a6fd4')
    expect(textByLabel(wrapper, 'Background color').props('error')).toBeNull()
  })

  it('closes when the user asks for it', async () => {
    const wrapper = mountInspector()

    const close = wrapper.find('button[aria-label="Close the inspector"]')
    // The way out is a labelled button, so it is visible and not only an icon.
    expect(close.text()).toContain('Close')
    await close.trigger('click')

    expect(wrapper.emitted('close')).toHaveLength(1)
  })
})
