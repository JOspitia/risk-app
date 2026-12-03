<script setup lang="ts">
/**
 * Roles, permissions, and organization members.
 *
 * This screen requires `organization.manage` (HU-02, section 7.3). It shows:
 *
 * 1. The **permissions for this session**, resolved from
 *    `organizaciones_miembros` (HU-02 CA-06), never from request input or a header.
 * 2. The **role and permission matrix**: catalog roles and the permissions
 *    granted to each one.
 *
 * The session's role is highlighted in the matrix. The backend resolves it
 * from the profile and `organizaciones_miembros` (`get_profile.py`), not from
 * a role selected by the user.
 */
import { computed, onMounted } from 'vue'

import InlineNotice from '@/components/InlineNotice.vue'
import Loading from '@/components/Loading.vue'
import EmptyState from '@/components/EmptyState.vue'
import Panel from '@/components/Panel.vue'
import { roleLabel } from '@/shared/labels'
import { useRoleCatalogStore } from '@/stores/roleCatalog'
import { useSessionStore } from '@/stores/session'

const catalog = useRoleCatalogStore()
const session = useSessionStore()

onMounted(() => {
  void catalog.load()
})

/** The role assigned to the current user in this organization. */
const currentRole = computed(() => session.profile?.role ?? '')

/**
 * All catalog permissions, combined from each role.
 *
 * Read the matrix by permission: comparing roles means comparing columns in
 * the same permission row.
 */
const catalogPermissions = computed(() => {
  const allPermissions = new Set<string>()
  for (const role of catalog.roles) {
    for (const permission of role.permissions) {
      allPermissions.add(permission)
    }
  }
  return [...allPermissions].sort()
})

/** Map stable permission keys to English labels for display. */
function permissionLabel(permissionKey: string): string {
  const labels: Record<string, string> = {
    'documents.view': 'View documents and results',
    'documents.analyze': 'Analyze documents',
    'documents.delete': 'Delete documents',
    'documents.share': 'Share documents',
    'files.download': 'Download original files',
    'files.delete': 'Delete stored files',
    'analyses.view_all': 'View other users’ analyses',
    'templates.view': 'View extraction templates',
    'templates.edit': 'Manage extraction templates',
    'model_configuration.view': 'View engine settings',
    'model_configuration.edit': 'Edit engine settings',
    'users.manage': 'Manage users',
    'organization.manage': 'Manage organization',
    'audit_log.view': 'View the audit log',
    'risks.manage': 'Manage vulnerabilities',
  }
  return labels[permissionKey] ?? permissionKey
}
</script>

<template>
  <div>
    <header class="border-b border-border pb-4">
      <h1 class="text-xl font-semibold text-text">
        Roles and permissions
      </h1>
      <p class="mt-1 text-sm text-text-3">
        Review catalog roles, their permissions, and the permissions granted to this session.
      </p>
    </header>

    <InlineNotice
      v-if="catalog.error !== null"
      class="mt-6"
      :message="catalog.error"
    />

    <Loading
      v-else-if="catalog.loading || !catalog.loaded"
      class="mt-6"
    />

    <template v-else>
      <Panel
        class="mt-6"
        title="Permissions of this session"
      >
        <p class="text-sm text-text-3">
          Effective role:
          <!--
            The catalog name when the role is in the catalog, and the shared
            readable label otherwise: a stored key is never a label, and a label
            is not set in monospace (sections 14 and 9.1 of
            `docs/FRONTEND-ARCHITECTURE.md`).
          -->
          <span class="text-text-2">{{ catalog.roles.find((role) => role.key === currentRole)?.name ?? roleLabel(currentRole) }}</span>
        </p>

        <ul
          v-if="catalog.effectivePermissions.length > 0"
          class="mt-3 flex flex-wrap gap-x-4 gap-y-1"
        >
          <li
            v-for="permission in catalog.effectivePermissions"
            :key="permission"
            class="text-sm text-text-2"
          >
            {{ permissionLabel(permission) }}
          </li>
        </ul>

        <EmptyState
          v-else
          title="This session has no granted permissions"
          text="An organization administrator can grant them in the role matrix."
        />
      </Panel>

      <Panel
        class="mt-6"
        title="Role and permission matrix"
      >
        <EmptyState
          v-if="catalog.roles.length === 0"
          title="The role catalog is empty"
          text="There are no roles in this organization yet."
        />

        <table
          v-else
          class="w-full border-collapse text-sm"
        >
          <caption class="sr-only">
            Permissions for each catalog role
          </caption>
          <thead>
            <tr>
              <th
                scope="col"
                class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
              >
                <span class="text-xs uppercase tracking-wide text-text-3">
                  Permission
                </span>
              </th>
              <th
                v-for="role in catalog.roles"
                :key="role.key"
                scope="col"
                class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
              >
                <span class="block font-semibold text-text-2">
                  {{ role.name }}
                </span>
                <span
                  v-if="role.key === currentRole"
                  class="block text-xs text-text-3"
                >
                  (current role)
                </span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="permission in catalogPermissions"
              :key="permission"
            >
              <th
                scope="row"
                class="border-b border-border px-2 py-1.5 text-left text-sm font-normal text-text-2"
              >
                {{ permissionLabel(permission) }}
              </th>
              <td
                v-for="role in catalog.roles"
                :key="role.key"
                class="border-b border-border px-2 py-1.5 text-center"
                :class="role.key === currentRole ? 'bg-primary-subtle' : ''"
              >
                <!--
                  The mark is an inline monochrome icon: 1.5 px stroke,
                  `currentColor`, square corners, and never the only
                  information, so the text alternative carries the meaning
                  (section 8 of `docs/FRONTEND-ARCHITECTURE.md`).
                -->
                <template v-if="role.permissions.includes(permission)">
                  <svg
                    class="inline-block h-4 w-4 text-primary-text"
                    viewBox="0 0 16 16"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.5"
                    stroke-linecap="square"
                    aria-hidden="true"
                  >
                    <path d="M3 8.5L6.5 12L13 4.5" />
                  </svg>
                  <span class="sr-only">Granted</span>
                </template>
                <template v-else>
                  <span
                    class="text-text-4"
                    aria-hidden="true"
                  >—</span>
                  <span class="sr-only">Not granted</span>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </Panel>
    </template>
  </div>
</template>
