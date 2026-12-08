import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { nextTick } from 'vue'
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
    organization_name: null as string | null,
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

async function mountShell(currentPath = '/') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: { template: '<p>home</p>' } },
      { path: '/login', name: 'login', component: { template: '<p>login</p>' } },
      { path: '/documents', name: 'documents', component: { template: '<p>documents</p>' } },
      { path: '/jobs', name: 'jobs', component: { template: '<p>jobs</p>' } },
      { path: '/reports', name: 'risk-summary', component: { template: '<p>Summary</p>' } },
      { path: '/vulnerability/reports', name: 'vulnerability-reports', component: { template: '<p>reports</p>' } },
      { path: '/risks', name: 'risks', component: { template: '<p>risks</p>' } },
      { path: '/follow-ups', name: 'risk-follow-ups', component: { template: '<p>follow-ups</p>' } },
      { path: '/acceptances', name: 'risk-acceptances', component: { template: '<p>acceptances</p>' } },
      { path: '/model', name: 'model-config', component: { template: '<p>model</p>' } },
      { path: '/templates', name: 'templates', component: { template: '<p>templates</p>' } },
      { path: '/organization', name: 'organization', component: { template: '<p>Organization</p>' } },
      { path: '/users', name: 'users', component: { template: '<p>users</p>' } },
    ],
  })
  await router.push(currentPath)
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
    sessionMock.profile.organization_name = null
    sessionMock.signOut.mockReset()
    sessionMock.signOut.mockResolvedValue(undefined)
    permissions.has.mockReset()
    permissions.has.mockReturnValue(false)
  })

  it('renders the top bar with the user name and role', async () => {
    const { wrapper } = await mountShell()
    expect(wrapper.text()).toContain('Vulnerabilities')
    expect(wrapper.text()).toContain('Carlos Gomez')
    expect(wrapper.text()).toContain('Administrator')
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

  it('shows the role as a readable label, never the stored key', async () => {
    const { wrapper } = await mountShell()

    // The profile stores `admin`; a reading surface draws `Administrator` (ADR-79).
    expect(wrapper.text()).not.toContain('admin')
    expect(wrapper.text()).not.toContain('(Administrator)')
    const role = wrapper.findAll('header span').filter((span) => span.text() === 'Administrator')
    expect(role).toHaveLength(1)
    // The role is not set in monospace (section 9.1).
    expect(role.every((span) => !span.classes().includes('font-mono'))).toBe(true)
  })

  it('renders the active organization name from the profile', async () => {
    sessionMock.profile.organization_name = 'Synthetic team'
    const { wrapper } = await mountShell()
    expect(wrapper.get('header').text()).toContain('Synthetic team')
    expect(wrapper.get('header').text()).not.toContain(sessionMock.profile.organization_id)
  })

  it('does not draw a placeholder for the active organization', async () => {
    const { wrapper } = await mountShell()

    expect(wrapper.text()).not.toContain('Active organization')
    expect(wrapper.get('header').text()).not.toContain('Active organization')
  })

  it('orders and labels the sidebar for management', async () => {
    permissions.has.mockReturnValue(true)
    const { wrapper } = await mountShell()

    // The order follows how often a decision is taken (ADR-79): the technical
    // configuration is the last entry of the administration section.
    expect(wrapper.findAll('aside nav').map((nav) => nav.findAll('a').map((link) => link.text())))
      .toEqual([
        ['Attention', 'Vulnerability', 'Documents', 'Analysis jobs'],
        ['Organization', 'Users', 'Templates', 'Model configuration'],
      ])
  })

  it('shows the main links in the sidebar', async () => {
    const { wrapper } = await mountShell()
    expect(wrapper.find('a[href="/"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/documents"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/jobs"]').exists()).toBe(false)
  })

  it('does not expose Analyze documents as a primary navigation item', async () => {
    permissions.has.mockImplementation((permission: string) => permission === 'documents.analyze')
    const { wrapper } = await mountShell()

    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(false)
  })

  it('shows analysis jobs when the read permission is granted', async () => {
    permissions.has.mockImplementation((permission: string) => permission === 'documents.view')
    const { wrapper } = await mountShell()
    expect(wrapper.find('a[href="/jobs"]').text()).toContain('Analysis jobs')
  })

  it('groups the portfolio under a single Vulnerabilities sidebar link', async () => {
    permissions.has.mockImplementation((permission: string) => permission === 'documents.view')
    const { wrapper } = await mountShell('/follow-ups')
    const sidebar = wrapper.get('aside nav')
    const risksLink = sidebar.find('a[href="/reports"]')

    expect(risksLink.text()).toContain('Vulnerability')
    expect(risksLink.classes()).toContain('border-primary')
    expect(sidebar.findAll('a').filter((link) =>
      ['/reports', '/risks', '/follow-ups', '/acceptances', '/vulnerability/reports'].includes(
        link.attributes('href') ?? '',
      ),
    )).toHaveLength(1)
  })

  it('hides administration links when the corresponding permission is missing', async () => {
    permissions.has.mockReturnValue(false)
    const { wrapper } = await mountShell()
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
    const { wrapper } = await mountShell()
    expect(wrapper.find('a[href="/model"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/templates"]').text()).toContain('Templates')
    expect(wrapper.find('a[href="/users"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/organization"]').exists()).toBe(false)
  })

  it('signs out and redirects to the login page when the sign-out button is clicked', async () => {
    const { wrapper, router } = await mountShell()
    await wrapper.find('#shell-sign-out').trigger('click')
    await flushPromises()
    expect(sessionMock.signOut).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('login')
  })

  it('keeps the sidebar hidden below `lg` until the toggle is pressed', async () => {
    permissions.has.mockReturnValue(true)
    const { wrapper } = await mountShell()

    const toggle = wrapper.get('#shell-nav-toggle')
    // The toggle belongs to the narrow layout: from `lg` the sidebar is a column.
    expect(toggle.classes()).toContain('lg:hidden')
    expect(toggle.attributes('aria-controls')).toBe('primary-navigation')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(wrapper.get('#primary-navigation').classes()).toContain('hidden')

    await toggle.trigger('click')

    const aside = wrapper.get('#primary-navigation')
    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(aside.classes()).toContain('absolute')
    expect(aside.classes()).not.toContain('hidden')
    // The veil separates the open drawer from the content it covers.
    expect(wrapper.find('.bg-overlay\\/70').exists()).toBe(true)
  })

  it('closes the navigation drawer with Escape', async () => {
    const { wrapper } = await mountShell()

    await wrapper.get('#shell-nav-toggle').trigger('click')
    expect(wrapper.get('#shell-nav-toggle').attributes('aria-expanded')).toBe('true')

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await nextTick()

    expect(wrapper.get('#shell-nav-toggle').attributes('aria-expanded')).toBe('false')
    expect(wrapper.get('#primary-navigation').classes()).toContain('hidden')
  })

  it('closes the navigation drawer when the route changes', async () => {
    permissions.has.mockReturnValue(true)
    const { wrapper, router } = await mountShell()

    await wrapper.get('#shell-nav-toggle').trigger('click')
    expect(wrapper.get('#shell-nav-toggle').attributes('aria-expanded')).toBe('true')

    await router.push('/documents')
    await flushPromises()

    // A drawer that stays open covers the screen the reader asked for.
    expect(wrapper.get('#shell-nav-toggle').attributes('aria-expanded')).toBe('false')
    expect(wrapper.get('#primary-navigation').classes()).toContain('hidden')
  })
})
