import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

/**
 * The explicit WebGPU notice (Gate 7 of `CHECKLIST.md`).
 *
 * The detection result decides: the notice appears when the device has no
 * WebGPU, and it stays away while the detection is still running or when the
 * device is compatible.
 */
const store = vi.hoisted(() => ({
  hasChecked: true,
  compatible: false,
  reason: null as string | null,
  detect: vi.fn(async () => {}),
}))

vi.mock('@/stores/capabilities', () => ({
  useCapabilitiesStore: () => store,
}))

vi.mock('vue-router', () => ({
  useRoute: () => ({ name: 'home', meta: {} }),
}))

vi.mock('@/stores/session', () => ({
  useSessionStore: () => ({ authenticated: true, session: { user: { id: 'user-test' } } }),
}))

vi.mock('@/components/AppShell.vue', () => ({
  default: { template: '<div><slot /></div>' },
}))

import App from '@/App.vue'
import WebGpuNotice from '@/components/WebGpuNotice.vue'

describe('WebGpuNotice', () => {
  it('states the WebGPU requirement when the device does not offer it', () => {
    store.hasChecked = true
    store.compatible = false
    store.reason = 'This browser has no WebGPU.'

    const wrapper = mount(WebGpuNotice)

    expect(wrapper.text()).toContain('WebGPU')
    expect(wrapper.text()).toContain('cannot start here')
    expect(wrapper.find('[role="status"]').exists()).toBe(true)
  })

  it('says nothing while the detection has not finished', () => {
    store.hasChecked = false
    store.compatible = false
    store.reason = null

    const wrapper = mount(WebGpuNotice)

    expect(wrapper.text()).toBe('')
  })

  it('says nothing when the device offers WebGPU', () => {
    store.hasChecked = true
    store.compatible = true
    store.reason = null

    const wrapper = mount(WebGpuNotice)

    expect(wrapper.text()).toBe('')
  })

  it('states the requirement on the global capability surface of the application', async () => {
    store.hasChecked = true
    store.compatible = false
    store.reason = null

    const wrapper = mount(App, { global: { stubs: { RouterView: true } } })
    await flushPromises()

    expect(wrapper.text()).toContain('WebGPU')
    expect(wrapper.text()).toContain('cannot start here')
  })
})
