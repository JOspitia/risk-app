import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const sessionMock = vi.hoisted(() => ({
  loading: false,
  authenticated: true,
  profile: {
    id: '8f3c0000-0000-0000-0000-000000000000',
    first_name: 'Carlos',
    last_name: 'Gomez',
    second_last_name: null,
    display_name: 'Carlos Gomez',
    role: 'admin',
    organization_id: 'c41a0000-0000-0000-0000-000000000000',
    must_change_password: false,
  },
  signOut: vi.fn(),
}))

vi.mock('@/stores/session', () => ({
  useSessionStore: () => sessionMock,
}))

const permissions = vi.hoisted(() => ({
  permissions: [] as string[],
  loaded: true,
  loading: false,
  error: null as string | null,
  load: vi.fn(async () => {}),
  has: vi.fn((_permission: string): boolean => false),
}))

vi.mock('@/stores/permissions', () => ({
  usePermissionsStore: () => permissions,
}))

import AppShell from './AppShell.vue'

async function montarShell(pathActual = '/') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: { template: '<p>inicio</p>' } },
      { path: '/login', name: 'login', component: { template: '<p>login</p>' } },
      { path: '/documents', name: 'documents', component: { template: '<p>documentos</p>' } },
      { path: '/jobs', name: 'jobs', component: { template: '<p>trabajos</p>' } },
      { path: '/reports', name: 'summary', component: { template: '<p>Summary</p>' } },
      { path: '/vulnerability/reports', name: 'vulnerability-reports', component: { template: '<p>reports</p>' } },
      { path: '/risks', name: 'risks', component: { template: '<p>risks</p>' } },
      { path: '/follow-ups', name: 'seguimientos', component: { template: '<p>seguimientos</p>' } },
      { path: '/acceptances', name: 'aceptaciones', component: { template: '<p>aceptaciones</p>' } },
      { path: '/model', name: 'model-config', component: { template: '<p>model</p>' } },
      { path: '/templates', name: 'templates', component: { template: '<p>templates</p>' } },
      { path: '/organization', name: 'organization', component: { template: '<p>Organization</p>' } },
      { path: '/users', name: 'users', component: { template: '<p>users</p>' } },
    ],
  })
  await router.push(pathActual)
  await router.isReady()
  const pinia = createPinia()
  const wrapper = mount(AppShell, {
    global: { plugins: [router, pinia] },
    slots: {
      default: '<div id="test-content">Content inside the shell</div>',
    },
  })
  return { wrapper, router }
}

describe('AppShell', () => {
  beforeEach(() => {
    sessionMock.signOut.mockReset()
    sessionMock.signOut.mockResolvedValue(undefined)
    permissions.has.mockReset()
    permissions.has.mockReturnValue(false)
  })

  it('renders the top bar with the user name and role', async () => {
    const { wrapper } = await montarShell()
    expect(wrapper.text()).toContain('Risk-app')
    expect(wrapper.text()).toContain('Carlos Gomez')
    expect(wrapper.text()).toContain('(admin)')
    expect(wrapper.find('#test-content').exists()).toBe(true)
    const shell = wrapper.find('div.h-dvh')
    expect(shell.classes()).toContain('fixed')
    expect(shell.classes()).toContain('inset-x-0')
    expect(shell.classes()).toContain('top-0')
    expect(shell.classes()).toContain('w-full')
    expect(wrapper.find('main').classes()).toContain('min-h-0')
    expect(wrapper.find('main').classes()).toContain('min-w-0')
    expect(wrapper.find('main').classes()).toContain('overscroll-contain')
  })

  it('shows the main links in the sidebar', async () => {
    const { wrapper } = await montarShell()
    expect(wrapper.find('a[href="/"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/documents"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/jobs"]').exists()).toBe(false)
  })

  it('does not expose Analyze documents as a primary navigation item', async () => {
    permissions.has.mockImplementation((permission: string) => permission === 'documents.analyze')
    const { wrapper } = await montarShell()

    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(false)
  })

  it('shows analysis jobs when the read permission is granted', async () => {
    permissions.has.mockImplementation((permission: string) => permission === 'documents.view')
    const { wrapper } = await montarShell()
    expect(wrapper.find('a[href="/jobs"]').text()).toContain('Analysis jobs')
  })

  it('groups the portfolio under a single Vulnerabilities sidebar link', async () => {
    permissions.has.mockImplementation((permission: string) => permission === 'documents.view')
    const { wrapper } = await montarShell('/follow-ups')
    const lateral = wrapper.get('aside nav')
    const enlaceRiesgos = lateral.find('a[href="/reports"]')

    expect(enlaceRiesgos.text()).toContain('Vulnerability')
    expect(enlaceRiesgos.classes()).toContain('border-primary')
    expect(lateral.findAll('a').filter((enlace) =>
      ['/reports', '/risks', '/follow-ups', '/acceptances', '/vulnerability/reports'].includes(
        enlace.attributes('href') ?? '',
      ),
    )).toHaveLength(1)
  })

  it('hides administration links when the corresponding permission is missing', async () => {
    permissions.has.mockReturnValue(false)
    const { wrapper } = await montarShell()
    expect(wrapper.find('a[href="/model"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/templates"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/organization"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/users"]').exists()).toBe(false)
  })

  it('shows administration links when the corresponding permissions are granted', async () => {
    permissions.has.mockImplementation(
      (p: string) =>
        p === 'model_configuration.view' || p === 'templates.view' || p === 'users.manage',
    )
    const { wrapper } = await montarShell()
    expect(wrapper.find('a[href="/model"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/templates"]').text()).toContain('Templates')
    expect(wrapper.find('a[href="/users"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/organization"]').exists()).toBe(false)
  })

  it('signs out and redirects to the login page when the sign-out button is clicked', async () => {
    const { wrapper, router } = await montarShell()
    await wrapper.find('#shell-sign-out').trigger('click')
    await flushPromises()
    expect(sessionMock.signOut).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('login')
  })
})
