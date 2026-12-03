import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const sessionMock = vi.hoisted(() => ({loading: false,
  signIn: vi.fn(),
}))

vi.mock('@/stores/session', () => ({
  useSessionStore: () => sessionMock,
  INVALID_CREDENTIALS_MESSAGE: 'Wrong email or password',
}))

import LoginView from '@/views/LoginView.vue'
import SignInPanel from '@/components/SignInPanel.vue'

async function mountLoginView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: { template: '<p>Home</p>' } },
      { path: '/login', name: 'login', component: LoginView },
    ],
  })
  await router.push('/login')
  await router.isReady()
  // The view uses the theme store, so this test needs Pinia as the app does.
  const pinia = createPinia()
  setActivePinia(pinia)
  const wrapper = mount(LoginView, { global: { plugins: [router, pinia] } })
  return { wrapper, router }
}

describe('LoginView', () => {
  beforeEach(() => {
    sessionMock.loading = false
    sessionMock.signIn.mockReset()
  })

  it('requires an email and password', async () => {
    const { wrapper } = await mountLoginView()

    expect(wrapper.find('#email').exists()).toBe(true)
    expect(wrapper.find('#password').exists()).toBe(true)
    expect(wrapper.find('input[type="password"]').exists()).toBe(true)
  })

  it('shows the exact message for invalid credentials', async () => {
    sessionMock.signIn.mockResolvedValue({
      ok: false,
      message: 'Wrong email or password',
    })
    const { wrapper } = await mountLoginView()

    await wrapper.find('#email').setValue('ana@ejemplo.com')
    await wrapper.find('#password').setValue('mala')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Wrong email or password')
  })

  it('shows the same message for an unknown email', async () => {
    sessionMock.signIn.mockResolvedValue({
      ok: false,
      message: 'Wrong email or password',
    })
    const { wrapper } = await mountLoginView()

    await wrapper.find('#email').setValue('nadie@ejemplo.com')
    await wrapper.find('#password').setValue('mala')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Wrong email or password')
  })

  it('navigates to home after successful sign-in', async () => {
    sessionMock.signIn.mockResolvedValue({ ok: true })
    const { wrapper, router } = await mountLoginView()

    await wrapper.find('#email').setValue('ana@example.com')
    await wrapper.find('#password').setValue('test-password')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(sessionMock.signIn).toHaveBeenCalledWith('ana@example.com', 'test-password')
    expect(router.currentRoute.value.name).toBe('home')
  })

  it('shows the information panel with analysis properties', async () => {
    const { wrapper } = await mountLoginView()

    const panel = wrapper.findComponent(SignInPanel)
    expect(panel.exists()).toBe(true)
    expect(wrapper.text()).toContain('Analysis runs on your device')
  })

  it('hides the information panel on narrow screens', async () => {
    const { wrapper } = await mountLoginView()

    // The panel uses a `hidden lg:flex` container because narrow screens
    // cannot accommodate both columns.
    const container = wrapper.findComponent(SignInPanel).element.parentElement
    expect(container?.className).toContain('hidden')
    expect(container?.className).toContain('lg:flex')
  })

  it('shows the privacy notice below the form', async () => {
    const { wrapper } = await mountLoginView()

    expect(wrapper.text()).toContain('Analysis runs on your device.')
    expect(wrapper.text()).toContain('never sent to third-party APIs')
  })
})
