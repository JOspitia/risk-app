<script setup lang="ts">
import { getActivePinia } from 'pinia'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiClient, errorFromResponse } from '@/api/client'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import RiskPortfolioList from '@/components/RiskPortfolioList.vue'
import SavedRiskViews from '@/components/SavedRiskViews.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
import TextAreaField from '@/components/TextAreaField.vue'
import TextField from '@/components/TextField.vue'
import SelectField from '@/components/SelectField.vue'
import { updatePentest, listRisks, addPentestFollowUp } from '@/services/risks'
import type { Risk } from '@/services/risks'
import {
  openRiskResponse,
  listPentestResponseFiles,
  listRiskResponses,
  uploadPentestResponse,
  uploadRiskResponse,
} from '@/services/riskResponses'
import type { RiskResponse } from '@/services/riskResponses'
import type { SavedRiskViewFilters } from '@/services/savedRiskViews'
import { useSessionStore } from '@/stores/session'

type Pentest = {
  documentId: string
  fileName: string
  service?: string | null
  serviceVersion?: string | null
  evaluationName?: string | null
  defaultOwnerName?: string | null
  defaultOwnerEmail?: string | null
  reportDate?: string | null
  dueDate?: string | null
}
type PentestGroup = {
  service: string
  versions: { version: string; reports: Pentest[] }[]
}

/**
 * Editable state of the pentest form.
 *
 * The dates are plain strings: an empty string means "not set", because a
 * form field cannot hold `null`. The payload converts them back to `null`
 * before it reaches the API, so the request keeps its previous shape.
 */
type PentestFormState = {
  service: string
  serviceVersion: string
  evaluationName: string
  defaultOwnerName: string
  defaultOwnerEmail: string
  reportDate: string
  dueDate: string
}

const route = useRoute()
const router = useRouter()
const pentests = ref<Pentest[]>([])
const loading = ref(false)
const error = ref('')
const pentestRisks = ref<Risk[]>([])
const inlineRisks = ref<Record<string, Risk[]>>({})
const loadingInline = ref<Record<string, boolean>>({})
const inlineErrors = ref<Record<string, string>>({})
const vulnerabilitySearch = ref('')
const vulnerabilityStatusFilter = ref('')
const pentestSearch = ref('')
const inlineFindingSearch = ref('')
const inlineFindingStatus = ref('')
const responses = ref<Record<string, RiskResponse[]>>({})
const responsesPentest = ref<RiskResponse[]>([])
const selectedRiskIds = ref<string[]>([])
const filteredVulnerabilities = computed(() => pentestRisks.value.filter(
  matchesFinding(vulnerabilitySearch.value, vulnerabilityStatusFilter.value),
))
const filteredInlineRisks = computed(() => {
  if (!inlineFindingSearch.value.trim() && !inlineFindingStatus.value) return inlineRisks.value
  const matches = matchesFinding(inlineFindingSearch.value, inlineFindingStatus.value)
  return Object.fromEntries(Object.entries(inlineRisks.value).map(([id, risks]) => [id, risks.filter(matches)]))
})
const followUpNote = ref('')
const savingFollowUp = ref(false)
const message = ref('')
const messageTone = ref<'error' | 'success'>('success')
const editingPentest = ref(false)
const savingPentest = ref(false)
const pentestForm = ref<PentestFormState | null>(null)
const followUpDraft = ref<{
  documentId: string
  riskIds: string[]
  subject: string
  note: string
  recipients: string
} | null>(null)
const selectedPentest = computed(() => typeof route.query.document_id === 'string'
  ? pentests.value.find((pentest) => pentest.documentId === route.query.document_id) ?? null
  : null)
const groupedPentests = computed<PentestGroup[]>(() => {
  const services = new Map<string, Map<string, Pentest[]>>()
  const query = pentestSearch.value.trim().toLocaleLowerCase()
  const filteredPentests = pentests.value.filter((pentest) =>
    !query || [pentest.service, pentest.serviceVersion, pentest.evaluationName, pentest.fileName, pentest.defaultOwnerName]
      .some((value) => value?.toLocaleLowerCase().includes(query)),
  )
  for (const pentest of filteredPentests) {
    const service = pentest.service || 'Service not specified'
    const version = pentest.serviceVersion || 'Version not specified'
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

function visibleCode(risk: Risk): string {
  const code = risk.data['code']
  if (typeof code === 'string' && code.trim()) return code
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(risk.key) ? 'Finding' : risk.key
}

const statusLabels = {
  open: 'Open',
  in_remediation: 'In remediation',
  pending_retest: 'Pending retest',
  pending_validation: 'Pending validation',
  accepted: 'Accepted',
  closed: 'Closed',
} satisfies Record<NonNullable<SavedRiskViewFilters['finding_status']>, string>
const findingStatusOptions = (Object.keys(statusLabels) as (keyof typeof statusLabels)[])
  .map((value) => ({ value, text: statusLabels[value] }))

function visibleStatus(status: string): string {
  return findingStatusOptions.find(({ value }) => value === status)?.text ?? status
}

function matchesFinding(search: string, status: string): (risk: Risk) => boolean {
  const query = search.trim().toLocaleLowerCase()
  return (risk) => (!status || risk.status === status)
    && (!query || [visibleCode(risk), risk.title, risk.description ?? '']
      .some((value) => value.toLocaleLowerCase().includes(query)))
}

const groupedFilters = computed<SavedRiskViewFilters>(() => ({
  report_search: pentestSearch.value,
  finding_search: inlineFindingSearch.value,
  finding_status: findingStatusOptions.find(({ value }) => value === inlineFindingStatus.value)?.value ?? null,
}))

function applyGroupedFilters(filters: SavedRiskViewFilters): void {
  pentestSearch.value = filters.report_search
  inlineFindingSearch.value = filters.finding_search
  inlineFindingStatus.value = filters.finding_status ?? ''
}

// The report list remains usable when embedded without the authenticated app
// shell. Personal views are only available with an authenticated scope.
const session = getActivePinia() ? useSessionStore() : null
const accountId = computed(() => session?.session?.user.id)
const organizationId = computed(() => session?.profile?.organization_id)
const savedViewsScope = ref(0)
let savedViewsController = new AbortController()
watch([accountId, organizationId], () => {
  savedViewsController.abort()
  savedViewsController = new AbortController()
  savedViewsScope.value += 1
  applyGroupedFilters({ report_search: '', finding_search: '', finding_status: null })
}, { flush: 'sync' })

/** The findings ordered by their remediation target: overdue first. */
function sortByTargetDate(risks: Risk[]): Risk[] {
  return [...risks].sort((first, second) => {
    if (first.overdue !== second.overdue) return first.overdue ? -1 : 1
    if (!first.target_date && !second.target_date) return 0
    if (!first.target_date) return 1
    if (!second.target_date) return -1
    return first.target_date.localeCompare(second.target_date)
  })
}

/** The remediation target of a finding, as a date and a remaining time. */
function visibleTargetDate(risk: Risk): string {
  if (!risk.target_date) return 'No target date'
  const [year, month, day] = risk.target_date.split('-').map(Number)
  const targetDate = Date.UTC(year ?? 0, (month ?? 1) - 1, day ?? 1)
  const today = new Date()
  const todayUtc = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate())
  const days = Math.round((targetDate - todayUtc) / 86_400_000)
  const dateText = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' })
    .format(new Date(targetDate))
  if (risk.overdue || days < 0) return `Overdue · ${dateText}`
  if (days === 0) return `Due today · ${dateText}`
  return `Due in ${days} days · ${dateText}`
}

/** Loads the findings of a pentest the first time its group is expanded. */
async function loadPentestFindings(documentId: string): Promise<void> {
  if (inlineRisks.value[documentId] || loadingInline.value[documentId]) return
  loadingInline.value[documentId] = true
  delete inlineErrors.value[documentId]
  try {
    const result = await listRisks({ documentId, size: 100 })
    inlineRisks.value[documentId] = sortByTargetDate(result.items)
  } catch (failure) {
    inlineErrors.value[documentId] = failure instanceof Error
      ? failure.message
      : 'Could not load pentest vulnerabilities.'
  } finally {
    loadingInline.value[documentId] = false
  }
}

function onTogglePentest(event: Event, documentId: string): void {
  if ((event.currentTarget as HTMLDetailsElement).open) void loadPentestFindings(documentId)
}

onMounted(async () => {
  loading.value = true
  try {
    const response = await apiClient.GET('/api/v1/documents', { params: { query: { page: 1, size: 100 } } })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    pentests.value = (response.data?.data?.documents ?? []).map((document) => ({
      documentId: document.document_id,
      ...(document.service !== undefined ? { service: document.service } : {}),
      fileName: document.file_name,
      ...(document.service_version !== undefined ? { serviceVersion: document.service_version } : {}),
      ...(document.evaluation_name !== undefined ? { evaluationName: document.evaluation_name } : {}),
      ...(document.default_owner_name !== undefined ? { defaultOwnerName: document.default_owner_name } : {}),
      ...(document.default_owner_email !== undefined ? { defaultOwnerEmail: document.default_owner_email } : {}),
      ...(document.report_date !== undefined ? { reportDate: document.report_date } : {}),
      ...(document.due_date !== undefined ? { dueDate: document.due_date } : {}),
    }))
    const documentId = route.query.document_id
    if (typeof documentId === 'string') {
      await loadPentestRisks(documentId)
    }
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load pentests.'
  } finally {
    loading.value = false
  }
})

watch(() => route.query.document_id, (documentId) => {
  if (typeof documentId === 'string') void loadPentestRisks(documentId)
})

function openPentest(documentId: string): void {
  void router.push({ query: { document_id: documentId } })
  void loadPentestRisks(documentId)
}

function startPentestEdit(): void {
  const pentest = selectedPentest.value
  if (!pentest) return
  pentestForm.value = {
    service: pentest.service ?? '',
    serviceVersion: pentest.serviceVersion ?? '',
    evaluationName: pentest.evaluationName ?? '',
    defaultOwnerName: pentest.defaultOwnerName ?? '',
    defaultOwnerEmail: pentest.defaultOwnerEmail ?? '',
    reportDate: pentest.reportDate ?? '',
    dueDate: pentest.dueDate ?? '',
  }
  editingPentest.value = true
  error.value = ''
}

async function savePentest(): Promise<void> {
  const pentest = selectedPentest.value
  const form = pentestForm.value
  if (!pentest || !form) return
  savingPentest.value = true
  error.value = ''
  message.value = ''
  try {
    const updatedPentest = await updatePentest(pentest.documentId, {
      ...form,
      reportDate: form.reportDate === '' ? null : form.reportDate,
      dueDate: form.dueDate === '' ? null : form.dueDate,
    })
    if (updatedPentest) {
      pentests.value = pentests.value.map((row) => row.documentId === updatedPentest.documentId
        ? { ...row, ...updatedPentest }
        : row)
    }
    editingPentest.value = false
    pentestForm.value = null
    message.value = 'Pentest details updated. Existing vulnerability owners were not changed.'
    messageTone.value = 'success'
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not update pentest details.'
  } finally {
    savingPentest.value = false
  }
}

async function loadPentestRisks(documentId: string): Promise<void> {
  try {
    const result = await listRisks({ documentId, size: 100 })
    pentestRisks.value = result.items
    const [pentestFiles, vulnerabilityFiles] = await Promise.all([
      listPentestResponseFiles(documentId),
      Promise.all(result.items.map(async (risk) => [
        risk.id,
        await listRiskResponses(risk.id),
      ] as const)),
    ])
    responsesPentest.value = pentestFiles
    responses.value = Object.fromEntries(vulnerabilityFiles)
    selectedRiskIds.value = []
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load pentest findings.'
  }
}

async function uploadPentestResponsePdf(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  const documentId = selectedPentest.value?.documentId
  if (!file || !documentId) return
  try {
    await uploadPentestResponse(documentId, file)
    responsesPentest.value = await listPentestResponseFiles(documentId)
    message.value = 'Pentest response PDF uploaded privately.'
    messageTone.value = 'success'
  } catch (errorValue) {
    error.value = errorValue instanceof Error ? errorValue.message : 'Could not upload the pentest response PDF.'
  } finally {
    input.value = ''
  }
}

async function uploadRiskResponsePdf(riskId: string, event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    await uploadRiskResponse(riskId, file)
    responses.value[riskId] = await listRiskResponses(riskId)
    message.value = 'Response PDF uploaded privately.'
  } catch (errorValue) {
    error.value = errorValue instanceof Error ? errorValue.message : 'Could not upload the response PDF.'
  } finally {
    input.value = ''
  }
}

async function openResponsePdf(storagePath: string): Promise<void> {
  try {
    const url = await openRiskResponse(storagePath)
    window.open(url, '_blank', 'noopener,noreferrer')
  } catch (errorValue) {
    error.value = errorValue instanceof Error ? errorValue.message : 'Could not open the response PDF.'
  }
}

function openFollowUpDraft(): void {
  const pentest = selectedPentest.value
  const selected = pentestRisks.value.filter((risk) =>
    selectedRiskIds.value.includes(risk.id),
  )
  if (!pentest || selected.length === 0) return
  const name = pentest.evaluationName || pentest.fileName
  const vulnerabilities = selected
    .map((risk) => `- ${visibleCode(risk)} · ${risk.title}`)
    .join('\n')
  followUpDraft.value = {
    documentId: pentest.documentId,
    riskIds: selected.map((risk) => risk.id),
    subject: `Follow-up - ${name}`,
    note: [
      `Follow-up - ${name}`,
      `Pentest: ${name}`,
      `Service: ${pentest.service || 'Service not specified'}`,
      `Service version: ${pentest.serviceVersion || 'Version not specified'}`,
      `Owner: ${pentest.defaultOwnerName || 'Unassigned'}`,
      '',
      'Selected vulnerabilities:',
      vulnerabilities,
      '',
      followUpNote.value.trim(),
    ].join('\n'),
    recipients: pentest.defaultOwnerEmail || '',
  }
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
    message.value = emailStatus === 'error'
      ? 'The follow-up was saved, but the email could not be sent. It can be retried from the follow-up history.'
      : emailStatus === 'sent'
        ? 'Follow-up saved and email sent.'
        : 'Follow-up saved.'
    messageTone.value = emailStatus === 'error' ? 'error' : 'success'
    followUpNote.value = ''
    followUpDraft.value = null
    selectedRiskIds.value = []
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
        Pentests
      </h1>
      <p class="mt-1 text-sm text-text-3">
        Browse reports by service and version, then manage their findings.
      </p>
    </header>
    <VulnerabilityNavigation />
    <SavedRiskViews
      v-if="typeof route.query.document_id !== 'string' && accountId && organizationId"
      :key="savedViewsScope"
      :filters="groupedFilters"
      :scope-signal="savedViewsController.signal"
      @apply="applyGroupedFilters"
    />
    <InlineNotice
      v-if="error"
      :message="error"
      tone="error"
    />
    <Loading v-else-if="loading" />
    <template v-else-if="selectedPentest">
      <div class="flex items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <h2 class="text-lg font-semibold text-text">
            {{ selectedPentest.service }} · Version {{ selectedPentest.serviceVersion }}
          </h2>
          <p class="text-sm text-text-3">
            {{ selectedPentest.evaluationName }} · Owner: {{ selectedPentest.defaultOwnerName }}
          </p>
        </div>
        <div class="flex justify-end gap-2">
          <Button
            variant="secondary"
            @click="startPentestEdit"
          >
            Edit pentest details
          </Button>
          <Button
            variant="secondary"
            @click="router.replace({ query: {} })"
          >
            All pentests
          </Button>
        </div>
      </div>
      <form
        v-if="editingPentest && pentestForm"
        class="space-y-4 border border-border bg-surface p-4"
        @submit.prevent="savePentest"
      >
        <div class="grid gap-3 md:grid-cols-2">
          <TextField
            v-model="pentestForm.service"
            label="Service"
            required
          />
          <TextField
            v-model="pentestForm.serviceVersion"
            label="Service version"
            required
          />
          <TextField
            v-model="pentestForm.evaluationName"
            label="Report name"
            required
          />
          <TextField
            v-model="pentestForm.defaultOwnerName"
            label="Owner name"
            required
          />
          <TextField
            v-model="pentestForm.defaultOwnerEmail"
            label="Owner email"
            type="email"
            required
          />
          <TextField
            v-model="pentestForm.reportDate"
            label="Report date"
            type="date"
          />
          <TextField
            v-model="pentestForm.dueDate"
            label="Expiration date"
            type="date"
          />
        </div>
        <p class="text-xs text-text-3">
          Changing the pentest owner does not reassign owners already set on individual vulnerabilities.
        </p>
        <div class="flex justify-end gap-2">
          <Button
            type="submit"
            :disabled="savingPentest"
          >
            {{ savingPentest ? 'Saving…' : 'Save pentest' }}
          </Button>
          <Button
            variant="secondary"
            :disabled="savingPentest"
            @click="editingPentest = false; pentestForm = null"
          >
            Cancel
          </Button>
        </div>
      </form>
      <InlineNotice
        v-if="message"
        :message="message"
        :tone="messageTone"
      />
      <section class="space-y-3 border-b border-border pb-4">
        <h3 class="font-semibold text-text">
          Pentest response PDFs
        </h3>
        <p class="text-sm text-text-3">
          Attach a response to this pentest, or attach it to an individual vulnerability below.
        </p>
        <ul
          v-if="responsesPentest.length"
          class="space-y-1 text-sm"
        >
          <li
            v-for="response in responsesPentest"
            :key="response.id"
          >
            <Button
              variant="ghost"
              @click="openResponsePdf(response.file_path)"
            >
              {{ response.file_name }} · {{ new Date(response.created_at).toLocaleDateString() }}
            </Button>
          </li>
        </ul>
        <p
          v-else
          class="text-sm text-text-3"
        >
          No response PDFs are attached to this pentest.
        </p>
        <div class="flex flex-wrap items-center gap-2 text-xs">
          <label
            for="response-pdf-pentest"
            class="inline-flex h-8 cursor-pointer items-center border border-control-border bg-surface-2 px-3 text-text hover:bg-surface-3 focus-within:outline-2 focus-within:outline-primary"
          >
            Choose pentest response PDF
          </label>
          <input
            id="response-pdf-pentest"
            class="sr-only"
            type="file"
            accept="application/pdf,.pdf"
            @change="uploadPentestResponsePdf"
          >
          <span class="text-text-3">PDF only</span>
        </div>
      </section>
      <section class="space-y-3 border-b border-border pb-4">
        <h3 class="font-semibold text-text">
          Record a pentest follow-up
        </h3>
        <p class="text-sm text-text-3">
          Select one or more vulnerabilities. Follow-ups are dated history and can be repeated without a schedule.
        </p>
        <div class="grid gap-3 sm:grid-cols-[minmax(0,1fr)_14rem]">
          <TextField
            v-model="vulnerabilitySearch"
            label="Find a vulnerability"
            placeholder="Search by title or finding ID"
          />
          <SelectField
            v-model="vulnerabilityStatusFilter"
            label="Filter by status"
            :options="findingStatusOptions"
            placeholder="All statuses"
          />
        </div>
        <div class="max-h-72 space-y-2 overflow-auto border border-border p-3">
          <article
            v-for="risk in filteredVulnerabilities"
            :key="risk.id"
            class="space-y-2 border-b border-border py-2 text-sm"
          >
            <label class="flex items-start gap-2">
              <input
                v-model="selectedRiskIds"
                type="checkbox"
                :value="risk.id"
              >
              <span>{{ visibleCode(risk) }} · {{ risk.title }}</span>
            </label>
            <ul
              v-if="responses[risk.id]?.length"
              class="ml-6 space-y-1 text-xs"
            >
              <li
                v-for="response in responses[risk.id]"
                :key="response.id"
              >
                <Button
                  variant="ghost"
                  @click="openResponsePdf(response.file_path)"
                >
                  {{ response.file_name }} · {{ new Date(response.created_at).toLocaleDateString() }}
                </Button>
              </li>
            </ul>
            <div class="ml-6 flex flex-wrap items-center gap-2 text-xs">
              <label
                :for="`response-pdf-${risk.id}`"
                class="inline-flex h-8 cursor-pointer items-center border border-control-border bg-surface-2 px-3 text-text hover:bg-surface-3 focus-within:outline-2 focus-within:outline-primary"
              >
                Choose response PDF
              </label>
              <input
                :id="`response-pdf-${risk.id}`"
                class="sr-only"
                type="file"
                accept="application/pdf,.pdf"
                @change="uploadRiskResponsePdf(risk.id, $event)"
              >
              <span class="text-text-3">PDF only</span>
            </div>
          </article>
          <p
            v-if="filteredVulnerabilities.length === 0"
            class="text-sm text-text-3"
          >
            {{ pentestRisks.length === 0 ? 'No findings available for this report.' : 'No vulnerabilities match this search.' }}
          </p>
        </div>
        <TextAreaField
          v-model="followUpNote"
          label="Additional follow-up details"
          :rows="3"
        />
        <p class="text-sm text-text-3">
          Save follow-up opens an editable email template. The record is saved after you choose whether to send it.
        </p>
        <div class="flex justify-end">
          <Button
            :disabled="savingFollowUp || selectedRiskIds.length === 0"
            @click="openFollowUpDraft"
          >
            Save follow-up
          </Button>
        </div>
      </section>
      <section
        v-if="followUpDraft"
        class="space-y-3 border border-border bg-surface p-4"
        aria-labelledby="follow-up-draft-title"
      >
        <h3
          id="follow-up-draft-title"
          class="font-semibold text-text"
        >
          Review and edit the follow-up
        </h3>
        <p class="text-sm text-text-3">
          This exact message will be saved. Choose whether to send it by email.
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
        <div class="flex flex-wrap justify-end gap-2">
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
      <RiskPortfolioList mode="all" />
    </template>
    <div
      v-else
      class="space-y-4"
    >
      <p
        v-if="pentests.length === 0"
        class="text-sm text-text-3"
      >
        No pentests have been uploaded yet.
      </p>
      <div
        v-if="pentests.length > 0 || (accountId && organizationId)"
        class="grid gap-3 md:grid-cols-3"
      >
        <TextField
          id="report-search"
          v-model="pentestSearch"
          label="Filter pentests"
          placeholder="Search by service, version, report, or owner"
        />
        <TextField
          id="finding-search"
          v-model="inlineFindingSearch"
          label="Find a vulnerability"
          placeholder="Search by title or finding ID"
        />
        <SelectField
          id="finding-status"
          v-model="inlineFindingStatus"
          label="Filter by status"
          :options="findingStatusOptions"
          placeholder="All statuses"
        />
      </div>
      <p
        v-if="pentests.length > 0 && groupedPentests.length === 0"
        class="text-sm text-text-3"
      >
        No pentests match this search.
      </p>
      <section
        v-for="service in groupedPentests"
        :key="service.service"
        class="space-y-3"
      >
        <h2 class="text-lg font-semibold text-text">
          {{ service.service }}
        </h2>
        <section
          v-for="version in service.versions"
          :key="version.version"
          class="space-y-2 border-l-2 border-border pl-4"
        >
          <h3 class="text-sm font-medium text-text-2">
            Version {{ version.version }}
          </h3>
          <article
            v-for="pentest in version.reports"
            :key="pentest.documentId"
            class="border border-border bg-surface p-4"
          >
            <div class="flex flex-wrap items-start justify-between gap-3">
              <details
                class="min-w-0 flex-1"
                @toggle="onTogglePentest($event, pentest.documentId)"
              >
                <summary class="cursor-pointer">
                  <span class="font-semibold text-text">
                    {{ pentest.evaluationName || pentest.fileName }}
                  </span>
                  <span class="mt-1 block text-xs text-text-3">
                    {{ pentest.reportDate || 'Report date not set' }} · Owner: {{ pentest.defaultOwnerName || 'Unassigned' }}
                  </span>
                </summary>
                <div class="mt-3 border-t border-border pt-3">
                  <Loading v-if="loadingInline[pentest.documentId]" />
                  <p
                    v-else-if="inlineErrors[pentest.documentId]"
                    class="text-sm text-error-text"
                    role="alert"
                  >
                    {{ inlineErrors[pentest.documentId] }}
                  </p>
                  <p
                    v-else-if="inlineRisks[pentest.documentId]?.length === 0"
                    class="text-sm text-text-3"
                  >
                    No vulnerabilities are available for this pentest.
                  </p>
                  <p
                    v-else-if="filteredInlineRisks[pentest.documentId]?.length === 0"
                    class="text-sm text-text-3"
                  >
                    No vulnerabilities match these filters.
                  </p>
                  <ul
                    v-else-if="filteredInlineRisks[pentest.documentId]"
                    class="divide-y divide-border"
                    aria-label="Vulnerabilities ordered by target date"
                  >
                    <li
                      v-for="risk in filteredInlineRisks[pentest.documentId]"
                      :key="risk.id"
                      class="border-l-2 py-2 pl-3"
                      :class="risk.overdue ? 'border-error' : 'border-border'"
                    >
                      <RouterLink
                        :to="{ path: '/risks', query: { document_id: pentest.documentId, risk_id: risk.id } }"
                        class="text-sm font-medium text-link hover:underline"
                      >
                        {{ visibleCode(risk) }} · {{ risk.title }}
                      </RouterLink>
                      <p class="mt-1 text-xs text-text-3">
                        {{ visibleStatus(risk.status) }} · {{ risk.assignee || 'Unassigned' }}
                        <span aria-hidden="true"> · </span>
                        <span :class="risk.overdue ? 'font-semibold text-error-text' : ''">
                          {{ visibleTargetDate(risk) }}
                        </span>
                      </p>
                    </li>
                  </ul>
                </div>
              </details>
              <Button
                variant="secondary"
                @click="openPentest(pentest.documentId)"
              >
                View findings / follow up
              </Button>
            </div>
          </article>
        </section>
      </section>
    </div>
  </div>
</template>
