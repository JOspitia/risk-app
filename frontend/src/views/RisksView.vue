<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiClient, errorFromResponse } from '@/api/client'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import RiskPortfolioList from '@/components/RiskPortfolioList.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
import TextAreaField from '@/components/TextAreaField.vue'
import TextField from '@/components/TextField.vue'
import SelectField from '@/components/SelectField.vue'
import { updatePentest, listRisks, addPentestFollowUp } from '@/services/risks'
import type { PentestData, Risk } from '@/services/risks'
import {
  openRiskResponse,
  listPentestResponseFiles,
  listRiskResponses,
  uploadPentestResponse,
  uploadRiskResponse,
} from '@/services/riskResponses'
import type { RiskResponse } from '@/services/riskResponses'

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
type GrupoPentests = {
  service: string
  versiones: { version: string; reportes: Pentest[] }[]
}

const route = useRoute()
const router = useRouter()
const pentests = ref<Pentest[]>([])
const loading = ref(false)
const error = ref('')
const pentestRisks = ref<Risk[]>([])
const expandedFindings = ref<Record<string, Risk[]>>({})
const loadingFindingsId = ref<string | null>(null)
const vulnerabilitySearch = ref('')
const vulnerabilityStatusFilter = ref('')
const pentestSearch = ref('')
const responses = ref<Record<string, RiskResponse[]>>({})
const responsesPentest = ref<RiskResponse[]>([])
const selectedRiskIds = ref<string[]>([])
const filteredVulnerabilities = computed(() => {
  const query = vulnerabilitySearch.value.trim().toLocaleLowerCase()
  return pentestRisks.value.filter((risk) =>
    (!vulnerabilityStatusFilter.value || risk.status === vulnerabilityStatusFilter.value)
    && (!query || [visibleCode(risk), risk.title, risk.description ?? '']
      .some((value) => value.toLocaleLowerCase().includes(query))),
  )
})
const followUpNote = ref('')
const savingFollowUp = ref(false)
const message = ref('')
const tonoMensaje = ref<'error' | 'success'>('success')
const editingPentest = ref(false)
const savingPentest = ref(false)
const pentestForm = ref<PentestData | null>(null)
const borradorSeguimiento = ref<{
  documentId: string
  riskIds: string[]
  asunto: string
  nota: string
  recipients: string
} | null>(null)
const selectedPentest = computed(() => typeof route.query.document_id === 'string'
  ? pentests.value.find((pentest) => pentest.documentId === route.query.document_id) ?? null
  : null)
const groupedPentests = computed<GrupoPentests[]>(() => {
  const services = new Map<string, Map<string, Pentest[]>>()
  const query = pentestSearch.value.trim().toLocaleLowerCase()
  const filteredPentests = pentests.value.filter((pentest) =>
    !query || [pentest.service, pentest.serviceVersion, pentest.evaluationName, pentest.fileName, pentest.defaultOwnerName]
      .some((value) => value?.toLocaleLowerCase().includes(query)),
  )
  for (const pentest of filteredPentests) {
    const service = pentest.service || 'Service not specified'
    const version = pentest.serviceVersion || 'Version not specified'
    const versiones = services.get(service) ?? new Map<string, Pentest[]>()
    const reportes = versiones.get(version) ?? []
    reportes.push(pentest)
    versiones.set(version, reportes)
    services.set(service, versiones)
  }
  return [...services.entries()].map(([service, versiones]) => ({
    service,
    versiones: [...versiones.entries()].map(([version, reportes]) => ({ version, reportes })),
  }))
})

function visibleCode(risk: Risk): string {
  const code = risk.data['code']
  if (typeof code === 'string' && code.trim()) return code
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(risk.key) ? 'Finding' : risk.key
}

onMounted(async () => {
  loading.value = true
  try {
    const response = await apiClient.GET('/api/v1/documents', { params: { query: { page: 1, size: 100 } } })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    pentests.value = (response.data?.data?.documents ?? []).map((documento) => ({
      documentId: documento.document_id,
      nombre_archivo: documento.file_name,
      ...(documento.service !== undefined ? { service: documento.service } : {}),
      fileName: documento.file_name,
      ...(documento.service_version !== undefined ? { serviceVersion: documento.service_version } : {}),
      ...(documento.evaluation_name !== undefined ? { evaluationName: documento.evaluation_name } : {}),
      ...(documento.default_owner_name !== undefined ? { defaultOwnerName: documento.default_owner_name } : {}),
      ...(documento.default_owner_email !== undefined ? { defaultOwnerEmail: documento.default_owner_email } : {}),
      ...(documento.report_date !== undefined ? { reportDate: documento.report_date } : {}),
      ...(documento.due_date !== undefined ? { dueDate: documento.due_date } : {}),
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

function openPentestVulnerability(documentId: string, riskId: string): void {
  void router.push({ path: '/risks', query: { document_id: documentId, risk_id: riskId } })
  void loadPentestRisks(documentId)
}

async function togglePentestFindings(documentId: string): Promise<void> {
  if (expandedFindings.value[documentId]) {
    const next = { ...expandedFindings.value }
    delete next[documentId]
    expandedFindings.value = next
    return
  }
  loadingFindingsId.value = documentId
  try {
    const result = await listRisks({ documentId, size: 100 })
    expandedFindings.value = { ...expandedFindings.value, [documentId]: result.items }
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load pentest vulnerabilities.'
  } finally {
    loadingFindingsId.value = null
  }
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
    reportDate: pentest.reportDate ?? null,
    dueDate: pentest.dueDate ?? null,
  }
  editingPentest.value = true
  error.value = ''
}

async function savePentest(): Promise<void> {
  const pentest = selectedPentest.value
  const formulario = pentestForm.value
  if (!pentest || !formulario) return
  savingPentest.value = true
  error.value = ''
  message.value = ''
  try {
    const updatedPentest = await updatePentest(pentest.documentId, formulario)
    if (updatedPentest) {
      pentests.value = pentests.value.map((row) => row.documentId === updatedPentest.documentId
        ? { ...row, ...updatedPentest }
        : row)
    }
    editingPentest.value = false
    pentestForm.value = null
    message.value = 'Pentest details updated. Existing vulnerability owners were not changed.'
    tonoMensaje.value = 'success'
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
    const [archivosPentest, archivosVulnerabilidades] = await Promise.all([
      listPentestResponseFiles(documentId),
      Promise.all(result.items.map(async (risk) => [
        risk.id,
        await listRiskResponses(risk.id),
      ] as const)),
    ])
    responsesPentest.value = archivosPentest
    responses.value = Object.fromEntries(archivosVulnerabilidades)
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
    tonoMensaje.value = 'success'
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
  const seleccionados = pentestRisks.value.filter((risk) =>
    selectedRiskIds.value.includes(risk.id),
  )
  if (!pentest || seleccionados.length === 0) return
  const nombre = pentest.evaluationName || pentest.fileName
  const vulnerabilidades = seleccionados
    .map((risk) => `- ${visibleCode(risk)} · ${risk.title}`)
    .join('\n')
  borradorSeguimiento.value = {
    documentId: pentest.documentId,
    riskIds: seleccionados.map((risk) => risk.id),
    asunto: `Follow-up - ${nombre}`,
    nota: [
      `Follow-up - ${nombre}`,
      `Pentest: ${nombre}`,
      `Service: ${pentest.service || 'Service not specified'}`,
      `Service version: ${pentest.serviceVersion || 'Version not specified'}`,
      `Owner: ${pentest.defaultOwnerName || 'Unassigned'}`,
      '',
      'Selected vulnerabilities:',
      vulnerabilidades,
      '',
      followUpNote.value.trim(),
    ].join('\n'),
    recipients: pentest.defaultOwnerEmail || '',
  }
}

async function saveFollowUp(enviarCorreo: boolean): Promise<void> {
  const borrador = borradorSeguimiento.value
  if (!borrador) return
  savingFollowUp.value = true
  error.value = ''
  message.value = ''
  try {
    const emailStatus = await addPentestFollowUp(
      borrador.documentId,
      borrador.riskIds,
      borrador.nota,
      enviarCorreo
        ? borrador.recipients.split(/[;,\n]/).map((value) => value.trim()).filter(Boolean)
        : [],
    )
    message.value = emailStatus === 'failed'
      ? 'Follow-up saved, but email delivery failed. Check the API logs for the SMTP failure category.'
      : emailStatus === 'sent'
        ? 'Follow-up saved and email sent.'
        : 'Follow-up saved.'
    tonoMensaje.value = emailStatus === 'failed' ? 'error' : 'success'
    followUpNote.value = ''
    borradorSeguimiento.value = null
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
        <div class="flex gap-2">
          <Button
            variante="secundario"
            @click="startPentestEdit"
          >
            Edit pentest details
          </Button>
          <Button
            variante="secundario"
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
            requerido
          />
          <TextField
            v-model="pentestForm.serviceVersion"
            label="Service version"
            requerido
          />
          <TextField
            v-model="pentestForm.evaluationName"
            label="Report name"
            requerido
          />
          <TextField
            v-model="pentestForm.defaultOwnerName"
            label="Owner name"
            requerido
          />
          <TextField
            v-model="pentestForm.defaultOwnerEmail"
            label="Owner email"
            type="email"
            requerido
          />
          <label class="flex flex-col gap-1 text-sm font-semibold text-text-2">
            Report date
            <input
              v-model="pentestForm.reportDate"
              type="date"
              class="h-8 border border-control-border bg-background px-2 font-normal text-text"
            >
          </label>
          <label class="flex flex-col gap-1 text-sm font-semibold text-text-2">
            Expiration date
            <input
              v-model="pentestForm.dueDate"
              type="date"
              class="h-8 border border-control-border bg-background px-2 font-normal text-text"
            >
          </label>
        </div>
        <p class="text-xs text-text-3">
          Changing the pentest owner does not reassign owners already set on individual vulnerabilities.
        </p>
        <div class="flex gap-2">
          <Button
            type="submit"
            :disabled="savingPentest"
          >
            {{ savingPentest ? 'Saving…' : 'Save pentest' }}
          </Button>
          <Button
            variante="secundario"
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
        :tone="tonoMensaje"
      />
      <section class="space-y-3 border border-border bg-surface p-4">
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
            <button
              class="text-enlace underline"
              type="button"
              @click="openResponsePdf(response.file_path)"
            >
              {{ response.nombre_archivo }} · {{ new Date(response.creado_en).toLocaleDateString() }}
            </button>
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
      <section class="space-y-3 border border-border bg-surface p-4">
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
            :options="[
              { value: 'open', text: 'Open' },
              { value: 'in_remediation', text: 'In remediation' },
              { value: 'pending_retest', text: 'Pending retest' },
              { value: 'pending_validation', text: 'Pending validation' },
              { value: 'accepted', text: 'Accepted' },
              { value: 'closed', text: 'Closed' },
            ]"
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
                <button
                  class="text-enlace underline"
                  type="button"
                  @click="openResponsePdf(response.ruta_archivo)"
                >
                  {{ response.nombre_archivo }} · {{ new Date(response.creado_en).toLocaleDateString() }}
                </button>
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
        <Button
          :disabled="savingFollowUp || selectedRiskIds.length === 0"
          @click="openFollowUpDraft"
        >
          Save follow-up
        </Button>
      </section>
      <section
        v-if="borradorSeguimiento"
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
          {{ borradorSeguimiento.asunto }}
        </p>
        <TextAreaField
          v-model="borradorSeguimiento.nota"
          label="Follow-up email and saved note"
          :rows="12"
        />
        <TextField
          v-model="borradorSeguimiento.recipients"
          label="Email recipients"
          help="Separate multiple addresses with commas or semicolons."
        />
        <div class="flex flex-wrap gap-2">
          <Button
            variante="secundario"
            :disabled="savingFollowUp || !borradorSeguimiento.nota.trim()"
            @click="saveFollowUp(false)"
          >
            Save without sending
          </Button>
          <Button
            :disabled="savingFollowUp || !borradorSeguimiento.nota.trim() || !borradorSeguimiento.recipients.trim()"
            @click="saveFollowUp(true)"
          >
            Save and send email
          </Button>
          <Button
            variante="fantasma"
            :disabled="savingFollowUp"
            @click="borradorSeguimiento = null"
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
      <TextField
        v-else
        v-model="pentestSearch"
        label="Filter pentests"
        placeholder="Search by service, version, report, or owner"
      />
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
          v-for="version in service.versiones"
          :key="version.version"
          class="space-y-2 border-l-2 border-border pl-4"
        >
          <h3 class="text-sm font-medium text-text-2">
            Version {{ version.version }}
          </h3>
          <article
            v-for="pentest in version.reportes"
            :key="pentest.documentId"
            class="flex flex-wrap items-center justify-between gap-3 border border-border bg-surface p-4"
          >
            <div>
              <p class="font-semibold text-text">
                {{ pentest.evaluationName || pentest.fileName }}
              </p>
              <p class="text-xs text-text-3">
                {{ pentest.reportDate || 'Report date not set' }} · Owner: {{ pentest.defaultOwnerName || 'Unassigned' }}
              </p>
            </div>
            <Button
              variante="secundario"
              @click="openPentest(pentest.documentId)"
            >
              View findings / follow up
            </Button>
            <Button
              variante="fantasma"
              :disabled="loadingFindingsId === pentest.documentId"
              :aria-expanded="Boolean(expandedFindings[pentest.documentId])"
              @click="togglePentestFindings(pentest.documentId)"
            >
              {{ loadingFindingsId === pentest.documentId
                ? 'Loading vulnerabilities…'
                : expandedFindings[pentest.documentId]
                  ? 'Hide vulnerabilities'
                  : 'Show vulnerabilities' }}
            </Button>
            <ul
              v-if="expandedFindings[pentest.documentId]"
              class="basis-full divide-y divide-border border-t border-border"
            >
              <li
                v-for="risk in expandedFindings[pentest.documentId]"
                :key="risk.id"
                class="py-2"
              >
                <button
                  class="text-left text-sm text-enlace hover:underline"
                  type="button"
                  @click="openPentestVulnerability(pentest.documentId, risk.id)"
                >
                  {{ visibleCode(risk) }} · {{ risk.title }}
                </button>
              </li>
              <li
                v-if="expandedFindings[pentest.documentId]?.length === 0"
                class="py-2 text-sm text-text-3"
              >
                No vulnerabilities found in this pentest.
              </li>
            </ul>
          </article>
        </section>
      </section>
    </div>
  </div>
</template>
