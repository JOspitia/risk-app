import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  detectCapabilities: vi.fn(async () => {}),
  session: { authenticated: false, session: null as { user: { id: string } } | null },
  route: { meta: { public: true }, name: 'login' },
  syncPendingResults: vi.fn(),
}))

vi.mock('vue-router', () => ({
  useRoute: () => mocks.route,
}))

vi.mock('@/stores/capabilities', () => ({
  useCapabilitiesStore: () => ({ detect: mocks.detectCapabilities }),
}))

vi.mock('@/stores/session', () => ({
  useSessionStore: () => mocks.session,
}))

vi.mock('@/services/analysisOutbox', () => ({
  syncPendingResults: mocks.syncPendingResults,
}))

vi.mock('@/components/AppShell.vue', () => ({
  default: { template: '<div><slot /></div>' },
}))

import App from '@/App.vue'

describe('App', () => {
  it('checks device capability when the application starts', async () => {
    mocks.detectCapabilities.mockClear()

    mount(App, { global: { stubs: { RouterView: true } } })
    await flushPromises()

    expect(mocks.detectCapabilities).toHaveBeenCalledOnce()
  })
})
