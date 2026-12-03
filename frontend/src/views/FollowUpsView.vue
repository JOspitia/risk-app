<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { apiClient, errorFromResponse } from '@/api/client'
import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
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
  nombre_archivo: string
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
  const grupos = new Map<string, { seguimiento: PentestFollowUp; entries: PentestFollowUp[] }>()
  for (const seguimiento of followUps.value) {
    const grupo = grupos.get(seguimiento.document_id) ?? { seguimiento, entries: [] }
    grupo.entries.push(seguimiento)
    grupos.set(seguimiento.document_id, grupo)
  }
  const query = historySearch.value.trim().toLocaleLowerCase()
  return [...grupos.values()].map((grupo) => ({
    ...grupo,
    entries: grupo.entries.filter((seguimiento) =>
      (!historyEmailStatus.value || seguimiento.email_status === historyEmailStatus.value)
      && (!query || [
        seguimiento.service,
        seguimiento.service_version,
        seguimiento.evaluation_name,
        seguimiento.document_name,
        seguimiento.note,
        ...seguimiento.vulnerabilities.map((vulnerability) =>
          `${vulnerability.key} ${vulnerability.title}`),
      ].some((value) => value?.toLocaleLowerCase().includes(query))),
    ),
  })).filter((grupo) => grupo.entries.length > 0)
})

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
    pentests.value = (response.data?.data?.documents ?? []).map((documento) => ({
      documentId: documento.document_id,
      nombre_archivo: documento.file_name,
      ...(documento.service === undefined ? {} : { service: documento.service }),
      ...(documento.service_version === undefined ? {} : { service_version: documento.service_version }),
      ...(documento.evaluation_name === undefined ? {} : { evaluation_name: documento.evaluation_name }),
      ...(documento.due_date === undefined ? {} : { due_date: documento.due_date }),
    })).filter((documento) => pendingDocuments.has(documento.documentId))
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

function prepareFollowUp(seguimiento: PentestFollowUp): void {
  const nombre = seguimiento.evaluation_name || seguimiento.document_name
  followUpDraft.value = {
    documentId: seguimiento.document_id,
    riskIds: seguimiento.vulnerabilities.map((vulnerability) => vulnerability.risk_id),
    subject: `Follow-up - ${nombre}`,
    note: visibleNote(seguimiento.note),
    recipients: seguimiento.recipients.join(', '),
  }
}

function emailStatusLabel(status: string): string {
  if (status === 'sent') return 'Email sent'
  if (status === 'failed') return 'Email delivery failed'
  return 'Email not sent'
}

function emailActionLabel(seguimiento: PentestFollowUp): string {
  if (seguimiento.email_status === 'sent') return 'Edit and send a new email'
  if (seguimiento.email_status === 'failed') return 'Edit and retry email'
  return 'Edit and send email'
}

function visibleNote(note: string): string {
  return note.replace(
    /\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b/gi,
    'Finding',
  )
}

async function saveFollowUp(enviarCorreo: boolean): Promise<void> {
  const borrador = followUpDraft.value
  if (!borrador) return
  savingFollowUp.value = true
  error.value = ''
  message.value = ''
  try {
    const emailStatus = await addPentestFollowUp(
      borrador.documentId,
      borrador.riskIds,
      borrador.note,
      enviarCorreo
        ? borrador.recipients.split(/[;,\n]/).map((value) => value.trim()).filter(Boolean)
        : [],
    )
    message.value = emailStatus === 'error'
      ? 'Follow-up saved, but email delivery failed. Check the API logs for the SMTP failure category.'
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
                {{ pentest.evaluation_name || pentest.nombre_archivo }}
              </p>
              <p class="text-xs text-text-3">
                {{ pentest.due_date ? `Expires ${pentest.due_date}` : 'No expiration date set' }}
              </p>
            </div>
            <RouterLink
              class="text-enlace underline"
              :to="{ path: '/risks', query: { document_id: pentest.documentId } }"
            >Select vulnerabilities and follow up</RouterLink>
            <button
              class="text-enlace underline"
              type="button"
              @click="loadResponses(pentest.documentId)"
            >
              {{ expandedPentest === pentest.documentId ? 'Hide response PDFs' : 'View response PDFs' }}
            </button>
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
                <button
                  class="text-enlace underline"
                  type="button"
                  @click="openResponse(file.file_path)"
                >
                  {{ file.key }} · {{ file.title }} — {{ file.nombre_archivo }} · {{ new Date(file.creado_en).toLocaleDateString() }}
                </button>
              </li>
            </ul>
          </article>
        </div>
      </section>
    </section>
    <section class="space-y-3">
      <h2 class="text-lg font-semibold text-text">
        Follow-up history
      </h2>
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
            { value: 'failed', text: 'Delivery failed' },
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
      <article
        v-for="grupo in groupedFollowUps"
        :key="grupo.seguimiento.document_id"
        class="space-y-3 border border-border bg-surface p-4"
      >
        <h3 class="font-semibold text-text">
          {{ grupo.seguimiento.service || 'Service not specified' }} · {{ grupo.seguimiento.service_version || 'Version not specified' }}
        </h3>
        <p class="text-sm text-text-2">
          {{ grupo.seguimiento.evaluation_name || grupo.seguimiento.document_name }}
        </p>
        <article
          v-for="seguimiento in grupo.entries"
          :key="seguimiento.id"
          class="grid gap-3 border-t border-border pt-3 md:grid-cols-[minmax(0,1fr)_16rem]"
        >
          <div class="min-w-0 space-y-2">
            <ul class="flex flex-wrap gap-x-4 gap-y-1 text-sm text-text-2">
              <li
                v-for="vulnerability in seguimiento.vulnerabilities"
                :key="vulnerability.risk_id"
              >
                {{ vulnerability.key }} · {{ vulnerability.title }}
              </li>
            </ul>
            <p class="whitespace-pre-wrap break-words text-sm text-text">
              {{ visibleNote(seguimiento.note) }}
            </p>
          </div>
          <div class="flex flex-col items-start gap-2 md:border-l md:border-border md:pl-3">
            <p class="text-xs text-text-3">
              {{ new Date(seguimiento.created_at).toLocaleString('en-US') }}
            </p>
            <p class="text-sm text-text-2">
              {{ emailStatusLabel(seguimiento.email_status) }}
            </p>
            <Button
              variante="secundario"
              :disabled="savingFollowUp"
              @click="prepareFollowUp(seguimiento)"
            >
              {{ emailActionLabel(seguimiento) }}
            </Button>
          </div>
        </article>
      </article>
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
          variante="secundario"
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
          variante="fantasma"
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
