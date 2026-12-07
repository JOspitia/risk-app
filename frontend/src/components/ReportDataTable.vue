<script setup lang="ts">
/**
 * The rows behind the number of a widget (S5).
 *
 * The widget shows a count; this table shows the findings that produced it,
 * so the reader can check the number without leaving the report. The panel
 * says when the answer was cut, because a cut list is not the whole list.
 *
 * The table is the one of the design system: `DataTable` draws the frame and
 * the loading state, `TableColumn` draws every cell, and `StatusBadge` draws
 * the status. A table in the report and a table in the risk list are the same
 * component, not two similar ones (principle 4 of section 2 of
 * `docs/FRONTEND-ARCHITECTURE.md`).
 */
import DataTable from '@/components/DataTable.vue'
import EmptyState from '@/components/EmptyState.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import TableColumn from '@/components/TableColumn.vue'
import type { WidgetRow } from '@/services/metrics'
import { statusLabel } from '@/shared/labels'

const props = defineProps<{
  /** The rows the backend answered with. */
  rows: WidgetRow[]
  /** Whether the rows are being loaded. */
  loading: boolean
  /** Whether the backend cut the answer. */
  truncated: boolean
  /** The accessible name of the table: the widget it belongs to. */
  title: string
}>()

/** The tone of a status badge: the same mapping the risk list uses. */
function statusTone(value: string): 'success' | 'warning' | 'error' | 'info' | 'neutral' {
  if (value === 'closed') return 'success'
  if (value === 'accepted') return 'info'
  if (value === 'open') return 'warning'
  if (value === 'in_remediation') return 'info'
  return 'neutral'
}

/** An absent value is an em dash: an empty cell reads as an omission. */
function optionalText(value: string | null): string {
  if (value === null || value.trim() === '') return '—'
  return value
}

/** A date the reader can read; an absent or unreadable one is an em dash. */
function readableDate(value: string | null): string {
  if (value === null || value.trim() === '') return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString()
}

/** A score is a number; an absent one is an em dash. */
function readableScore(value: number | null): string {
  return value === null ? '—' : String(value)
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <InlineNotice
      v-if="truncated"
      tone="warning"
      message="Only the first rows are shown. The list behind this number is longer."
    />

    <DataTable
      :accessible-title="props.title"
      :loading="loading"
    >
      <thead>
        <tr>
          <TableColumn header>Key</TableColumn>
          <TableColumn header>Title</TableColumn>
          <TableColumn header>Status</TableColumn>
          <TableColumn header>Owner</TableColumn>
          <TableColumn header>Target date</TableColumn>
          <TableColumn header>Service</TableColumn>
          <TableColumn
            header
            alignment="right"
          >Score</TableColumn>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in rows"
          :key="row.id"
        >
          <TableColumn scope="row">
            <span class="font-mono">{{ row.key }}</span>
          </TableColumn>
          <TableColumn>{{ row.title }}</TableColumn>
          <TableColumn>
            <StatusBadge
              :text="statusLabel(row.status)"
              :tone="statusTone(row.status)"
            />
          </TableColumn>
          <TableColumn>{{ optionalText(row.assignee) }}</TableColumn>
          <TableColumn>{{ readableDate(row.target_date) }}</TableColumn>
          <TableColumn>{{ optionalText(row.service) }}</TableColumn>
          <TableColumn alignment="right">{{ readableScore(row.score) }}</TableColumn>
        </tr>
      </tbody>
    </DataTable>

    <EmptyState
      v-if="!loading && rows.length === 0"
      title="There is no data behind this number"
      text="The widget counts no finding with the data configuration it has. Change the metric, the filters, or the period of the widget to see its rows."
    />
  </div>
</template>
