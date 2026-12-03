import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const sessionMock = vi.hoisted(() => ({loading: false,
  changePassword: vi.fn(),
}))

vi.mock('@/stores/session', () => ({
  useSessionStore: () => sessionMock,
}))

import ChangePasswordView from '@/views/ChangePasswordView.vue'

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: { template: '<p>Home</p>' } },
      {
        path: '/change-password',
        name: 'change-password',
        component: ChangePasswordView,
      },
    ],
  })
  await router.push('/change-password')
  await router.isReady()
  const wrapper = mount(ChangePasswordView, { global: { plugins: [router] } })
  return { wrapper, router }
}

describe('ChangePasswordView', () => {
  beforeEach(() => {
    sessionMock.loading = false
    sessionMock.changePassword.mockReset()
  })

  it('does not change the password when confirmation does not match', async () => {
    sessionMock.changePassword.mockResolvedValue({ ok: true, notice: null })
    const { wrapper } = await mountView()

    await wrapper.find('#new-password').setValue('new-password')
    await wrapper.find('#confirm-password').setValue('different-password')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(sessionMock.changePassword).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('do not match')
  })

  it('changes the password and navigates to home', async () => {
    sessionMock.changePassword.mockResolvedValue({ ok: true, notice: null })
    const { wrapper, router } = await mountView()

    await wrapper.find('#new-password').setValue('new-password')
    await wrapper.find('#confirm-password').setValue('new-password')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(sessionMock.changePassword).toHaveBeenCalledWith('new-password')
    expect(router.currentRoute.value.name).toBe('home')
  })

  it('shows the error when the server rejects the change', async () => {
    sessionMock.changePassword.mockResolvedValue({
      ok: false,
      message: 'The password does not meet the project policy',
    })
    const { wrapper } = await mountView()

    await wrapper.find('#new-password').setValue('new-password')
    await wrapper.find('#confirm-password').setValue('new-password')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('The password does not meet the project policy')
  })
})
