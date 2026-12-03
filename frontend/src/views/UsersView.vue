<script setup lang="ts">
/** Organization user administration (HU-03). */
import { computed, onMounted, ref } from 'vue'
import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import SelectField from '@/components/SelectField.vue'
import Dialog from '@/components/Dialog.vue'
import EmptyState from '@/components/EmptyState.vue'
import UserForm from '@/components/UserForm.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import { useRoleCatalogStore } from '@/stores/roleCatalog'
import { useSessionStore } from '@/stores/session'
import { useUsersStore } from '@/stores/users'
import type { NewUserData, User } from '@/stores/users'
import { roleLabel } from '@/shared/labels'

const users = useUsersStore()
const catalog = useRoleCatalogStore()
const session = useSessionStore()
onMounted(() => { void users.load(); void catalog.load() })
const notice = ref<{ message: string; tone: 'error' | 'warning' | 'success' } | null>(null)
const createDialogOpen = ref(false)
const creating = ref(false)
const createError = ref<{ code: string; message: string } | null>(null)
const pendingDeactivation = ref<User | null>(null)
const deactivationError = ref<string | null>(null)
const busyUserId = ref<string | null>(null)
const proposedRoles = ref<Record<string, string>>({})
const organizationId = computed(() => session.profile?.organization_id ?? '')
function displayName(user: User): string {
  return user.display_name ?? [user.first_name, user.last_name, user.second_last_name].filter(Boolean).join(' ')
}
function isCurrentUser(user: User): boolean { return user.id === session.profile?.id }
const roleOptions = computed(() => {
  if (catalog.roles.length > 0) return catalog.roles.map((role) => ({ value: role.key, label: role.name }))
  const inUse = new Set(users.users.map((user) => user.role))
  return [...inUse].map((key) => ({ value: key, label: roleLabel(key) }))
})
function showNotice(message: string, tone: 'error' | 'warning' | 'success'): void { notice.value = { message, tone } }
function openCreateDialog(): void { createError.value = null; createDialogOpen.value = true }
function closeCreateDialog(): void { createDialogOpen.value = false; createError.value = null }
async function createUser(data: NewUserData): Promise<void> {
  createError.value = null; creating.value = true
  const result = await users.create(data); creating.value = false
  if (result.ok) { closeCreateDialog(); showNotice(result.message, 'success'); await users.load() }
  else if (result.code === 'notification_failed') { closeCreateDialog(); showNotice(result.message, 'warning'); await users.load() }
  else createError.value = { code: result.code, message: result.message }
}
async function changeRole(user: User, role: string): Promise<void> {
  if (role === user.role) return
  proposedRoles.value = { ...proposedRoles.value, [user.id]: role }; busyUserId.value = user.id
  const result = await users.updateRole(user.id, role); busyUserId.value = null
  const pending = { ...proposedRoles.value }; delete pending[user.id]; proposedRoles.value = pending
  if (!result.ok) { showNotice(result.message, 'error'); return }
  if (result.user !== null) users.replace(result.user)
  showNotice('The role was updated.', 'success')
}
function requestDeactivation(user: User): void { deactivationError.value = null; pendingDeactivation.value = user }
function closeDeactivationDialog(): void { pendingDeactivation.value = null; deactivationError.value = null }
async function confirmDeactivation(): Promise<void> {
  const user = pendingDeactivation.value
  if (user === null) return
  deactivationError.value = null; busyUserId.value = user.id
  const result = await users.updateStatus(user.id, false); busyUserId.value = null
  if (!result.ok) { deactivationError.value = result.message; return }
  closeDeactivationDialog()
  if (result.user !== null) users.replace(result.user)
  showNotice('The account was deactivated.', 'success')
}
async function reactivate(user: User): Promise<void> {
  busyUserId.value = user.id
  const result = await users.updateStatus(user.id, true); busyUserId.value = null
  if (!result.ok) { showNotice(result.message, 'error'); return }
  if (result.user !== null) users.replace(result.user)
  showNotice('The account was reactivated.', 'success')
}
async function resendCredentials(user: User): Promise<void> {
  busyUserId.value = user.id
  const result = await users.resendCredentials(user.id); busyUserId.value = null
  if (!result.ok) { showNotice(result.message, result.code === 'notification_failed' ? 'warning' : 'error'); return }
  if (result.user !== null) users.replace(result.user)
  showNotice(result.message, 'success')
}
</script>

<template>
  <div>
    <header class="flex items-start justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Users
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Organization accounts, roles, and status.
        </p>
      </div>

      <Button
        id="new-user"
        variant="primary"
        :disabled="organizationId === ''"
        @click="openCreateDialog"
      >
        New user
      </Button>
    </header>

    <InlineNotice
      v-if="users.errorMessage !== null"
      class="mt-6"
      :message="users.errorMessage"
    />

    <InlineNotice
      v-if="notice !== null"
      class="mt-6"
      :message="notice.message"
      :tone="notice.tone"
    />

    <Loading
      v-if="!users.loaded && users.errorMessage === null"
      class="mt-6"
    />

    <Panel
      v-if="users.loaded"
      class="mt-6"
      title="Organization members"
    >
      <EmptyState
        v-if="users.users.length === 0"
        title="There are no users in the organization yet"
        text="Use the 'New user' button to create the first account."
      />

      <table
        v-else
        class="w-full border-collapse text-sm"
      >
        <caption class="sr-only">
          Organization members, roles, and account status
        </caption>
        <thead>
          <tr>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Name
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Email
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Role
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Status
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Credential
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Actions
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="user in users.users"
            :key="user.id"
            class="border-b border-border"
          >
            <th
              scope="row"
              class="px-2 py-1.5 text-left font-normal"
            >
              <span class="block font-semibold text-text-2">
                {{ displayName(user) }}
              </span>
              <span
                v-if="isCurrentUser(user)"
                class="block text-xs text-text-3"
              >
                (you)
              </span>
            </th>

            <td class="px-2 py-1.5 text-text-2">
              {{ user.email }}
            </td>

            <td class="px-2 py-0">
              <SelectField
                :id="`role-${user.id}`"
                :model-value="proposedRoles[user.id] ?? user.role"
                :label="`Role of ${displayName(user)}`"
                hide-label
                :options="roleOptions.map(({ value, label }) => ({ value, text: label }))"
                :disabled="busyUserId === user.id"
                @update:model-value="changeRole(user, $event)"
              />
            </td>

            <td class="px-2 py-1.5">
              <StatusBadge
                :text="user.active ? 'Active' : 'Inactive'"
                :tone="user.active ? 'success' : 'neutral'"
              />
            </td>

            <td class="px-2 py-1.5">
              <StatusBadge
                v-if="user.must_change_password"
                text="Change required"
                tone="warning"
              />
              <span
                v-else
                class="text-text-4"
              >
                —
              </span>
            </td>

            <td class="px-2 py-1.5">
              <!-- An action label is never broken in two lines: "Resend
                   credential" wrapped in a narrow column reads as two actions. -->
              <div class="flex items-center gap-1 whitespace-nowrap">
                <Button
                  :id="`resend-credentials-${user.id}`"
                  variant="ghost"
                  :disabled="busyUserId === user.id"
                  @click="resendCredentials(user)"
                >
                  Resend credential
                </Button>
                <Button
                  :id="`${user.active ? 'deactivate' : 'reactivate'}-${user.id}`"
                  variant="ghost"
                  :disabled="busyUserId === user.id"
                  @click="user.active ? requestDeactivation(user) : reactivate(user)"
                >
                  {{ user.active ? 'Deactivate' : 'Reactivate' }}
                </Button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </Panel>

    <Dialog
      :open="createDialogOpen"
      title="New user"
      @close="closeCreateDialog"
    >
      <UserForm
        v-if="createDialogOpen"
        :organization-id="organizationId"
        :roles="roleOptions"
        :submitting="creating"
        :api-error="createError"
        @create="createUser"
        @cancel="closeCreateDialog"
      />
    </Dialog>

    <Dialog
      :open="pendingDeactivation !== null"
      title="Deactivate the account"
      @close="closeDeactivationDialog"
    >
      <p class="text-sm text-text-2">
        {{ pendingDeactivation ? displayName(pendingDeactivation) : 'This user' }} will no longer
        be able to sign in. Their history is retained: their documents and
        analyses remain available.
      </p>

      <InlineNotice
        v-if="deactivationError !== null"
        class="mt-3"
        :message="deactivationError"
      />

      <template #actions>
        <Button
          variant="secondary"
          @click="closeDeactivationDialog"
        >
          Cancel
        </Button>
        <Button
          id="confirm-deactivation"
          variant="danger"
          :disabled="busyUserId !== null"
          @click="confirmDeactivation"
        >
          Deactivate
        </Button>
      </template>
    </Dialog>
  </div>
</template>
