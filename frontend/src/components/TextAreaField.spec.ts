import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import TextAreaField from '@/components/TextAreaField.vue'

/**
 * The multiline field (HU-11).
 *
 * Verify the structure required by section 10.1 of
 * `docs/FRONTEND-ARCHITECTURE.md`: the label is associated with the field,
 * help text appears below it, errors are always visible, and
 * `aria-describedby` references both messages.
 */
describe('TextAreaField', () => {
  it('associates the label with the field through for and id', () => {
    const wrapper = mount(TextAreaField, {
      props: { label: 'Esquema' },
    })

    const etiqueta = wrapper.find('label')
    const campo = wrapper.find('textarea')

    expect(etiqueta.text()).toBe('Esquema')
    expect(campo.attributes('id')).toBeTruthy()
    expect(campo.attributes('id')).toBe(etiqueta.attributes('for'))
  })

  it('uses the provided id for the field', () => {
    const wrapper = mount(TextAreaField, {
      props: { id: 'esquema', label: 'Esquema' },
    })

    expect(wrapper.find('textarea').attributes('id')).toBe('esquema')
    expect(wrapper.find('label').attributes('for')).toBe('esquema')
  })

  it('displays help text below the field', () => {
    const wrapper = mount(TextAreaField, {
      props: { id: 'schema', label: 'Schema', help: 'JSON Schema for the model' },
    })

    const html = wrapper.html()
    expect(html.indexOf('<textarea')).toBeLessThan(html.indexOf('JSON Schema for the model'))
    expect(wrapper.find('#schema-help').exists()).toBe(true)
  })

  it('displays the error below the field with role alert', () => {
    const wrapper = mount(TextAreaField, {
      props: { label: 'Schema', error: 'The schema is not valid JSON' },
    })

    const error = wrapper.find('[role="alert"]')
    expect(error.exists()).toBe(true)
    expect(error.text()).toBe('The schema is not valid JSON')

    const html = wrapper.html()
    expect(html.indexOf('<textarea')).toBeLessThan(html.indexOf('The schema is not valid JSON'))
  })

  it('references help text and the error through aria-describedby', () => {
    const wrapper = mount(TextAreaField, {
      props: {
        id: 'schema',
        label: 'Schema',
        help: 'JSON Schema for the model',
        error: 'The schema is not valid JSON',
      },
    })

    expect(wrapper.find('textarea').attributes('aria-describedby')).toBe(
      'schema-help schema-error',
    )
  })

  it('marks the field as invalid when an error is present', () => {
    const conError = mount(TextAreaField, {
      props: { id: 'schema', label: 'Schema', error: 'The schema is not valid JSON' },
    })
    expect(conError.find('textarea').attributes('aria-invalid')).toBe('true')
    expect(conError.find('textarea').classes()).toContain('border-error')

    const sinError = mount(TextAreaField, {
      props: { id: 'esquema', label: 'Esquema' },
    })
    expect(sinError.find('textarea').attributes('aria-invalid')).toBeUndefined()
    expect(sinError.find('textarea').classes()).toContain('border-control-border')
  })

  it('updates the model when the user types', async () => {
    const wrapper = mount(TextAreaField, {
      props: { label: 'Esquema' },
    })

    await wrapper.find('textarea').setValue('{"type":"object"}')

    expect(wrapper.emitted('update:modelValue')).toEqual([['{"type":"object"}']])
  })

  it('uses multiple visible lines and cannot be resized', () => {
    const wrapper = mount(TextAreaField, {
      props: { label: 'Esquema' },
    })

    const campo = wrapper.find('textarea')
    // Multiple lines: height is a component parameter.
    expect(Number(campo.attributes('rows'))).toBeGreaterThan(1)
    // The layout remains intact: the field does not stretch to full width.
    expect(campo.classes()).toContain('resize-none')
  })
})
