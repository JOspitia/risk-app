<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import Button from '@/components/Button.vue'
import TextAreaField from '@/components/TextAreaField.vue'
import SelectField from '@/components/SelectField.vue'
import TextField from '@/components/TextField.vue'
import Dialog from '@/components/Dialog.vue'
import { confidenceLabel } from '@/shared/confidence'
import { humanizeKey, statusLabel, STATUS_OPTIONS } from '@/shared/labels'
import type { RiskManagementChanges, RiskDetails } from '@/services/risks'

const props = defineProps<{
  open: boolean
  detail: RiskDetails | null
  editable: boolean
  saving?: boolean
  confirmation?: string
  /** Whether a follow-up request is in flight. Disables the follow-up action. */
  followUpSaving?: boolean
}>()

const emit = defineEmits<{
  close: []
  save: [changes: RiskManagementChanges]
  followup: [note: string]
}>()

const status = ref('open')
const owner = ref('')
const targetDate = ref('')
const decisionType = ref('')
const decisionExpiryDate = ref('')
const managementNotes = ref('')
const historyNote = ref('')
const followUpNote = ref('')
const followUpError = ref('')
const error = ref('')

/**
 * A history event.
 *
 * `user_name` carries the actor display name, and `previous_status` and
 * `new_status` carry the status transition. The fields come from the
 * generated API types: the component reads the contract as it is.
 */
type HistoryEvent = RiskDetails['history'][number]

type HistoryFilter = 'all' | 'status' | 'followup' | 'decision' | 'assignment'

type HistoryGroup = {
  id: string
  events: [HistoryEvent, ...HistoryEvent[]]
}

/** The event types a management action produces. */
const MANAGEMENT_CHANGE_TYPES = ['status', 'decision', 'assignment', 'note']

const historyFilter = ref<HistoryFilter>('all')
const showFullHistory = ref(false)
const historyFilterOptions: { value: HistoryFilter; text: string }[] = [
  { value: 'all', text: 'All' },
  { value: 'status', text: 'Status' },
  { value: 'followup', text: 'Follow-ups' },
  { value: 'decision', text: 'Decisions' },
  { value: 'assignment', text: 'Assignments' },
]

/**
 * Groups the events produced by a single management action.
 *
 * A status change, a decision change, an assignment change, and a note saved
 * together share their timestamp, their actor, and their note: they are one
 * action, not four.
 */
const groupedHistory = computed<HistoryGroup[]>(() => {
  const groups: HistoryGroup[] = []
  for (const event of props.detail?.history ?? []) {
    const isManagementChange = MANAGEMENT_CHANGE_TYPES.includes(event.type)
    const existingGroup = isManagementChange
      ? groups.find((group) => {
          const first = group.events[0]
          return MANAGEMENT_CHANGE_TYPES.includes(first.type)
            && first.created_at === event.created_at
            && first.user_id === event.user_id
            && first.note === event.note
        })
      : undefined

    if (existingGroup) {
      existingGroup.events.push(event)
    } else {
      groups.push({ id: event.id, events: [event] })
    }
  }
  return groups
})

const filteredHistory = computed(() => groupedHistory.value.filter((group) =>
  historyFilter.value === 'all'
  || group.events.some((event) => event.type === historyFilter.value),
))

const visibleHistory = computed(() => showFullHistory.value
  ? filteredHistory.value
  : filteredHistory.value.slice(0, 5))

watch(historyFilter, () => {
  showFullHistory.value = false
})

const decisionOptions = [
  { value: 'acceptance', text: 'Acceptance' },
  { value: 'remediation', text: 'Remediation' },
]

watch(
  () => props.detail,
  (riskDetails) => {
    if (!riskDetails) return
    const risk = riskDetails.risk
    status.value = risk.status
    owner.value = risk.assignee ?? ''
    targetDate.value = risk.target_date ?? ''
    decisionType.value = risk.decision ?? ''
    decisionExpiryDate.value = risk.decision_at ?? ''
    managementNotes.value = risk.notes ?? ''
    historyNote.value = ''
    followUpNote.value = ''
    followUpError.value = ''
    error.value = ''
  },
  { immediate: true },
)

function saveChanges(): void {
  error.value = ''
  if (status.value === 'closed' && !historyNote.value.trim() && !managementNotes.value.trim()) {
    error.value = 'Enter a closure validation note.'
    return
  }
  if (status.value === 'accepted' && (!decisionType.value || !decisionExpiryDate.value)) {
    error.value = 'An acceptance requires a decision type and an expiry date.'
    return
  }
  emit('save', {
    status: status.value,
    assignee: owner.value || null,
    target_date: targetDate.value || null,
    decision: decisionType.value || null,
    decision_at: decisionExpiryDate.value || null,
    notes: managementNotes.value || null,
    history_note: historyNote.value || null,
  })
}

/**
 * Records a follow-up as a dated entry in the history of this finding.
 *
 * The note is the whole payload, and the API stores it trimmed and refuses an
 * empty one: the refusal happens here, on the field the person is looking at,
 * instead of after a request that cannot succeed.
 */
function saveFollowUp(): void {
  followUpError.value = ''
  const note = followUpNote.value.trim()
  if (!note) {
    followUpError.value = 'Enter a follow-up note.'
    return
  }
  emit('followup', note)
}

function fieldLabel(value: string): string {
  const fieldLabels: Record<string, string> = {
    code: 'Code',
    score: 'Score',
    severity: 'Severity',
    recommendation: 'Recommendation',
    service_version: 'Service version',
  }
  // The extracted fields are customer-defined (PP-13), so an unknown key is
  // humanized: a stored key is never drawn as a label.
  return fieldLabels[value] ?? humanizeKey(value)
}

function visibleCode(fields: Record<string, unknown>, stableKey: string): string {
  return typeof fields['code'] === 'string' ? fields['code'] : stableKey
}

function visibleEventType(value: string): string {
  const eventLabels: Record<string, string> = {
    followup: 'Follow-up',
    status: 'Status change',
    assignment: 'Assignment',
    decision: 'Decision',
    note: 'Note',
  }
  return eventLabels[value] ?? value
}

/**
 * The actor of a history event.
 *
 * The API exposes the actor display name beside the actor id. When the name is
 * missing, the actor is the deleted user: a raw id is never shown.
 */
function visibleActorName(event: HistoryEvent): string {
  return event.user_name ? event.user_name : 'Deleted user'
}

/** The title of a group of events: what the action changed. */
function historyGroupTitle(group: HistoryGroup): string {
  const types = new Set(group.events.map((event) => event.type))
  if (types.size > 1) return 'Management changes'
  return visibleEventType(group.events[0].type)
}

/** The change that an event records. */
function visibleHistoryChange(event: HistoryEvent): string {
  if (event.type === 'decision') return 'Decision updated'
  if (event.type === 'assignment') return 'Owner or target date updated'
  if (event.type === 'note') return 'Management note added'
  return visibleEventType(event.type)
}

/** The exact moment of an event, not only its date. */
function exactTimestamp(value: string): string {
  return new Date(value).toLocaleString('en-US')
}

function visibleDecision(value: string): string {
  return decisionOptions.find((option) => option.value === value)?.text ?? value
}

function evidencePages(evidence: Record<string, unknown>): string {
  const pages = evidence['pages']
  return Array.isArray(pages) ? pages.join(', ') : '—'
}

function evidenceQuote(evidence: Record<string, unknown>): string | null {
  const quote = evidence['quote']
  return typeof quote === 'string' ? quote : null
}
</script>

<template>
  <Dialog
    :open="open"
    :title="detail?.risk.title ?? 'Vulnerability'"
    width="wide"
    @close="emit('close')"
  >
    <template v-if="detail">
      <div class="space-y-5">
        <p
          v-if="confirmation"
          class="border-l-[3px] border-success bg-surface-2 p-3 text-sm text-success-text"
          role="status"
        >
          {{ confirmation }}
        </p>
        <section
          aria-labelledby="risk-details"
          class="space-y-2"
        >
          <h3
            id="risk-details"
            class="text-sm font-semibold text-text"
          >
            Vulnerability details
          </h3>
          <p class="text-xs text-text-3">
        {{ detail.risk.document_name }} · {{ visibleCode(detail.risk.data, detail.risk.key) }}
          </p>
          <p
            v-if="detail.risk.description"
            class="text-sm text-text-2"
          >
            {{ detail.risk.description }}
          </p>
          <p
            v-if="detail.risk.confidence"
            class="text-xs text-text-3"
          >
            Confidence: {{ confidenceLabel(detail.risk.confidence) }}
          </p>
          <div
            v-if="detail.risk.evidence"
            class="border-l-2 border-border pl-3"
          >
            <p class="text-xs font-semibold text-text-3">
              Evidence · pages {{ evidencePages(detail.risk.evidence) }}
            </p>
            <blockquote
              v-if="evidenceQuote(detail.risk.evidence)"
              class="mt-1 text-sm text-text-2"
            >
              {{ evidenceQuote(detail.risk.evidence) }}
            </blockquote>
          </div>
          <dl class="grid grid-cols-1 gap-2 border-l-2 border-border pl-3 sm:grid-cols-2">
            <div
              v-for="(value, fieldKey) in detail.risk.data"
              :key="fieldKey"
            >
              <dt class="text-xs capitalize text-text-3">
                {{ fieldLabel(String(fieldKey)) }}
              </dt>
              <dd class="text-sm text-text-2">
                {{ Array.isArray(value) ? value.join(', ') : String(value ?? '—') }}
              </dd>
            </div>
          </dl>
          <p
            v-if="!detail.risk.detected_in_analysis"
            class="text-xs text-warning-text"
            role="status"
          >
            This vulnerability was not found in the latest analysis. Its management history is preserved.
          </p>
        </section>

        <section
          class="space-y-3 border-t border-border pt-4"
          aria-labelledby="risk-management"
        >
          <h3
            id="risk-management"
            class="text-sm font-semibold text-text"
          >
            Vulnerability management
          </h3>
          <template v-if="editable">
            <p class="text-sm text-text-3">
              Update the status, owner, or dates, then save your changes. The owner can be anyone in your organization and does not need an account.
            </p>
            <div class="grid grid-cols-1 gap-3 md:grid-cols-2">
              <SelectField
                v-model="status"
                label="Status"
                :options="STATUS_OPTIONS"
              />
              <TextField
                v-model="owner"
                label="Owner"
              />
              <label class="flex flex-col gap-1 text-sm font-semibold text-text-2">
                Remediation target date
                <input
                  v-model="targetDate"
                  type="date"
                  class="h-8 border border-control-border bg-background px-2 text-text"
                >
              </label>
              <SelectField
                v-model="decisionType"
                label="Decision"
                :options="decisionOptions"
                placeholder="No decision"
              />
              <label class="flex flex-col gap-1 text-sm font-semibold text-text-2">
                Decision expiry date
                <input
                  v-model="decisionExpiryDate"
                  type="date"
                  class="h-8 border border-control-border bg-background px-2 text-text"
                >
              </label>
              <TextAreaField
                v-model="managementNotes"
                class="md:col-span-2"
                label="Ongoing management notes"
                help="Persistent notes kept on this vulnerability. They are separate from dated history entries."
              />
              <TextAreaField
                v-model="historyNote"
                class="md:col-span-2"
                label="History note for these changes (optional)"
                help="This note is added to the history when you save a status, owner, date, or decision change."
              />
            </div>
            <p
              v-if="error"
              class="text-sm text-error-text"
              role="alert"
            >
              {{ error }}
            </p>
            <Button
              variant="primary"
              :disabled="saving ?? false"
              @click="saveChanges"
            >
              Save management changes
            </Button>
          </template>
          <dl
            v-else
            class="grid grid-cols-2 gap-2 text-sm"
          >
            <dt class="text-text-3">
              Status
            </dt><dd class="text-text">
              {{ statusLabel(detail.risk.status) }}
            </dd>
            <dt class="text-text-3">
              Owner
            </dt><dd class="text-text">
              {{ detail.risk.assignee ?? 'Unassigned' }}
            </dd>
            <dt class="text-text-3">
              Target date
            </dt><dd class="text-text">
              {{ detail.risk.target_date ?? '—' }}
            </dd>
            <dt class="text-text-3">
              Decision
            </dt><dd class="text-text">
              {{ detail.risk.decision ? visibleDecision(detail.risk.decision) : '—' }}
            </dd>
          </dl>
        </section>

        <section
          v-if="editable"
          class="space-y-3 border-t border-border pt-4"
          aria-labelledby="risk-followup"
        >
          <h3
            id="risk-followup"
            class="text-sm font-semibold text-text"
          >
            Record a follow-up
          </h3>
          <p class="text-sm text-text-3">
            Record what happened without leaving this finding: the follow-up is saved as a dated entry in the history below.
          </p>
          <TextAreaField
            v-model="followUpNote"
            label="Follow-up note"
            help="A follow-up is a dated entry in the history of this vulnerability. It is saved as written and is not edited later."
            :rows="4"
            :error="followUpError"
          />
          <Button
            variant="secondary"
            :disabled="followUpSaving ?? false"
            @click="saveFollowUp"
          >
            Save follow-up
          </Button>
        </section>

        <section
          class="space-y-2 border-t border-border pt-4"
          aria-labelledby="risk-history"
        >
          <h3
            id="risk-history"
            class="text-sm font-semibold text-text"
          >
            History
          </h3>
          <p
            v-if="groupedHistory.length === 0"
            class="text-sm text-text-3"
          >
            No activity recorded.
          </p>
          <template v-else>
            <div
              class="flex flex-wrap gap-2"
              role="group"
              aria-label="Filter history"
            >
              <button
                v-for="option in historyFilterOptions"
                :key="option.value"
                type="button"
                class="h-8 border px-3 text-sm"
                :class="historyFilter === option.value
                  ? 'border-primary bg-primary-subtle text-text'
                  : 'border-control-border bg-surface-2 text-text-3 hover:text-text'"
                :aria-pressed="historyFilter === option.value"
                @click="historyFilter = option.value"
              >
                {{ option.text }}
              </button>
            </div>
            <p
              v-if="filteredHistory.length === 0"
              class="text-sm text-text-3"
            >
              No history entries match this filter.
            </p>
            <ol
              v-if="filteredHistory.length > 0"
              class="relative space-y-0 pl-5 before:absolute before:bottom-3 before:left-[7px] before:top-3 before:w-px before:bg-border"
            >
              <li
                v-for="group in visibleHistory"
                :key="group.id"
                class="relative border-b border-border py-3 first:pt-1 last:border-b-0 last:pb-1"
              >
                <svg
                  class="absolute -left-[19px] top-4 h-2 w-2"
                  viewBox="0 0 8 8"
                  aria-hidden="true"
                >
                  <circle
                    class="fill-surface stroke-primary"
                    cx="4"
                    cy="4"
                    r="3.5"
                    stroke-width="1"
                  />
                </svg>
                <div class="border border-border bg-surface-2 p-3">
                  <div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
                    <p class="text-sm font-semibold text-text">
                      {{ historyGroupTitle(group) }}
                    </p>
                    <p class="text-xs text-text-3">
                      {{ visibleActorName(group.events[0]) }}
                      <span aria-hidden="true"> · </span>
                      <time
                        :datetime="group.events[0].created_at"
                        :title="group.events[0].created_at"
                      >
                        {{ exactTimestamp(group.events[0].created_at) }}
                      </time>
                    </p>
                  </div>
                  <ul
                    v-if="group.events.length > 1"
                    class="mt-2 space-y-1 text-sm text-text-2"
                  >
                    <li
                      v-for="event in group.events"
                      :key="event.id"
                      class="flex flex-wrap items-center gap-2"
                    >
                      <template v-if="event.type === 'status' && event.previous_status && event.new_status">
                        <span>{{ visibleHistoryChange(event) }}:</span>
                        <span class="border border-control-border bg-surface px-2 py-1">
                          {{ statusLabel(event.previous_status) }}
                        </span>
                        <span
                          aria-hidden="true"
                          class="text-text-3"
                        >→</span>
                        <span class="border border-primary bg-primary-subtle px-2 py-1">
                          {{ statusLabel(event.new_status) }}
                        </span>
                      </template>
                      <span v-else>{{ visibleHistoryChange(event) }}</span>
                    </li>
                  </ul>
                  <div
                    v-else-if="group.events[0].type === 'status' && group.events[0].previous_status && group.events[0].new_status"
                    class="mt-2 flex flex-wrap items-center gap-2 text-sm font-semibold text-text"
                  >
                    <span class="border border-control-border bg-surface px-2 py-1">
                      {{ statusLabel(group.events[0].previous_status) }}
                    </span>
                    <span
                      aria-hidden="true"
                      class="text-text-3"
                    >→</span>
                    <span class="border border-primary bg-primary-subtle px-2 py-1">
                      {{ statusLabel(group.events[0].new_status) }}
                    </span>
                  </div>
                  <p
                    v-else-if="group.events[0].type !== 'followup' && group.events[0].type !== 'note'"
                    class="mt-1 text-sm text-text-2"
                  >
                    {{ visibleHistoryChange(group.events[0]) }}
                  </p>
                  <blockquote
                    v-if="group.events[0].note"
                    class="mt-2 border-l-2 border-border bg-background px-3 py-2 text-sm whitespace-pre-wrap text-text-2"
                  >
                    {{ group.events[0].note }}
                  </blockquote>
                </div>
              </li>
            </ol>
            <Button
              v-if="filteredHistory.length > 5"
              variant="ghost"
              @click="showFullHistory = !showFullHistory"
            >
              {{ showFullHistory ? 'Show fewer entries' : `View full history (${filteredHistory.length - 5} older)` }}
            </Button>
          </template>
        </section>
      </div>
    </template>
  </Dialog>
</template>
