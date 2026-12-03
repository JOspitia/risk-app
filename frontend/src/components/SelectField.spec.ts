import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import SelectField from '@/components/SelectField.vue'

const OPTIONS = [
  { value: 'admin', text: 'Admin' },
  { value: 'analyst', text: 'Analyst' },
]

describe('SelectField', () => {
  it('associates the label with the field and emits the selected value', async () => {
    const wrapper = mount(SelectField, {
      props: {
        label: 'Rol',
        options: OPTIONS,
        placeholder: 'Choose the role',
      },
    })

    const label = wrapper.find('label')
    const field = wrapper.find('select')
    expect(field.attributes('id')).toBe(label.attributes('for'))
    expect(wrapper.findAll('option')).toHaveLength(3)

    await field.setValue('admin')

    expect(wrapper.emitted('update:modelValue')).toEqual([['admin']])
  })

  it('marks the field as invalid and displays the error below it', () => {
    const wrapper = mount(SelectField, {
      props: {
        label: 'Rol',
        options: OPTIONS,
        error: 'Choose the role',
      },
    })

    const field = wrapper.find('select')
    expect(field.attributes('aria-invalid')).toBe('true')
    expect(field.classes()).toContain('border-error')
    expect(wrapper.text()).toContain('Choose the role')
  })
})
