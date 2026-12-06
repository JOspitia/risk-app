<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { apiClient, errorFromResponse } from '@/api/client'
import InlineNotice from '@/components/InlineNotice.vue'
import ProgressBar from '@/components/ProgressBar.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import { humanizeKey, jobStatusLabel } from '@/shared/labels'
import type { components } from '@/api/types'

type JobApi = components['schemas']['app__adapters__http__schemas__jobs__JobResource']
type Activity = {
  report_id: string; type: string; message: string | null; start_page: number | null
  end_page: number | null; duration_ms: number | null; created_at: string
}
type Job = {
  id: string; document_id: string; status: string; progress: number; current_step: string | null
  duration_ms: number | null; created_at: string; started_at: string | null
  retry_count: number; activities?: Activity[]; evaluation_name?: string | null; file_name?: string | null
  service?: string | null; service_version?: string | null; default_owner_name?: string | null
}

/**
 * A document and the attempts made on it.
 *
 * The attempts of a document are listed together, so the document is written
 * once instead of once per attempt.
 */
type DocumentGroup = {
  key: string
  title: string
  meta: string
  attempts: Job[]
}

function mapJob(job: JobApi): Job {
  const activities = job.activities?.map((activity): Activity => ({
    report_id: activity.report_id, type: activity.type, message: activity.message,
    start_page: activity.start_page, end_page: activity.end_page,
    duration_ms: activity.duration_ms, created_at: activity.created_at ?? '',
  }))
  return {
    id: job.id, document_id: job.document_id, status: job.status,
    progress: job.progress, current_step: job.current_step, duration_ms: job.duration_ms,
    created_at: job.created_at, started_at: job.started_at,
    retry_count: job.retry_count, ...(activities ? { activities } : {}),
    ...(job.evaluation_name !== undefined ? { evaluation_name: job.evaluation_name } : {}),
    ...(job.file_name !== undefined ? { file_name: job.file_name } : {}),
    ...(job.service !== undefined ? { service: job.service } : {}),
    ...(job.service_version !== undefined ? { service_version: job.service_version } : {}),
    ...(job.default_owner_name !== undefined ? { default_owner_name: job.default_owner_name } : {}),
  }
}

const jobs = ref<Job[]>([])
const router = useRouter()
const expandedJobId = ref<string | null>(null)
const expandedActivities = ref<Activity[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const loadingDetail = ref(false)
let interval: ReturnType<typeof setInterval> | null = null
let requestInProgress = false

const ACTIVE_STATUSES = ['queued', 'in_progress']

const hasActiveJobs = computed(() =>
  jobs.value.some((job) => ACTIVE_STATUSES.includes(job.status)),
)

/**
 * The documents, each with its attempts, the most recent first.
 *
 * The attempt list of the API is flat: one row per attempt. Grouping it by
 * document keeps the document written once, and the attempts read as the
 * history of that document.
 */
const groups = computed<DocumentGroup[]>(() => {
  const byDocument = new Map<string, Job[]>()
  for (const job of jobs.value) {
    const attempts = byDocument.get(job.document_id) ?? []
    attempts.push(job)
    byDocument.set(job.document_id, attempts)
  }
  return [...byDocument.entries()].flatMap(([key, attempts]) => {
    const sorted = [...attempts].sort((a, b) => attemptTime(b) - attemptTime(a))
    const newest = sorted[0]
    if (newest === undefined) return []
    return [{
      key,
      title: newest.evaluation_name || newest.file_name || 'Analysis',
      meta: documentMeta(newest),
      attempts: sorted,
    }]
  })
})

onMounted(() => {
  void loadJobs()
  interval = setInterval(() => {
    if (hasActiveJobs.value) void loadJobs()
    const expanded = jobs.value.find((job) => job.id === expandedJobId.value)
    if (expanded !== undefined && ACTIVE_STATUSES.includes(expanded.status)) {
      void viewActivities(expanded.id, false)
    }
  }, 2000)
})

onUnmounted(() => {
  if (interval !== null) clearInterval(interval)
})

async function loadJobs(): Promise<void> {
  if (requestInProgress) return
  requestInProgress = true
  try {
    const response = await apiClient.GET('/api/v1/jobs', { params: { query: { limit: 20 } } })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    jobs.value = (response.data?.data ?? []).map(mapJob)
    error.value = null
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load analysis jobs.'
  } finally {
    loading.value = false
    requestInProgress = false
  }
}

/**
 * Opens or closes the activity of an attempt.
 *
 * The activity is read under the attempt it belongs to: a separate panel
 * repeated the document that the attempt already shows.
 */
async function toggleDetails(job: Job): Promise<void> {
  if (expandedJobId.value === job.id) {
    expandedJobId.value = null
    expandedActivities.value = []
    return
  }
  expandedJobId.value = job.id
  await viewActivities(job.id)
}

async function viewActivities(jobId: string, showLoading = true): Promise<void> {
  if (showLoading) loadingDetail.value = true
  try {
    const response = await apiClient.GET('/api/v1/jobs/{job_id}', {
      params: { path: { job_id: jobId } },
    })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    const job = response.data?.data ? mapJob(response.data.data) : null
    expandedActivities.value = job?.activities ?? []
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load the activity.'
  } finally {
    if (showLoading) loadingDetail.value = false
  }
}

/** The tone of the status badge. */
function statusTone(status: string): 'success' | 'warning' | 'error' | 'info' | 'neutral' {
  if (status === 'completed') return 'success'
  if (status === 'error' || status === 'interrupted') return 'error'
  if (status === 'in_progress') return 'info'
  if (status === 'queued') return 'warning'
  return 'neutral'
}

/** Whether an attempt is still running. */
function isActive(job: Job): boolean {
  return ACTIVE_STATUSES.includes(job.status)
}

/**
 * The current step of the analysis, as it is shown.
 *
 * The browser reports the step as free text, so the label is the reported
 * text. A value that was stored as a key is humanized instead of being drawn
 * as the system stores it (section 14 of the design spec). A job that has not
 * started yet has no step.
 */
function visibleStep(step: string | null): string {
  if (step === null) return 'Waiting to start'
  return humanizeKey(step)
}

/** The duration of an attempt, or nothing when it did not run. */
function duration(job: Job): string {
  const milliseconds = job.duration_ms ?? 0
  if (milliseconds <= 0) return ''
  const seconds = Math.floor(milliseconds / 1000)
  return `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
}

function formatDate(value: string | null | undefined): string {
  if (value == null) return '—'
  const attemptDate = new Date(value)
  return Number.isNaN(attemptDate.getTime())
    ? '—'
    : new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeStyle: 'short' }).format(attemptDate)
}

/** The document identity, written once per document. */
function documentMeta(job: Job): string {
  return [
    job.file_name,
    [job.service, job.service_version].filter((part) => part).join(' · '),
    job.default_owner_name,
  ].filter((part) => part).join(' · ')
}

/** The moment of an attempt, used to order the attempts. */
function attemptTime(job: Job): number {
  const value = new Date(job.started_at ?? job.created_at).getTime()
  return Number.isNaN(value) ? 0 : value
}

function retry(job: Job): void {
  void router.push({ name: 'document-analysis', params: { id: job.document_id } })
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Analyses
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Every analysis you start is listed here. If one fails, you can run it again.
        </p>
      </div>
      <Button
        variant="secondary"
        @click="loadJobs"
      >
        Refresh
      </Button>
    </header>

    <!--
      An API error stays on screen until it is resolved or the user navigates
      away, and it is drawn by the notice component: never as a toast and never
      with a hand-drawn border (sections 12 and 10 of
      `docs/FRONTEND-ARCHITECTURE.md`).
    -->
    <InlineNotice
      v-if="error !== null"
      :message="error"
      tone="error"
    />

    <Loading v-if="loading" />
    <EmptyState
      v-else-if="groups.length === 0"
      title="No analyses yet"
      text="When you analyze a document, it appears here."
    />

    <div
      v-else
      class="space-y-4"
    >
      <Panel
        v-for="group in groups"
        :key="group.key"
        :title="group.title"
      >
        <!--
          The document is identified once: the attempts below are its history,
          so the file, the service and the owner are not written again on
          every row.
        -->
        <p class="mb-3 text-xs text-text-3">
          {{ group.meta }}
        </p>

        <ul class="divide-y divide-border">
          <li
            v-for="attempt in group.attempts"
            :key="attempt.id"
          >
            <div class="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
              <!--
                The status label comes from the shared catalog: a stored key
                is never a label (section 14 of
                `docs/FRONTEND-ARCHITECTURE.md`).
              -->
              <StatusBadge
                :text="jobStatusLabel(attempt.status)"
                :tone="statusTone(attempt.status)"
              />
              <span class="w-44 text-xs text-text-3">
                {{ formatDate(attempt.started_at ?? attempt.created_at) }}
              </span>

              <!--
                The step belongs to an attempt that is still running: a
                finished attempt repeats what its status already says.
              -->
              <span
                v-if="isActive(attempt)"
                class="flex min-w-0 flex-1 items-center gap-3"
              >
                <ProgressBar
                  class="w-40"
                  :percentage="attempt.progress"
                  :label="`Progress ${attempt.progress}%`"
                />
                <span class="truncate text-xs text-text-3">
                  {{ visibleStep(attempt.current_step) }}
                </span>
              </span>

              <span
                v-else
                class="flex-1"
              />

              <span
                v-if="duration(attempt) !== ''"
                class="w-16 text-right font-mono text-xs text-text-3"
              >
                {{ duration(attempt) }}
              </span>

              <div class="flex flex-wrap items-center justify-end gap-2">
                <Button
                  variant="ghost"
                  @click="toggleDetails(attempt)"
                >
                  {{ expandedJobId === attempt.id ? 'Hide details' : 'Details' }}
                </Button>
                <Button
                  v-if="attempt.status === 'interrupted' && attempt.retry_count < 3"
                  variant="secondary"
                  @click="retry(attempt)"
                >
                  Retry analysis
                </Button>
              </div>
            </div>

            <!--
              The activity of an attempt is read under the attempt it belongs
              to, instead of in a panel that repeated the document.
            -->
            <div
              v-if="expandedJobId === attempt.id"
              class="pb-3"
            >
              <Loading v-if="loadingDetail" />
              <p
                v-else-if="expandedActivities.length === 0"
                class="text-xs text-text-3"
              >
                This attempt has no activity yet.
              </p>
              <ol
                v-else
                class="space-y-1 border-l border-border pl-4"
              >
                <li
                  v-for="activity in expandedActivities"
                  :key="activity.report_id"
                  class="text-xs text-text-2"
                >
                  <!--
                    An activity without a message falls back to its type,
                    humanized: the type is a stored key, and a raw key is never
                    a label (section 14 of `docs/FRONTEND-ARCHITECTURE.md`).
                  -->
                  {{ activity.message ?? humanizeKey(activity.type) }}
                  <span
                    v-if="activity.start_page !== null"
                    class="text-text-3"
                  >
                    · pages {{ activity.start_page }}–{{ activity.end_page }}
                  </span>
                </li>
              </ol>
            </div>
          </li>
        </ul>
      </Panel>
    </div>
  </div>
</template>
