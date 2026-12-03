<script setup lang="ts">
/**
 * AppShell: The application's main frame.
 *
 * Implements section 9 of `docs/FRONTEND-ARCHITECTURE.md`:
 * - 48 px top bar with the brand, organization, theme, user, and sign-out action.
 * - 232 px sidebar with module navigation based on permissions.
 * - Flexible content area with 20 px of padding.
 *
 * Rule 9.2: "An item without permission is not shown. Hidden, period."
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Button from '@/components/Button.vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
import { usePermissionsStore } from '@/stores/permissions'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const permissions = usePermissionsStore()
const router = useRouter()
const route = useRoute()

type NavigationItem = {
  name: string
  path: string
  permission?: string
  icon:
    | 'home'
    | 'documents'
    | 'jobs'
    | 'model'
    | 'templates'
    | 'organization'
    | 'users'
    | 'risks'
}

const mainSection: NavigationItem[] = [
  { name: 'Home', path: '/', icon: 'home' },
  { name: 'Documents', path: '/documents', icon: 'documents' },
  { name: 'Analysis jobs', path: '/jobs', permission: 'documents.view', icon: 'jobs' },
  { name: 'Vulnerability', path: '/reports', permission: 'documents.view', icon: 'risks' },
]

const visibleMainItems = computed(() =>
  mainSection.filter(
    (item) => item.permission === undefined || permissions.has(item.permission),
  ),
)

const administrationSection: NavigationItem[] = [
  {
    name: 'Model configuration',
    path: '/model',
    permission: 'model_configuration.view',
    icon: 'model',
  },
  {
    name: 'Templates',
    path: '/templates',
    permission: 'templates.view',
    icon: 'templates',
  },
  {
    name: 'Organization',
    path: '/organization',
    permission: 'organization.manage',
    icon: 'organization',
  },
  {
    name: 'Users',
    path: '/users',
    permission: 'users.manage',
    icon: 'users',
  },
]

const visibleAdministrationItems = computed(() =>
  administrationSection.filter(
    (item) => item.permission === undefined || permissions.has(item.permission),
  ),
)

function isActiveRoute(path: string): boolean {
  if (path === '/') {
    return route.path === '/'
  }
  if (path === '/reports') {
    return ['/reports', '/portfolio-summary', '/risks', '/follow-ups', '/acceptances', '/vulnerability/reports']
      .includes(route.path)
  }
  return route.path.startsWith(path)
}

async function handleSignOut(): Promise<void> {
  await session.signOut()
  await router.push({ name: 'login' })
}

const userName = computed(() => {
  const p = session.profile
  if (!p) return 'User'
  return p.display_name ?? `${p.first_name} ${p.last_name}`
})

const userRole = computed(() => {
  const role = session.profile?.role
  const roleLabels: Record<string, string> = {
    administrator: 'Administrator',
    analyst: 'Analyst',
  }
  return role ? roleLabels[role] ?? role : 'Analyst'
})
</script>

<template>
  <div class="fixed inset-x-0 top-0 flex h-dvh w-full min-w-0 flex-col overflow-hidden bg-background text-text-2">
    <!-- 48 px top bar -->
    <header class="flex h-12 shrink-0 items-center justify-between border-b border-border bg-surface-2 px-4">
      <div class="flex items-center gap-3">
        <RouterLink
          to="/"
          class="text-base font-semibold text-text hover:text-primary-text"
        >
          Risk-app
        </RouterLink>
        <span class="text-border">|</span>
        <span class="text-xs text-text-3">
          {{ session.profile?.organization_id ? 'Active organization' : 'Document analysis' }}
        </span>
      </div>

      <div class="flex items-center gap-4">
        <ThemeToggle />

        <div class="hidden items-center gap-2 sm:flex">
          <span class="text-sm font-medium text-text">
            {{ userName }}
          </span>
          <span class="font-mono text-xs text-text-3">
            ({{ userRole }})
          </span>
        </div>

        <Button
          id="shell-sign-out"
          variant="secondary"
          :disabled="session.loading"
          @click="handleSignOut"
        >
          Log out
        </Button>
      </div>
    </header>

    <!-- Main body with the sidebar and content -->
    <div class="flex min-h-0 min-w-0 flex-1 overflow-hidden">
      <!-- 232 px sidebar -->
      <aside
        class="flex w-[232px] shrink-0 flex-col justify-between border-r border-border bg-surface py-3"
        aria-label="Primary navigation"
      >
        <div class="flex flex-col gap-4">
          <!-- Main section -->
          <div>
            <p class="px-3 pb-1 text-xs font-semibold tracking-wider text-text-4 uppercase">
              Main
            </p>
            <nav class="flex flex-col">
              <RouterLink
                v-for="item in visibleMainItems"
                :key="item.path"
                :to="item.path"
                class="flex h-8 items-center gap-2 px-3 text-sm transition-colors"
                :class="
                  isActiveRoute(item.path)
                    ? 'border-l-2 border-primary bg-surface-3 font-medium text-text'
                    : 'border-l-2 border-transparent text-text-2 hover:bg-surface-2 hover:text-text'
                "
              >
                <!-- Home icon -->
                <svg
                  v-if="item.icon === 'home'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M3 10l9-7 9 7v11h-6v-6h-6v6H3V10z" />
                </svg>

                <!-- Documents icon -->
                <svg
                  v-else-if="item.icon === 'documents'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M14 2H6v20h12V8l-4-6z" />
                  <path d="M14 2v6h6" />
                  <path d="M9 13h6" />
                  <path d="M9 17h4" />
                </svg>

                <svg
                  v-else-if="item.icon === 'jobs'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <circle
                    cx="12"
                    cy="12"
                    r="9"
                  />
                  <path d="M12 7v5l3 2" />
                </svg>

                <svg
                  v-else-if="item.icon === 'risks'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M4 19V5M4 19h17" />
                  <path d="m7 15 4-4 3 2 5-6" />
                  <circle
                    cx="19"
                    cy="7"
                    r="1"
                  />
                </svg>

                <span>{{ item.name }}</span>
              </RouterLink>
            </nav>
          </div>

          <!-- Administration section -->
          <div v-if="visibleAdministrationItems.length > 0">
            <p class="px-3 pb-1 text-xs font-semibold tracking-wider text-text-4 uppercase">
              Administration
            </p>
            <nav class="flex flex-col">
              <RouterLink
                v-for="item in visibleAdministrationItems"
                :key="item.path"
                :to="item.path"
                class="flex h-8 items-center gap-2 px-3 text-sm transition-colors"
                :class="
                  isActiveRoute(item.path)
                    ? 'border-l-2 border-primary bg-surface-3 font-medium text-text'
                    : 'border-l-2 border-transparent text-text-2 hover:bg-surface-2 hover:text-text'
                "
              >
                <!-- Model icon -->
                <svg
                  v-if="item.icon === 'model'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <circle
                    cx="12"
                    cy="12"
                    r="3"
                  />
                  <path
                    d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-2 2 2 2 0 01-2-2v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83 0 2 2 0 010-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 01-2-2 2 2 0 012-2h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 010-2.83 2 2 0 012.83 0l.06.06a1.65 1.65 0 001.82.33H9a1.65 1.65 0 001-1.51V3a2 2 0 012-2 2 2 0 012 2v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 0 2 2 0 010 2.83l-.06.06a1.65 1.65 0 00-.33 1.82V9a1.65 1.65 0 001.51 1H21a2 2 0 012 2 2 2 0 01-2 2h-.09a1.65 1.65 0 00-1.51 1z"
                  />
                </svg>

                <!-- Templates icon -->
                <svg
                  v-else-if="item.icon === 'templates'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <rect
                    x="4"
                    y="3"
                    width="16"
                    height="18"
                  />
                  <path d="M8 8h8M8 12h8M8 16h5" />
                </svg>

                <!-- Organization icon -->
                <svg
                  v-else-if="item.icon === 'organization'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M3 21h18" />
                  <path d="M5 21V7l8-4v18" />
                  <path d="M19 21V11l-6-3" />
                  <path d="M9 9h1" />
                  <path d="M9 13h1" />
                  <path d="M9 17h1" />
                </svg>

                <!-- Users icon -->
                <svg
                  v-else-if="item.icon === 'users'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2" />
                  <circle
                    cx="9"
                    cy="7"
                    r="4"
                  />
                  <path d="M23 21v-2a4 4 0 00-3-3.87" />
                  <path d="M16 3.13a4 4 0 010 7.75" />
                </svg>

                <span>{{ item.name }}</span>
              </RouterLink>
            </nav>
          </div>
        </div>

        <!-- Sidebar footer -->
        <div class="border-t border-border px-3 pt-3">
          <p class="text-xs text-text-4">
            v0.1.0 · Private analysis
          </p>
        </div>
      </aside>

      <!-- Flexible content area (20 px padding) -->
      <main class="min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain bg-background p-5">
        <slot />
      </main>
    </div>
  </div>
</template>
