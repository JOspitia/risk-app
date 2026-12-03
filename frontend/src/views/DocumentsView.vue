<script setup lang="ts">
/**
 * Document list (HU-09).
 *
 * The screen is `/documents`. It shows the visible documents with their
 * status and their date, pages with the metadata the API returns, and it
 * filters by scope, status and template.
 *
 * **The filter lives in the URL** (CA-13): the scope and the status are read
 * from the query and written when they change, so the link to the view can
 * be shared. There is no loose status next to the URL: there is one single
 * source, the URL.
 *
 * **The scope is decided by the permission** (SP-04): the selector only
 * offers `organization` when the person has `analyses.view_all`. Without that
 * permission, the API answers with the own list: fewer results, not an
 * error. The screen does not invent a 403.
 *
 * **Out-of-range parameters are clamped, not rejected** (SP-05 to SP-07):
 * the API clamps them. When the page is beyond the total, the list comes
 * back empty with the right metadata, and that is not an error.
 *
 * **The bucket path is neither requested nor shown** (CA-14): the DTO does
 * not carry it and this screen does not look for it.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiClient, errorFromResponse } from '@/api/client'
import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import LinkButton from '@/components/LinkButton.vue'
import SelectField from '@/components/SelectField.vue'
import Loading from '@/components/Loading.vue'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import Dialog from '@/components/Dialog.vue'
import { listTemplateFilterOptions, type TemplateFilterOption } from '@/services/templates'
import { usePermissionsStore } from '@/stores/permissions'
import type { components } from '@/api/types'

/** The status the list can be filtered by. */
type StatusFilter = 'all' | 'in_progress' | 'completed' | 'error' | 'interrupted'

/** The scope the list can be filtered by. */
type ScopeFilter = 'my_documents' | 'organization'

/**
 * A document of the listing.
 *
 * These are the fields the table shows. The backend DTO does not expose the
 * bucket path (CA-14), and this screen does not look for it.
 */
type Document = {
  document_id: string
  file_name: string
  total_pages: number
  has_file: boolean
  status: string
  created_at?: string | null
  service?: string | null
  service_version?: string | null
  evaluation_name?: string | null
  default_owner_name?: string | null
  report_date?: string | null
  due_date?: string | null
}
type DocumentApi = components['schemas']['DocumentListResource']

/**
 * A document of the listing.
 *
 * The API payload is read with the canonical English names; the status keeps
 * the value the API emits.
 */
function mapDocument(document: DocumentApi): Document {
  return {
    document_id: document.document_id,
    file_name: document.file_name,
    total_pages: document.total_pages,
    has_file: document.has_file,
    status: document.status,
    ...(document.created_at !== undefined ? { created_at: document.created_at } : {}),
    ...(document.service !== undefined ? { service: document.service } : {}),
    ...(document.service_version !== undefined ? { service_version: document.service_version } : {}),
    ...(document.evaluation_name !== undefined ? { evaluation_name: document.evaluation_name } : {}),
    ...(document.default_owner_name !== undefined ? { default_owner_name: document.default_owner_name } : {}),
    ...(document.report_date !== undefined ? { report_date: document.report_date } : {}),
    ...(document.due_date !== undefined ? { due_date: document.due_date } : {}),
  }
}

type ServiceGroup = { service: string; versions: { version: string; documents: Document[] }[] }

/** The statuses the list is filtered by, with their text. */
const STATUSES: { value: StatusFilter; text: string }[] = [
  { value: 'all', text: 'All' },
  { value: 'in_progress', text: 'In progress' },
  { value: 'completed', text: 'Completed' },
  { value: 'error', text: 'Error' },
  { value: 'interrupted', text: 'Interrupted' },
]

/** The scopes the list is filtered by, with their text. */
const SCOPES: { value: ScopeFilter; text: string }[] = [
  { value: 'my_documents', text: 'My documents' },
  { value: 'organization', text: 'Organization' },
]

/** The default page size (HU-09, section 4). */
const DEFAULT_PAGE_SIZE = 20
/** The maximum size the API accepts. */
const MAX_PAGE_SIZE = 100
const VALID_UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

const route = useRoute()
const router = useRouter()
const permissions = usePermissionsStore()

/** The documents of the page being shown. */
const documents = ref<Document[]>([])
/** The screen is requesting the listing. */
const loading = ref(true)
/** The message of the API, if the query failed. It lives in the screen. */
const error = ref<string | null>(null)

/** The status filter. What the selector returns. */
const statusFilter = ref('all')
/** The scope filter. What the selector returns. */
const scopeFilter = ref('organization')
/** The template filter: its identifier. */
const templateFilter = ref('')
/** Available versions: they come from current and historical analyses. */
const templateFilterOptions = ref<TemplateFilterOption[]>([])
const loadingTemplateOptions = ref(true)
const templateOptionsError = ref<string | null>(null)
/** The page being shown. */
const page = ref(1)
/** The page size. */
const size = ref(DEFAULT_PAGE_SIZE)
/** The total of visible documents. */
const total = ref(0)
/** How many pages there are. */
const totalPages = ref(0)
/** There is a next page. */
const hasNext = ref(false)
/** There is a previous page. */
const hasPrevious = ref(false)
const pdfPreviewUrl = ref('')
const pdfPreviewTitle = ref('')
const pdfPreviewOpen = ref(false)
const groupedDocuments = computed<ServiceGroup[]>(() => {
  const services = new Map<string, Map<string, Document[]>>()
  for (const document of documents.value) {
    const service = document.service || 'Service not specified'
    const version = document.service_version || 'Version not specified'
    const versions = services.get(service) ?? new Map<string, Document[]>()
    const reports = versions.get(version) ?? []
    reports.push(document)
    versions.set(version, reports)
    services.set(service, versions)
  }
  return [...services.entries()].map(([service, versions]) => ({
    service,
    versions: [...versions.entries()].map(([version, reports]) => ({ version, documents: reports })),
  }))
})

onMounted(() => {
  // The permissions come from the session and are fetched once. Without this,
  // whoever opens this screen directly would get an empty list and the
  // upload button would never be shown.
  void permissions.load()
  readFilterFromUrl()
  void loadDocuments()
  void loadTemplateOptions()
})

// The filter lives in the URL: when the URL changes, the list is requested
// again. That is how the browser back button and a shared link with the
// filter set work too.
watch(
  () => route.fullPath,
  () => {
    readFilterFromUrl()
    void loadDocuments()
  },
)

/** The value of a query parameter. The query always carries text. */
function queryValue(key: string): string {
  const value = route.query[key]
  if (typeof value === 'string') return value
  if (Array.isArray(value)) {
    const first = value[0]
    return typeof first === 'string' ? first : ''
  }
  return ''
}

async function loadTemplateOptions(): Promise<void> {
  loadingTemplateOptions.value = true
  templateOptionsError.value = null
  try {
    templateFilterOptions.value = await listTemplateFilterOptions()
  } catch (failure) {
    templateOptionsError.value =
      failure instanceof Error ? failure.message : 'Could not load templates.'
  } finally {
    loadingTemplateOptions.value = false
  }
}

const templateOptions = computed(() =>
  templateFilterOptions.value.map((option) => ({
    value: option.template_id,
    text: `${option.name} · v${option.version} · ${option.analyses} analyses${option.isSystemTemplate ? ' · system' : ''}`,
  })),
)

const templateFilterHelp = computed(() => {
  if (templateOptionsError.value !== null) return templateOptionsError.value
  if (loadingTemplateOptions.value) return 'Loading template versions...'
  if (templateOptions.value.length === 0) {
    return 'No analyses are associated with a template version yet.'
  }
  return 'Filter by the version used for analysis, including history.'
})

/** The text of a status is one of the ones the filter accepts. */
function isStatus(value: string): value is StatusFilter {
  return STATUSES.some((status) => status.value === value)
}

/** The text of a scope is one of the ones the filter accepts. */
function isScope(value: string): value is ScopeFilter {
  return SCOPES.some((scope) => scope.value === value)
}

/**
 * Reads the filter from the URL.
 *
 * What is not in the URL is the default value: a link with a filter that
 * does not exist opens with the usual filter, not with an error.
 */
function readFilterFromUrl(): void {
  const status = queryValue('status')
  statusFilter.value = isStatus(status) ? status : 'all'

  const scope = queryValue('scope')
  scopeFilter.value = isScope(scope) ? scope : 'organization'

  const template = queryValue('template')
  templateFilter.value = VALID_UUID.test(template) ? template : ''

  const pageFromUrl = Number.parseInt(queryValue('page'), 10)
  page.value = Number.isFinite(pageFromUrl) && pageFromUrl > 0 ? pageFromUrl : 1

  const sizeFromUrl = Number.parseInt(queryValue('size'), 10)
  size.value =
    Number.isFinite(sizeFromUrl) && sizeFromUrl > 0
      ? Math.min(sizeFromUrl, MAX_PAGE_SIZE)
      : DEFAULT_PAGE_SIZE
}

/** The validated status: the one sent to the API. */
function statusForApi(): StatusFilter {
  return isStatus(statusFilter.value) ? statusFilter.value : 'all'
}

/** The validated scope: the one sent to the API. */
function scopeForApi(): ScopeFilter {
  return isScope(scopeFilter.value) ? scopeFilter.value : 'organization'
}

/**
 * Writes the filter to the URL.
 *
 * With the filter in the URL, the link to the view can be shared: whoever
 * opens it sees the same list (CA-13).
 */
async function writeFilterToUrl(): Promise<void> {
  const query: Record<string, string> = {
    status: statusForApi(),
    scope: scopeForApi(),
    page: String(page.value),
    size: String(size.value),
  }
  if (templateFilter.value !== '') {
    query['template'] = templateFilter.value
  }
  await router.replace({ query })
}

/** Applies the filter: it is written to the URL and the list is requested again. */
async function applyFilter(): Promise<void> {
  page.value = 1
  await writeFilterToUrl()
}

/** Changes the page. */
async function goToPage(newPage: number): Promise<void> {
  if (newPage < 1) return
  page.value = newPage
  await writeFilterToUrl()
}

/**
 * Requests the document listing with the filter and the page being shown.
 *
 * Out-of-range parameters are clamped by the API (SP-05 to SP-07): they are
 * not rejected here, they are sent as they are.
 */
async function loadDocuments(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents', {
      params: {
        query: {
          page: page.value,
          size: size.value,
          status: statusForApi(),
          scope: scopeForApi(),
          ...(templateFilter.value === ''
            ? {}
            : { template_id: templateFilter.value }),
        },
      },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }

    // The envelope carries the page with its documents and, next to it, the
    // page metadata (SKILL.md 8).
    const body = response.data
    documents.value = (body?.data?.documents ?? []).map(mapDocument)
    total.value = body?.total ?? documents.value.length
    size.value = body?.size ?? size.value
    page.value = body?.page ?? page.value
    totalPages.value = body?.totalPages ?? Math.ceil(total.value / size.value)
    hasNext.value = body?.hasNext ?? false
    hasPrevious.value = body?.hasPrevious ?? false
  } catch (failure) {
    error.value =
      failure instanceof Error
        ? failure.message
        : 'Could not load documents. Check your connection and try again.'
  } finally {
    loading.value = false
  }
}

/** The label that states the status of a document. */
function statusLabel(status: string): string {
  switch (status) {
    case 'in_progress':
      return 'In progress'
    case 'completed':
      return 'Completed'
    case 'error':
      return 'Error'
    case 'interrupted':
      return 'Interrupted'
    case 'queued':
      return 'Queued'
    default:
      return status
  }
}

/** The tone of the status badge. */
function statusTone(
  status: string,
): 'success' | 'warning' | 'error' | 'info' | 'neutral' {
  switch (status) {
    case 'completed':
      return 'success'
    case 'error':
      return 'error'
    case 'interrupted':
    case 'queued':
      return 'warning'
    case 'in_progress':
      return 'info'
    default:
      return 'neutral'
  }
}

/** The upload date of the document. */
function formatDate(iso: string | null): string {
  if (iso === null || iso === '') return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
}

/** Analysis is possible: there is permission to analyze. */
const canAnalyze = computed(() => permissions.has('documents.analyze'))

/**
 * The scope that is offered.
 *
 * `organization` only when the person has `analyses.view_all`: without that
 * permission the API answers with the own list (SP-04).
 */
const scopeOptions = computed(() =>
  SCOPES.filter(
    (scope) => scope.value === 'my_documents' || permissions.has('analyses.view_all'),
  ),
)

/** The statuses that are offered. */
const statusOptions = computed(() => STATUSES)

/**
 * The text does not promise what the person cannot do: without the analyze
 * permission, the upload does not exist for them.
 */
const emptyStateText = computed(() => {
  if (total.value > 0) {
    return 'There are no documents on this page. Return to the first page to view them.'
  }
  return canAnalyze.value
    ? 'Upload a PDF. It is validated in your browser and archived in your organization’s private storage. The document is registered as soon as it is uploaded.'
    : 'Uploading a document to this organization requires the documents.analyze permission.'
})

/** The title of the empty state: there are documents or this page is missing. */
const emptyStateTitle = computed(() =>
  total.value > 0 ? 'No documents on this page' : 'No documents yet',
)

async function viewPdf(documentId: string): Promise<void> {
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}/download', {
      params: { path: { document_id: documentId } },
    })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    const url = response.data?.data?.signed_url
    if (url) {
      const previewUrl = new URL(url)
      previewUrl.searchParams.delete('download')
      pdfPreviewUrl.value = previewUrl.toString()
      pdfPreviewTitle.value = documents.value.find((document) => document.document_id === documentId)?.file_name
        ?? 'Report preview'
      pdfPreviewOpen.value = true
    }
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not open the report PDF.'
  }
}

function closePdfPreview(): void {
  pdfPreviewOpen.value = false
  pdfPreviewUrl.value = ''
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Services and pentests
        </h1>
        <p class="mt-1 text-sm text-text-3">
          History grouped by service, version, and report.
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <RouterLink
          v-if="canAnalyze"
          to="/documents/new"
          class="inline-flex h-8 items-center border border-transparent bg-primary px-3 text-sm font-medium text-white hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        >
          + Upload report
        </RouterLink>
        <p v-else class="text-sm text-text-3">
          Analyzing documents requires the documents.analyze permission.
        </p>
      </div>
    </header>

    <!--
      The filters live in the URL: that is why they are above the table and
      not inside it. Changing a filter writes to the query and the list is
      requested again.
    -->
    <div class="flex flex-wrap items-end gap-3">
      <SelectField
        id="filter-status"
        v-model="statusFilter"
        class="w-44"
        label="Status"
        :options="statusOptions"
        @update:model-value="applyFilter"
      />
      <SelectField
        id="filter-scope"
        v-model="scopeFilter"
        class="w-56"
        label="Scope"
        :options="scopeOptions"
        @update:model-value="applyFilter"
      />
      <SelectField
        id="filter-template"
        v-model="templateFilter"
        class="w-72"
        label="Template"
        :help="templateFilterHelp"
        :options="templateOptions"
        placeholder="All templates"
        :disabled="loadingTemplateOptions || templateOptions.length === 0"
        @update:model-value="applyFilter"
      />
    </div>

    <InlineNotice
      v-if="error !== null"
      class="mt-6"
      :message="error"
    />

    <Button
      v-if="error !== null"
      id="retry-load"
      class="mt-3"
      variant="secondary"
      @click="loadDocuments"
    >
      Retry
    </Button>

    <Loading
      v-if="loading"
      class="mt-6"
    />

    <Panel
      v-else-if="error === null"
      class="mt-6"
      title="Documents"
    >
      <EmptyState
        v-if="documents.length === 0"
        :title="emptyStateTitle"
        :text="emptyStateText"
      />

      <table
        v-else
        class="w-full border-collapse text-sm"
      >
        <caption class="sr-only">
          Visible documents, their status, size, and upload date
        </caption>
        <thead>
          <tr>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Version / report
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
                Pages
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Uploaded
              </span>
            </th>
            <!--
              The row has five cells and the header has to have five too: without
              this one the header band stops before the actions column.
            -->
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <template
            v-for="group in groupedDocuments"
            :key="group.service"
          >
            <tr class="border-b border-border bg-surface-2">
              <th
                colspan="5"
                class="px-2 py-2 text-left font-semibold"
              >
                {{ group.service }}
              </th>
            </tr>
            <template
              v-for="groupVersion in group.versions"
              :key="`${group.service}-${groupVersion.version}`"
            >
              <tr class="border-b border-border">
                <th
                  colspan="5"
                  class="px-4 py-1.5 text-left font-medium text-text-2"
                >
                  Version {{ groupVersion.version }}
                </th>
              </tr>
              <tr
                v-for="document in groupVersion.documents"
                :key="document.document_id"
                class="border-b border-border"
              >
                <th
                  scope="row"
                  class="px-2 py-1.5 text-left font-normal"
                >
                  <RouterLink
                    :to="`/documents/${document.document_id}`"
                    class="font-semibold text-text-2 hover:text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                  >
                    {{ document.service_version ? `Version ${document.service_version} · ` : '' }}{{ document.evaluation_name || document.file_name }}
                    <span class="mt-1 block text-xs text-text-3">{{ document.report_date || '—' }} · {{ document.file_name }} · {{ document.default_owner_name || 'Unassigned' }}{{ document.due_date ? ` · Due ${document.due_date}` : '' }}</span>
                  </RouterLink>
                </th>

                <td class="px-2 py-1.5">
                  <StatusBadge
                    :text="statusLabel(document.status)"
                    :tone="statusTone(document.status)"
                  />
                </td>

                <td class="px-2 py-1.5 text-text-2">
                  {{ document.total_pages ?? '—' }}
                </td>

                <td class="px-2 py-1.5 text-text-2">
                  {{ formatDate(document.created_at ?? null) }}
                </td>
                <td class="px-2 py-1.5">
                  <div class="flex flex-wrap justify-end gap-2">
                    <Button
                      variant="ghost"
                      @click="viewPdf(document.document_id)"
                    >
                      View PDF
                    </Button>
                    <LinkButton
                      :to="{ path: '/risks', query: { document_id: document.document_id } }"
                    >
                      View findings
                    </LinkButton>
                    <LinkButton
                      v-if="document.has_file"
                      :to="`/documents/${document.document_id}`"
                    >
                      Extract / reanalyze
                    </LinkButton>
                    <template v-else>
                      <LinkButton
                        :to="{ name: 'new-document', query: { retry_upload: document.document_id } }"
                      >
                        Retry PDF upload
                      </LinkButton>
                      <span class="text-text-3">Archive the PDF before analysis</span>
                    </template>
                    <LinkButton
                      :to="{ name: 'new-document', query: { clone: document.document_id } }"
                    >
                      Clone as next version
                    </LinkButton>
                  </div>
                </td>
              </tr>
            </template>
          </template>
        </tbody>
      </table>

      <!--
        The pagination is drawn with the metadata the API returns: the
        current page, the total, and whether there is a next or previous
        page.
      -->
      <div
        v-if="total > 0"
        class="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3"
      >
        <p class="text-xs text-text-3">
          Page {{ page }} of {{ totalPages }} · {{ total }} documents
        </p>
        <div class="flex items-center gap-2">
          <Button
            id="previous-page"
            variant="ghost"
            :disabled="!hasPrevious"
            @click="goToPage(page - 1)"
          >
            Previous
          </Button>
          <Button
            id="next-page"
            variant="ghost"
            :disabled="!hasNext"
            @click="goToPage(page + 1)"
          >
            Next
          </Button>
        </div>
      </div>
    </Panel>
    <Dialog
      :open="pdfPreviewOpen"
      :title="pdfPreviewTitle"
      width="wide"
      @close="closePdfPreview"
    >
      <iframe
        v-if="pdfPreviewUrl"
        :src="pdfPreviewUrl"
        class="h-[75dvh] min-h-80 w-full border border-border"
        :title="`PDF preview: ${pdfPreviewTitle}`"
        referrerpolicy="no-referrer"
      />
    </Dialog>
  </div>
</template>
