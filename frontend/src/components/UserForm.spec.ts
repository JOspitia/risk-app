import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import UserForm from '@/components/UserForm.vue'

const ROLES = [
  { value: 'admin', label: 'Administrator' },
  { value: 'analyst', label: 'Analyst' },
]

const ORGANIZATION = 'c41a0000-0000-0000-0000-000000000000'

function mountForm(apiError: { code: string; message: string } | null = null) {
  return mount(UserForm, {
    props: {
      organizationId: ORGANIZATION,
      roles: ROLES,
      submitting: false,
      apiError,
    },
  })
}

describe('UserForm', () => {
  it('does not ask for a password: the system generates and emails it', () => {
    const wrapper = mountForm()

    expect(wrapper.find('input[type="password"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('The system generates the password')
  })

  it('marks empty required fields and does not submit the form', async () => {
    const wrapper = mountForm()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('#first-name-error').text()).toContain('Enter the names')
    expect(wrapper.find('#last-name-error').text()).toContain(
      'Enter the first surname',
    )
    expect(wrapper.find('#email-error').text()).toContain('Enter the email')
    expect(wrapper.find('#role-error').text()).toContain('Choose the role')
    expect(wrapper.emitted('create')).toBeUndefined()
  })

  it('marks an invalid email address on the email field', async () => {
    const wrapper = mountForm()

    await wrapper.find('#first-name').setValue('Luis')
    await wrapper.find('#last-name').setValue('Ramirez')
    await wrapper.find('#email').setValue('luis@@ejemplo')
    await wrapper.find('#role').setValue('analyst')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('#email-error').text()).toContain(
      'The email is not valid',
    )
    expect(wrapper.emitted('create')).toBeUndefined()
  })

  it('shows a duplicate-email API error on the email field', () => {
    const wrapper = mountForm({ code: 'duplicate_email', message: 'A user with that email already exists' })

    expect(wrapper.find('#email-error').text()).toContain('A user with that email already exists')
  })

  it('shows an unknown-role API error on the role field', () => {
    const wrapper = mountForm({ code: 'unknown_role', message: 'The role does not exist in the catalog' })

    expect(wrapper.find('#role-error').text()).toContain('The role does not exist in the catalog')
  })

  it('emits the creation event with the administrator organization when all fields are valid', async () => {
    const wrapper = mountForm()

    await wrapper.find('#first-name').setValue('Luis')
    await wrapper.find('#last-name').setValue('Ramirez')
    await wrapper.find('#second-last-name').setValue('Osorio')
    await wrapper.find('#email').setValue('luis@example.test')
    await wrapper.find('#role').setValue('analyst')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.emitted('create')).toEqual([
      [
        {
          first_name: 'Luis',
          last_name: 'Ramirez',
          second_last_name: 'Osorio',
          email: 'luis@example.test',
          role: 'analyst',
          organization_id: ORGANIZATION,
        },
      ],
    ])
  })
})
