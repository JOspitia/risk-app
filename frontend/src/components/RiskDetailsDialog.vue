<script setup lang="ts">
import { ref, watch } from 'vue'

import Button from '@/components/Button.vue'
import TextAreaField from '@/components/TextAreaField.vue'
import SelectField from '@/components/SelectField.vue'
import TextField from '@/components/TextField.vue'
import Dialog from '@/components/Dialog.vue'
import { confidenceLabel } from '@/shared/confidence'
import type { RiskManagementChanges, RiskDetails } from '@/services/risks'

const props = defineProps<{
  open: boolean
  detail: RiskDetails | null
  editable: boolean
  saving?: boolean
  confirmation?: string
}>()

const emit = defineEmits<{
  close: []
  save: [changes: RiskManagementChanges]
}>()

const status = ref('open')
const owner = ref('')
const targetDate = ref('')
const decisionType = ref('')
const decisionExpiryDate = ref('')
const managementNotes = ref('')
const historyNote = ref('')
const error = ref('')

const statusOptions = [
  { value: 'open', text: 'Open' },
  { value: 'in_remediation', text: 'In remediation' },
  { value: 'pending_retest', text: 'Pending retest' },
  { value: 'pending_validation', text: 'Pending validation' },
  { value: 'accepted', text: 'Accepted' },
  { value: 'closed', text: 'Closed' },
]
const decisionOptions = [
  { value: 'acceptance', text: 'Acceptance' },
  { value: 'exception', text: 'Exception' },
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

function fieldLabel(value: string): string {
  const fieldLabels: Record<string, string> = {
    code: 'Code',
    puntaje: 'Score',
    score: 'Score',
    severidad: 'Severity',
    severity: 'Severity',
    recomendacion: 'Recommendation',
    recommendation: 'Recommendation',
    service_version: 'Service version',
  }
  return fieldLabels[value] ?? value.replaceAll('_', ' ')
}

function visibleCode(fields: Record<string, unknown>, stableKey: string): string {
  return typeof fields['code'] === 'string' ? fields['code'] : stableKey
}

function visibleEventType(value: string): string {
  const eventLabels: Record<string, string> = {
    follow_up: 'Follow-up',
    status: 'Status change',
    assignment: 'Assignment',
    decision: 'Decision',
    note: 'Note',
  }
  return eventLabels[value] ?? value
}

function visibleStatus(value: string): string {
  return statusOptions.find((option) => option.value === value)?.text ?? value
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
    width="amplio"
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
                :options="statusOptions"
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
              variante="primary"
              :disabled="saving"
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
              {{ visibleStatus(detail.risk.status) }}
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
            v-if="detail.history.length === 0"
            class="text-sm text-text-3"
          >
            No activity recorded.
          </p>
          <ol
            v-else
            class="space-y-2"
          >
            <li
              v-for="event in detail.history"
              :key="event.id"
              class="border-l-2 border-border pl-3"
            >
              <p class="text-sm text-text">
                {{ visibleEventType(event.type) }} · {{ event.note ?? '' }}
              </p>
              <p class="text-xs text-text-3">
                User: {{ event.user_id ?? 'Deleted user' }}
              </p>
              <time class="text-xs text-text-3">{{ new Date(event.created_at).toLocaleString('en-US') }}</time>
            </li>
          </ol>
        </section>
      </div>
    </template>
  </Dialog>
</template>
