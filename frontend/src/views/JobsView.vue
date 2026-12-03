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
import { humanizeKey, statusLabel } from '@/shared/labels'
import type { components } from '@/api/types'

type JobApi = components['schemas']['app__adapters__http__schemas__jobs__JobResource']
type Activity = {
  report_id: string; type: string; message: string | null; start_page: number | null
  end_page: number | null; duration_ms: number | null; created_at: string
}
type Job = {
  id: string; document_id: string; status: string; progress: number; current_step: string | null
  duration_ms: number | null; created_at: string; started_at: string | null
  retry_count: number; activities?: Activity[]
  evaluation_name?: string | null; file_name?: string | null; service?: string | null
  service_version?: string | null; default_owner_name?: string | null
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
const selectedJob = ref<Job | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const loadingDetail = ref(false)
let interval: ReturnType<typeof setInterval> | null = null
let requestInProgress = false

const hasActiveJobs = computed(() =>
  jobs.value.some((job) => ['queued', 'in_progress'].includes(job.status)),
)

onMounted(() => {
  void loadJobs()
  interval = setInterval(() => {
    if (hasActiveJobs.value) void loadJobs()
    const selected = selectedJob.value
    if (selected !== null && ['queued', 'in_progress'].includes(selected.status)) {
      void viewActivities(selected.id, false)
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
    if (selectedJob.value !== null) {
      const updated = jobs.value.find((job) => job.id === selectedJob.value?.id)
      if (updated !== undefined) {
        selectedJob.value = {
          ...updated,
          activities: selectedJob.value.activities ?? [],
        }
      }
    }
    error.value = null
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load analysis jobs.'
  } finally {
    loading.value = false
    requestInProgress = false
  }
}

async function viewActivities(jobId: string, showLoading = true): Promise<void> {
  if (showLoading) loadingDetail.value = true
  try {
    const response = await apiClient.GET('/api/v1/jobs/{job_id}', {
      params: { path: { job_id: jobId } },
    })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    selectedJob.value = response.data?.data ? mapJob(response.data.data) : null
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load job details.'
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

function duration(job: Job): string {
  const seconds = Math.floor((job.duration_ms ?? 0) / 1000)
  return `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
}

function formatDate(value: string | null | undefined): string {
  if (value == null) return '—'
  const attemptDate = new Date(value)
  return Number.isNaN(attemptDate.getTime())
    ? '—'
    : new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeStyle: 'short' }).format(attemptDate)
}

function pentestName(job: Job): string {
  return job.evaluation_name || job.file_name || 'Pentest report'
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
          Analysis tracking
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Status, progress, and activity for analyses you started.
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

    <Panel title="Recent jobs">
      <Loading v-if="loading" />
      <EmptyState
        v-else-if="jobs.length === 0"
        title="No analyses started"
        text="When you start an analysis from a document, its status will appear here."
      />
      <div
        v-else
        class="overflow-x-auto"
      >
        <table class="w-full border-collapse text-left text-sm">
          <caption class="sr-only">
            Recent analysis jobs
          </caption>
          <thead>
            <tr class="border-b border-border text-xs text-text-3">
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Pentest / report
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Attempt date
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Status
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Progress
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Duration
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Action
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="job in jobs"
              :key="job.id"
              class="border-b border-border"
            >
              <td class="px-2 py-3 text-text-2">
                <p>{{ pentestName(job) }}</p>
                <p class="text-xs text-text-3">
                  {{ job.service || '—' }}<span v-if="job.service_version"> · {{ job.service_version }}</span>
                  <span v-if="job.default_owner_name"> · {{ job.default_owner_name }}</span>
                </p>
                <p class="text-xs text-text-3">
                  {{ job.file_name || '—' }}
                </p>
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-xs text-text-2">
                {{ formatDate(job.started_at ?? job.created_at) }}
              </td>
              <td class="px-2 py-3">
                <!--
                  The status label comes from the shared catalog: a stored key
                  is never a label (section 14 of
                  `docs/FRONTEND-ARCHITECTURE.md`).
                -->
                <StatusBadge
                  :text="statusLabel(job.status)"
                  :tone="statusTone(job.status)"
                />
              </td>
              <td class="min-w-40 px-2 py-3">
                <ProgressBar
                  :percentage="job.progress"
                  :label="`Progress ${job.progress}%`"
                />
                <p class="mt-1 text-xs text-text-3">
                  {{ visibleStep(job.current_step) }}
                </p>
              </td>
              <td class="px-2 py-3 font-mono text-xs text-text-2">
                {{ duration(job) }}
              </td>
              <td class="px-2 py-3">
                <div class="flex flex-wrap justify-end gap-2">
                  <Button
                    variant="ghost"
                    @click="viewActivities(job.id)"
                  >
                    View activity
                  </Button>
                  <Button
                    v-if="job.status === 'interrupted' && job.retry_count < 3"
                    variant="secondary"
                    @click="retry(job)"
                  >
                    Retry analysis
                  </Button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Panel>

    <Panel
      v-if="selectedJob"
      title="Job activity"
    >
      <Loading v-if="loadingDetail" />
      <template v-else>
        <dl class="mb-3 grid gap-2 text-sm text-text-2 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt class="text-xs text-text-3">
              Pentest / report
            </dt>
            <dd>{{ pentestName(selectedJob) }}</dd>
          </div>
          <div>
            <dt class="text-xs text-text-3">
              Service / version
            </dt>
            <dd>
              {{ selectedJob.service || '—' }}<span v-if="selectedJob.service_version"> · {{ selectedJob.service_version }}</span>
            </dd>
          </div>
          <div>
            <dt class="text-xs text-text-3">
              Owner
            </dt>
            <dd>{{ selectedJob.default_owner_name || '—' }}</dd>
          </div>
          <div>
            <dt class="text-xs text-text-3">
              Attempt date
            </dt>
            <dd>{{ formatDate(selectedJob.started_at ?? selectedJob.created_at) }}</dd>
          </div>
        </dl>
        <EmptyState
          v-if="(selectedJob.activities ?? []).length === 0"
          title="This job has no activity yet"
        />
        <ol
          v-else
          class="space-y-2 border-l border-border pl-4"
        >
          <li
            v-for="activity in selectedJob.activities"
            :key="activity.report_id"
            class="text-sm text-text-2"
          >
            <!--
              An activity without a message falls back to its type, humanized:
              the type is a stored key, and a raw key is never a label
              (section 14 of `docs/FRONTEND-ARCHITECTURE.md`).
            -->
            {{ activity.message ?? humanizeKey(activity.type) }}
            <span
              v-if="activity.start_page !== null"
              class="text-xs text-text-3"
            >
              · pages {{ activity.start_page }}–{{ activity.end_page }}
            </span>
          </li>
        </ol>
      </template>
    </Panel>
  </div>
</template>
