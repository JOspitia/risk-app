<script setup lang="ts">
/**
 * Attention list.
 *
 * One row per finding that needs a decision (section 11.1 of
 * `docs/FRONTEND-ARCHITECTURE.md`). A row carries what the decision needs and
 * nothing else: the finding, its report, the status, the owner, the deadline
 * with its countdown, and the next action.
 *
 * The urgency rule and the next action live in `@/shared/attention`; this
 * component only chooses the colors, because the rule belongs in one place and
 * the palette belongs to the view.
 */
import { computed } from 'vue'

import { deadlineContext, nextAction } from '@/shared/attention'
import type { DeadlineTone } from '@/shared/attention'
import { statusLabel } from '@/shared/labels'
import type { Risk } from '@/services/risks'

const props = withDefaults(
  defineProps<{
    /** The findings that need attention, in the order the API returns them. */
    items: Risk[]
    /** Whether the severity as reported is shown. */
    showSeverity?: boolean
    /** What the reader sees when there is nothing to attend. */
    emptyText?: string
  }>(),
  {
    showSeverity: false,
    emptyText: 'No vulnerabilities need attention.',
  },
)

/** A row with everything it draws already decided. */
type AttentionRow = {
  id: string
  code: string
  title: string
  report: string
  status: string
  owner: string
  deadline: string
  tone: DeadlineTone
  action: string
  severity: string | null
  to: { path: string; query: { document_id: string; risk_id: string } }
}

/**
 * The code the reader sees: the code the report declares, or the key when the
 * key is readable. A key shaped like a UUID is an internal identifier, and an
 * internal identifier is never drawn on a reading surface (ADR-79).
 */
function visibleCode(item: Risk): string {
  const code = item.data['code']
  if (typeof code === 'string' && code.trim()) return code
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(item.key) ? 'Finding' : item.key
}

/** The severity as reported. It does not set the priority. */
function visibleSeverity(item: Risk): string | null {
  const value = item.data['severity']
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

const rows = computed<AttentionRow[]>(() => {
  // One day for the whole list, so every countdown of a render agrees.
  const today = new Date()
  return props.items.map((item) => {
    const deadline = deadlineContext(item.target_date, item.overdue, today)
    return {
      id: item.id,
      code: visibleCode(item),
      title: item.title,
      report: item.document_name,
      status: statusLabel(item.status),
      owner: item.assignee ?? 'Unassigned',
      deadline: deadline.text,
      tone: deadline.tone,
      action: nextAction(item, today),
      severity: visibleSeverity(item),
      to: { path: '/risks', query: { document_id: item.document_id, risk_id: item.id } },
    }
  })
})

/** The 2 px left border that marks how urgent the deadline is. */
function borderClass(tone: DeadlineTone): string {
  if (tone === 'critical') return 'border-error'
  if (tone === 'warning') return 'border-warning'
  return 'border-border'
}

/** The color of the deadline sentence. */
function deadlineClass(tone: DeadlineTone): string {
  if (tone === 'critical') return 'text-error-text'
  if (tone === 'warning') return 'text-warning-text'
  return 'text-text-3'
}
</script>

<template>
  <p
    v-if="rows.length === 0"
    class="text-sm text-text-3"
  >
    {{ emptyText }}
  </p>
  <ul
    v-else
    class="divide-y divide-border"
  >
    <li
      v-for="row in rows"
      :key="row.id"
      class="border-l-2 py-3 pl-3"
      :class="borderClass(row.tone)"
    >
      <!--
        Two columns: what the finding is on the left, what has to happen and
        when on the right. The reader scans the deadline column without
        reading the finding. Below the `md` breakpoint the columns stack.
      -->
      <div class="grid gap-x-6 gap-y-1 md:grid-cols-[minmax(0,1fr)_auto]">
        <div>
          <RouterLink
            :to="row.to"
            class="text-sm font-medium text-link hover:underline"
          >{{ row.code }} · {{ row.title }}</RouterLink>
          <p class="mt-1 text-xs break-words text-text-3">
            {{ row.report }} · {{ row.status }} · {{ row.owner }}
          </p>
          <p
            v-if="showSeverity && row.severity"
            class="mt-1 text-xs text-text-3"
          >
            Severity as reported: {{ row.severity }}
          </p>
        </div>

        <div class="md:text-right">
          <p
            class="text-xs font-semibold"
            :class="deadlineClass(row.tone)"
          >
            {{ row.deadline }}
          </p>
          <RouterLink
            :to="row.to"
            class="mt-1 inline-block text-sm font-medium text-link hover:underline"
          >{{ row.action }}</RouterLink>
        </div>
      </div>
    </li>
  </ul>
</template>
