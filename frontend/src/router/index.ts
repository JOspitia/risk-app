import {
  createRouter,
  createWebHistory,
} from 'vue-router'
import type {
  RouteLocationNormalized,
  RouteLocationRaw,
  Router,
  RouterHistory,
} from 'vue-router'

import { registerUnauthenticatedHandler } from '@/api/client'
import { usePermissionsStore } from '@/stores/permissions'
import { useSessionStore } from '@/stores/session'

/*
 * Routing.
 *
 * Permission guards use the effective permissions returned by
 * `GET /api/v1/permissions`. The router is **not** the authority: it hides
 * buttons and routes, but the backend use case checks permissions (AGENTS.md
 * rule 2.2). The backend denies a missing permission even when the frontend
 * route exists.
 */

declare module 'vue-router' {
  interface RouteMeta {
    /** Whether the route can be opened without a session. */
    public?: boolean
    /** Permission required by the route. Without one, only a session is required. */
    permission?: string
  }
}

/**
 * Navigation guard.
 *
 * The order follows HU-01: public routes first, then the session, the required
 * credential change (CA-12), and finally the route permission. No redirect
 * loops: the credential-change page does not redirect to itself.
 *
 * **The credential change comes before the permission check**: a page that
 * requires a permission cannot skip a mandatory credential change (HU-01 CA-12).
 */
export async function sessionGuard(
  to: RouteLocationNormalized,
): Promise<true | RouteLocationRaw> {
  const session = useSessionStore()

  // Restore the session before deciding. After a reload, the store does not yet
  // know whether a session exists; without this, the guard would redirect an
  // authenticated user to the sign-in page.
  if (!session.restored) {
    await session.restoreSession()
  }

  if (to.meta.public === true) {
    return true
  }

  if (!session.authenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  if (session.mustChangePassword && to.name !== 'change-password') {
    return { name: 'change-password' }
  }

  const permission = to.meta.permission
  if (permission !== undefined) {
    const permissions = usePermissionsStore()
    await permissions.load()
    if (!permissions.has(permission)) {
      // Without the permission, block the route and return the user to the home page.
      return { name: 'home' }
    }
  }

  return true
}

export function createAppRouter(
  history: RouterHistory = createWebHistory(import.meta.env.BASE_URL),
): Router {
  const router = createRouter({
    history: history,
    routes: [
      {
        path: '/',
        name: 'home',
        component: () => import('@/views/HomeView.vue'),
      },
      {
        path: '/login',
        name: 'login',
        component: () => import('@/views/LoginView.vue'),
        meta: { public: true },
      },
      {
        path: '/change-password',
        name: 'change-password',
        component: () => import('@/views/ChangePasswordView.vue'),
      },
      {
        path: '/documents',
        name: 'documents',
        component: () => import('@/views/DocumentsView.vue'),
        meta: { permission: 'documents.view' },
      },
      {
        // The portfolio breakdown is embedded in this screen, so the standalone
        // `/portfolio-summary` route is retired: no navigation element linked it,
        // and a second entry to the same content is one more place to look (ADR-79).
        path: '/reports',
        name: 'risk-summary',
        component: () => import('@/views/RiskSummaryView.vue'),
        meta: { permission: 'documents.view' },
      },
      {
        path: '/vulnerability/reports',
        name: 'vulnerability-reports',
        component: () => import('@/views/ReportsView.vue'),
        meta: { permission: 'documents.view' },
      },
      {
        path: '/risks',
        name: 'risks',
        component: () => import('@/views/RisksView.vue'),
        meta: { permission: 'documents.view' },
      },
      {
        path: '/follow-ups',
        name: 'risk-follow-ups',
        component: () => import('@/views/FollowUpsView.vue'),
        meta: { permission: 'documents.view' },
      },
      {
        path: '/acceptances',
        name: 'risk-acceptances',
        component: () => import('@/views/AcceptancesView.vue'),
        meta: { permission: 'documents.view' },
      },
      {
        path: '/jobs',
        name: 'jobs',
        component: () => import('@/views/JobsView.vue'),
        meta: { permission: 'documents.view' },
      },
      {
        path: '/documents/new',
        name: 'new-document',
        component: () => import('@/views/NewDocumentView.vue'),
        meta: { permission: 'documents.analyze' },
      },
      {
        // Keep this before `/documents/:id`: Vue Router resolves segments in order,
        // and this route has more segments than the detail route.
        path: '/documents/:id/analysis',
        name: 'document-analysis',
        component: () => import('@/views/DocumentAnalysisView.vue'),
        meta: { permission: 'documents.analyze' },
      },
      {
        // Reanalysis (HU-10) sits alongside analysis: it uses the same flow with
        // the current template and has more segments than the detail route.
        path: '/documents/:id/reanalysis',
        name: 'document-reanalysis',
        component: () => import('@/views/DocumentAnalysisView.vue'),
        meta: { permission: 'documents.analyze' },
      },
      {
        path: '/documents/:id',
        name: 'document-details',
        component: () => import('@/views/DocumentDetailsView.vue'),
        meta: { permission: 'documents.view' },
      },
      {
        path: '/model',
        name: 'model-config',
        component: () => import('@/views/ModelConfigView.vue'),
        meta: { permission: 'model_configuration.view' },
      },
      {
        // HU-11: template list, visible to all three roles.
        path: '/templates',
        name: 'templates',
        component: () => import('@/views/TemplatesView.vue'),
        meta: { permission: 'templates.view' },
      },
      {
        // HU-11: template editor. Creation uses the same route with the `new` identifier.
        //
        // `/templates` and `/templates/:id` do not conflict: the editor has one
        // more segment. Keep the route order aligned with the screen map.
        path: '/templates/:id',
        name: 'edit-template',
        component: () => import('@/views/TemplateEditorView.vue'),
        meta: { permission: 'templates.edit' },
      },
      {
        path: '/organization',
        name: 'organization',
        component: () => import('@/views/OrganizationView.vue'),
        meta: { permission: 'organization.manage' },
      },
      {
        path: '/users',
        name: 'users',
        component: () => import('@/views/UsersView.vue'),
        meta: { permission: 'users.manage' },
      },
    ],
  })

  router.beforeEach(sessionGuard)

  // The backend returns 401 when the token is no longer valid. Clear the session
  // and return to sign-in **once**: the HTTP client does not repeat the redirect
  // until a new session starts.
  registerUnauthenticatedHandler(async () => {
    const session = useSessionStore()
    session.clearSession()
    if (router.currentRoute.value.name !== 'login') {
      await router.push({ name: 'login' })
    }
  })

  return router
}

export const router = createAppRouter()
