import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ReportToolbar from '@/components/ReportToolbar.vue'

function button(wrapper: ReturnType<typeof mount>, text: string) {
  const found = wrapper.findAll('button').find((candidate) => candidate.text() === text)
  if (found === undefined) throw new Error(`There is no button named "${text}"`)
  return found
}

describe('ReportToolbar', () => {
  it('emits an event for every action', async () => {
    const wrapper = mount(ReportToolbar, { props: { dirty: true, saving: false } })

    await button(wrapper, 'Add chart').trigger('click')
    await button(wrapper, 'Add KPI').trigger('click')
    await button(wrapper, 'Restore design').trigger('click')
    await button(wrapper, 'Undo').trigger('click')
    await button(wrapper, 'Done / Save view').trigger('click')

    expect(wrapper.emitted('add-chart')).toHaveLength(1)
    expect(wrapper.emitted('add-kpi')).toHaveLength(1)
    expect(wrapper.emitted('reset')).toHaveLength(1)
    expect(wrapper.emitted('undo')).toHaveLength(1)
    expect(wrapper.emitted('save')).toHaveLength(1)
  })

  it('emits the theme the user chooses', async () => {
    const wrapper = mount(ReportToolbar, { props: { dirty: false, saving: false } })

    await wrapper.find('select').setValue('category')

    expect(wrapper.emitted('theme')).toEqual([['category']])
  })

  it('disables the save action while the layout is not dirty', async () => {
    const wrapper = mount(ReportToolbar, { props: { dirty: false, saving: false } })

    const save = button(wrapper, 'Done / Save view')
    expect(save.attributes('disabled')).toBeDefined()

    await save.trigger('click')
    expect(wrapper.emitted('save')).toBeUndefined()

    await wrapper.setProps({ dirty: true })
    expect(button(wrapper, 'Done / Save view').attributes('disabled')).toBeUndefined()
  })

  it('disables the save action while the layout is being stored', () => {
    const wrapper = mount(ReportToolbar, { props: { dirty: true, saving: true } })

    expect(button(wrapper, 'Done / Save view').attributes('disabled')).toBeDefined()
  })

  it('labels the theme selector', () => {
    const wrapper = mount(ReportToolbar, { props: { dirty: false, saving: false } })

    const label = wrapper.find('label')
    expect(label.text()).toBe('Report theme')
    expect(wrapper.find('select').attributes('id')).toBe(label.attributes('for'))
  })

  it('opens and closes the inspector, and says which of the two it does', async () => {
    const wrapper = mount(ReportToolbar, { props: { dirty: false, saving: false } })

    const open = button(wrapper, 'Show inspector')
    expect(open.attributes('aria-pressed')).toBe('false')
    await open.trigger('click')
    expect(wrapper.emitted('toggle-inspector')).toHaveLength(1)

    await wrapper.setProps({ inspectorOpen: true })
    const close = button(wrapper, 'Hide inspector')
    expect(close.attributes('aria-pressed')).toBe('true')
    await close.trigger('click')
    expect(wrapper.emitted('toggle-inspector')).toHaveLength(2)
  })
})
