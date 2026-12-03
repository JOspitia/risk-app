import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Role } from '@/stores/roleCatalog'

const catalog = vi.hoisted(() => ({
  roles: [] as Role[],
  effectivePermissions: [] as string[],
  loaded: true,
  loading: false,
  error: null as string | null,
  load: vi.fn(async () => {}),
}))

vi.mock('@/stores/roleCatalog', () => ({
  useRoleCatalogStore: () => catalog,
}))

const session = vi.hoisted(() => ({
  profile: {
    id: '8f3c0000-0000-0000-0000-000000000000',
    first_name: 'Ana',
    last_name: 'Restrepo',
    second_last_name: null,
    display_name: 'Ana Restrepo Duque',
    role: 'admin',
    organization_id: 'c41a0000-0000-0000-0000-000000000000',
    must_change_password: false,
  },
}))

vi.mock('@/stores/session', () => ({
  useSessionStore: () => session,
}))

import OrganizationView from '@/views/OrganizationView.vue'

const ROLES: Role[] = [
  {
    key: 'admin',
    name: 'Administrator',
    description: 'Manages the organization',
    is_system: true,
    permissions: ['documents.view', 'organization.manage'],
  },
  {
    key: 'analist',
    name: 'Risk Analyst',
    description: 'Analyzes documents',
    is_system: true,
    permissions: ['documents.view'],
  },
]

function mountView() {
  return mount(OrganizationView)
}

describe('OrganizationView', () => {
  beforeEach(() => {
    catalog.roles = ROLES
    catalog.effectivePermissions = [
      'documents.view',
      'organization.manage',
    ]
    catalog.loaded = true
    catalog.loading = false
    catalog.error = null
    catalog.load.mockClear()
    session.profile.role = 'admin'
  })

  it('displays catalog roles and their permissions', () => {
    const wrapper = mountView()

    expect(wrapper.text()).toContain('Administrator')
    expect(wrapper.text()).toContain('Risk Analyst')
    expect(wrapper.text()).toContain('View documents and results')
    expect(wrapper.text()).toContain('Manage organization')
    expect(wrapper.text()).not.toContain('documents.view')
  })

  it('highlights the current role and lists its permissions', () => {
    const wrapper = mountView()

    expect(wrapper.text()).toContain('Effective role:')
    expect(wrapper.text()).toContain('Permissions of this session')
    // The role is a readable label, never the key the system stores
    // (section 14 of `docs/FRONTEND-ARCHITECTURE.md`).
    expect(wrapper.text()).toContain('Administrator')
    expect(wrapper.text()).not.toContain('admin')
    // A label is not set in monospace (section 9.1).
    expect(wrapper.find('.font-mono').exists()).toBe(false)
  })

  it('labels a role that is not in the catalog instead of showing its key', () => {
    session.profile.role = 'security_lead'

    const wrapper = mountView()

    expect(wrapper.text()).toContain('Security lead')
    expect(wrapper.text()).not.toContain('security_lead')
  })

  it('marks a granted permission with an icon and a text alternative', () => {
    const wrapper = mountView()

    // The mark is an inline monochrome icon, never a character, and never the
    // only information: the text alternative carries the meaning (section 8).
    expect(wrapper.text()).not.toContain('✓')
    const icon = wrapper.get('svg[aria-hidden="true"]')
    expect(icon.attributes('stroke')).toBe('currentColor')
    expect(icon.attributes('stroke-width')).toBe('1.5')
    expect(wrapper.text()).toContain('Granted')
    expect(wrapper.text()).toContain('Not granted')
  })

  it('shows an empty state when the catalog has no roles', () => {
    catalog.roles = []
    catalog.effectivePermissions = []

    const wrapper = mountView()

    expect(wrapper.text()).toContain('The role catalog is empty')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('displays API errors on the page', () => {
    catalog.error = 'The organization.manage permission is required'

    const wrapper = mountView()

    expect(wrapper.text()).toContain(
      'The organization.manage permission is required',
    )
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })
})
