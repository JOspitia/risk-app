<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { apiClient, errorFromResponse } from '@/api/client'
import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import SelectField from '@/components/SelectField.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import TextAreaField from '@/components/TextAreaField.vue'
import TextField from '@/components/TextField.vue'
import RiskPortfolioList from '@/components/RiskPortfolioList.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
import {
  listFollowUpRisks,
  listPentestFollowUps,
  addPentestFollowUp,
} from '@/services/risks'
import type { PentestFollowUp } from '@/services/risks'
import { openRiskResponse, listPentestResponses } from '@/services/riskResponses'
import type { PentestResponse } from '@/services/riskResponses'

type Pentest = {
  documentId: string
  fileName: string
  service?: string | null
  service_version?: string | null
  evaluation_name?: string | null
  due_date?: string | null
}

type PentestGroup = { service: string; versions: { version: string; reports: Pentest[] }[] }

const pentests = ref<Pentest[]>([])
const loading = ref(true)
const error = ref('')
const followUps = ref<PentestFollowUp[]>([])
const responsesByPentest = ref<Record<string, PentestResponse[]>>({})
const expandedPentest = ref<string | null>(null)
const historySearch = ref('')
const historyEmailStatus = ref('')
const followUpDraft = ref<{
  documentId: string
  riskIds: string[]
  subject: string
  note: string
  recipients: string
} | null>(null)
const savingFollowUp = ref(false)
const message = ref('')
const messageTone = ref<'error' | 'success'>('success')
const groupedPentests = computed<PentestGroup[]>(() => {
  const services = new Map<string, Map<string, Pentest[]>>()
  for (const pentest of pentests.value) {
    const service = pentest.service || 'Service not specified'
    const version = pentest.service_version || 'Version not specified'
    const versions = services.get(service) ?? new Map<string, Pentest[]>()
    const reports = versions.get(version) ?? []
    reports.push(pentest)
    versions.set(version, reports)
    services.set(service, versions)
  }
  return [...services.entries()].map(([service, versions]) => ({
    service,
    versions: [...versions.entries()].map(([version, reports]) => ({ version, reports })),
  }))
})

const groupedFollowUps = computed(() => {
  const groups = new Map<string, { followUp: PentestFollowUp; entries: PentestFollowUp[] }>()
  for (const followUp of followUps.value) {
    const group = groups.get(followUp.document_id) ?? { followUp, entries: [] }
    group.entries.push(followUp)
    groups.set(followUp.document_id, group)
  }
  const query = historySearch.value.trim().toLocaleLowerCase()
  return [...groups.values()].map((group) => ({
    ...group,
    entries: group.entries.filter((followUp) =>
      (!historyEmailStatus.value || followUp.email_status === historyEmailStatus.value)
      && (!query || [
        followUp.service,
        followUp.service_version,
        followUp.evaluation_name,
        followUp.document_name,
        followUp.note,
        ...followUp.vulnerabilities.map((vulnerability) =>
          `${vulnerability.key} ${vulnerability.title}`),
      ].some((value) => value?.toLocaleLowerCase().includes(query))),
    ),
  })).filter((group) => group.entries.length > 0)
})

/** How many entries the current filters leave visible. */
const visibleFollowUpCount = computed(() =>
  groupedFollowUps.value.reduce((total, group) => total + group.entries.length, 0),
)

/** Whether a search term or an email status narrows the history. */
const historyFiltersActive = computed(() =>
  Boolean(historySearch.value.trim() || historyEmailStatus.value),
)

onMounted(async () => {
  try {
    const response = await apiClient.GET('/api/v1/documents', {
      params: { query: { page: 1, size: 100 } },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    const pendingItems = await listFollowUpRisks()
    const pendingDocuments = new Set(pendingItems.map((risk) => risk.document_id))
    pentests.value = (response.data?.data?.documents ?? []).map((document) => ({
      documentId: document.document_id,
      fileName: document.file_name,
      ...(document.service === undefined ? {} : { service: document.service }),
      ...(document.service_version === undefined ? {} : { service_version: document.service_version }),
      ...(document.evaluation_name === undefined ? {} : { evaluation_name: document.evaluation_name }),
      ...(document.due_date === undefined ? {} : { due_date: document.due_date }),
    })).filter((document) => pendingDocuments.has(document.documentId))
    followUps.value = await listPentestFollowUps()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load pentests.'
  } finally {
    loading.value = false
  }
})

async function loadResponses(documentId: string): Promise<void> {
  if (expandedPentest.value === documentId) {
    expandedPentest.value = null
    return
  }
  expandedPentest.value = documentId
  try {
    responsesByPentest.value[documentId] = await listPentestResponses(documentId)
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load response PDFs.'
  }
}

async function openResponse(path: string): Promise<void> {
  try {
    const url = await openRiskResponse(path)
    window.open(url, '_blank', 'noopener,noreferrer')
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not open the response PDF.'
  }
}

function prepareFollowUp(followUp: PentestFollowUp): void {
  const name = followUp.evaluation_name || followUp.document_name
  followUpDraft.value = {
    documentId: followUp.document_id,
    riskIds: followUp.vulnerabilities.map((vulnerability) => vulnerability.risk_id),
    subject: `Follow-up - ${name}`,
    note: visibleNote(followUp.note),
    recipients: followUp.recipients.join(', '),
  }
}

function emailStatusLabel(status: string): string {
  if (status === 'sent') return 'Email sent'
  if (status === 'error') return 'Email delivery failed'
  return 'Email not sent'
}

function emailStatusTone(status: string): 'success' | 'error' | 'neutral' {
  if (status === 'sent') return 'success'
  if (status === 'error') return 'error'
  return 'neutral'
}

function emailActionLabel(followUp: PentestFollowUp): string {
  if (followUp.email_status === 'sent') return 'Edit and send a new email'
  if (followUp.email_status === 'error') return 'Edit and retry email'
  return 'Edit and send email'
}

function visibleNote(note: string): string {
  return note.replace(
    /\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b/gi,
    'Finding',
  )
}

async function saveFollowUp(sendEmail: boolean): Promise<void> {
  const draft = followUpDraft.value
  if (!draft) return
  savingFollowUp.value = true
  error.value = ''
  message.value = ''
  try {
    const emailStatus = await addPentestFollowUp(
      draft.documentId,
      draft.riskIds,
      draft.note,
      sendEmail
        ? draft.recipients.split(/[;,\n]/).map((value) => value.trim()).filter(Boolean)
        : [],
    )
    // The message states what happened and what the person can do next; it never
    // asks the reader to inspect the server (ADR-79).
    message.value = emailStatus === 'error'
      ? 'Follow-up saved, but the email could not be sent. It can be retried from the follow-up history.'
      : emailStatus === 'sent'
        ? 'Follow-up saved and email sent.'
        : 'Follow-up saved without sending an email.'
    messageTone.value = emailStatus === 'error' ? 'error' : 'success'
    followUpDraft.value = null
    followUps.value = await listPentestFollowUps()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not save the follow-up.'
  } finally {
    savingFollowUp.value = false
  }
}
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-border pb-4">
      <h1 class="text-xl font-semibold text-text">
        Pending follow-ups
      </h1>
      <p class="mt-1 text-sm text-text-3">
        Review pentests and record follow-ups for one or more vulnerabilities.
      </p>
    </header>
    <VulnerabilityNavigation />
    <InlineNotice
      v-if="error"
      :message="error"
      tone="error"
    />
    <InlineNotice
      v-if="message"
      :message="message"
      :tone="messageTone"
    />
    <Loading v-else-if="loading" />
    <section
      v-else
      class="space-y-3"
    >
      <h2 class="text-lg font-semibold text-text">
        Pentests
      </h2>
      <p
        v-if="pentests.length === 0"
        class="text-sm text-text-3"
      >
        No pentests have been uploaded yet.
      </p>
      <section
        v-for="service in groupedPentests"
        :key="service.service"
        class="space-y-3"
      >
        <h3 class="font-semibold text-text">
          {{ service.service }}
        </h3>
        <div
          v-for="version in service.versions"
          :key="version.version"
          class="space-y-2 border-l-2 border-border pl-4"
        >
          <h4 class="text-sm font-medium text-text-2">
            Version {{ version.version }}
          </h4>
          <article
            v-for="pentest in version.reports"
            :key="pentest.documentId"
            class="flex flex-wrap items-center justify-between gap-3 border border-border bg-surface p-4"
          >
            <div>
              <p class="font-semibold text-text">
                {{ pentest.evaluation_name || pentest.fileName }}
              </p>
              <p class="text-xs text-text-3">
                {{ pentest.due_date ? `Expires ${pentest.due_date}` : 'No expiration date set' }}
              </p>
            </div>
            <div class="flex flex-wrap justify-end gap-2">
              <RouterLink
                class="text-link underline"
                :to="{ path: '/risks', query: { document_id: pentest.documentId } }"
              >Select vulnerabilities and follow up</RouterLink>
              <Button
                variant="ghost"
                @click="loadResponses(pentest.documentId)"
              >
                {{ expandedPentest === pentest.documentId ? 'Hide response PDFs' : 'View response PDFs' }}
              </Button>
            </div>
            <ul
              v-if="expandedPentest === pentest.documentId"
              class="w-full space-y-1 text-sm"
            >
              <li
                v-if="(responsesByPentest[pentest.documentId] ?? []).length === 0"
                class="text-text-3"
              >
                No response PDFs have been uploaded for this pentest.
              </li>
              <li
                v-for="file in responsesByPentest[pentest.documentId]"
                :key="file.id"
              >
                <Button
                  variant="ghost"
                  @click="openResponse(file.file_path)"
                >
                  {{ file.key }} · {{ file.title }} — {{ file.file_name }} · {{ new Date(file.created_at).toLocaleDateString() }}
                </Button>
              </li>
            </ul>
          </article>
        </div>
      </section>
    </section>
    <section class="space-y-3 border-t border-border pt-4">
      <h2 class="text-lg font-semibold text-text">
        Follow-up history ({{ historyFiltersActive
          ? `${visibleFollowUpCount} of ${followUps.length}`
          : followUps.length }})
      </h2>
      <section class="space-y-3 pt-2">
        <div class="grid gap-3 md:grid-cols-[minmax(0,1fr)_14rem]">
          <TextField
            v-model="historySearch"
            label="Search follow-up history"
            placeholder="Report, vulnerability, or note"
          />
          <SelectField
            v-model="historyEmailStatus"
            label="Email status"
            :options="[
              { value: 'sent', text: 'Email sent' },
              { value: 'error', text: 'Delivery failed' },
              { value: 'not_requested', text: 'Not sent' },
            ]"
            placeholder="All email statuses"
          />
        </div>
        <p
          v-if="groupedFollowUps.length === 0"
          class="text-sm text-text-3"
        >
          {{ followUps.length === 0 ? 'No follow-ups have been recorded yet.' : 'No follow-ups match these filters.' }}
        </p>
        <section
          v-for="group in groupedFollowUps"
          :key="group.followUp.document_id"
          class="space-y-2"
          :aria-label="`Follow-up history for ${group.followUp.service || 'service not specified'}`"
        >
          <header class="border-b border-border pb-2">
            <h3 class="font-semibold text-text">
              {{ group.followUp.service || 'Service not specified' }} · {{ group.followUp.service_version || 'Version not specified' }}
            </h3>
            <p class="mt-1 text-sm text-text-3">
              {{ group.followUp.evaluation_name || group.followUp.document_name }}
            </p>
          </header>
          <ol class="relative space-y-0 pl-5 before:absolute before:bottom-3 before:left-[7px] before:top-3 before:w-px before:bg-border">
            <li
              v-for="followUp in group.entries"
              :key="followUp.id"
              class="relative border-b border-border py-3 first:pt-1 last:border-b-0 last:pb-1"
            >
              <svg
                class="absolute -left-[19px] top-4 h-2 w-2 text-primary"
                viewBox="0 0 8 8"
                fill="none"
                stroke="currentColor"
                stroke-width="1"
                aria-hidden="true"
              >
                <circle
                  cx="4"
                  cy="4"
                  r="3.5"
                />
              </svg>
              <article class="border border-border bg-surface-2 p-3">
                <header class="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-2">
                  <div>
                    <h4 class="text-sm font-semibold text-text">
                      Follow-up
                    </h4>
                    <time
                      class="mt-1 block text-xs text-text-3"
                      :datetime="followUp.created_at"
                      :title="followUp.created_at"
                    >
                      {{ new Date(followUp.created_at).toLocaleString('en-US') }}
                    </time>
                  </div>
                  <StatusBadge
                    :text="emailStatusLabel(followUp.email_status)"
                    :tone="emailStatusTone(followUp.email_status)"
                  />
                </header>
                <div class="grid gap-3 pt-3 md:grid-cols-[minmax(0,1fr)_auto]">
                  <div class="min-w-0 space-y-3">
                    <section aria-label="Selected vulnerabilities">
                      <h5 class="text-xs font-semibold uppercase tracking-wide text-text-3">
                        Selected vulnerabilities ({{ followUp.vulnerabilities.length }})
                      </h5>
                      <ul class="mt-1 space-y-1">
                        <li
                          v-for="vulnerability in followUp.vulnerabilities"
                          :key="vulnerability.risk_id"
                          class="flex flex-wrap items-baseline gap-x-2 text-sm"
                        >
                          <span class="font-mono text-xs text-primary-text">{{ vulnerability.key }}</span>
                          <span class="text-text">{{ vulnerability.title }}</span>
                        </li>
                      </ul>
                    </section>
                    <section aria-label="Follow-up note">
                      <h5 class="text-xs font-semibold uppercase tracking-wide text-text-3">
                        Follow-up note
                      </h5>
                      <blockquote class="mt-1 whitespace-pre-wrap break-words border-l-2 border-border bg-background px-3 py-2 text-sm text-text-2">
                        {{ visibleNote(followUp.note) }}
                      </blockquote>
                    </section>
                  </div>
                  <div class="flex items-start md:border-l md:border-border md:pl-3">
                    <Button
                      variant="secondary"
                      :disabled="savingFollowUp"
                      @click="prepareFollowUp(followUp)"
                    >
                      {{ emailActionLabel(followUp) }}
                    </Button>
                  </div>
                </div>
              </article>
            </li>
          </ol>
        </section>
      </section>
    </section>
    <section
      v-if="followUpDraft"
      class="space-y-3 border border-border bg-surface p-4"
      aria-labelledby="history-follow-up-draft-title"
    >
      <h2
        id="history-follow-up-draft-title"
        class="font-semibold text-text"
      >
        Review and edit the follow-up
      </h2>
      <p class="text-sm text-text-3">
        The original entry stays unchanged. Saving your edits creates a new follow-up; if the original email was sent, you can send this new version too.
      </p>
      <p class="text-sm font-medium text-text-2">
        {{ followUpDraft.subject }}
      </p>
      <TextAreaField
        v-model="followUpDraft.note"
        label="Follow-up email and saved note"
        :rows="12"
      />
      <TextField
        v-model="followUpDraft.recipients"
        label="Email recipients"
        help="Separate multiple addresses with commas or semicolons."
      />
      <div class="flex flex-wrap gap-2">
        <Button
          variant="secondary"
          :disabled="savingFollowUp || !followUpDraft.note.trim()"
          @click="saveFollowUp(false)"
        >
          Save without sending
        </Button>
        <Button
          :disabled="savingFollowUp || !followUpDraft.note.trim() || !followUpDraft.recipients.trim()"
          @click="saveFollowUp(true)"
        >
          Save and send email
        </Button>
        <Button
          variant="ghost"
          :disabled="savingFollowUp"
          @click="followUpDraft = null"
        >
          Cancel
        </Button>
      </div>
    </section>
    <section class="space-y-3">
      <h2 class="text-lg font-semibold text-text">
        Pending vulnerabilities
      </h2>
      <RiskPortfolioList mode="follow-ups" />
    </section>
  </div>
</template>
