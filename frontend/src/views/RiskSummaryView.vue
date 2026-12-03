<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import Panel from '@/components/Panel.vue'
import MetricCard from '@/components/MetricCard.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
import RiskPortfolioSummaryView from '@/views/RiskPortfolioSummaryView.vue'
import { getRiskSummary } from '@/services/risks'
import type { RiskSummary } from '@/services/risks'

const resumen = ref<RiskSummary | null>(null)
const loading = ref(true)
const error = ref('')
const router = useRouter()

onMounted(async () => {
  try {
    resumen.value = await getRiskSummary()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load the vulnerability summary.'
  } finally {
    loading.value = false
  }
})

function goToRisks(status?: string): void {
  void router.push({ path: '/risks', query: status ? { status } : {} })
}

const statusLabels: Record<string, string> = {
  open: 'Open',
  in_remediation: 'In remediation',
  pending_retest: 'Pending retest',
  pending_validation: 'Pending validation',
  accepted: 'Accepted',
  closed: 'Closed',
}

function visibleStatus(value: string): string {
  return statusLabels[value] ?? value
}

function visibleCode(risk: RiskSummary['requiring_attention'][number]): string {
  const code = risk.data['code']
  if (typeof code === 'string') return code
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(risk.key) ? 'Finding' : risk.key
}

/** The deadline context of an item that needs attention. */
function deadlineContext(risk: RiskSummary['requiring_attention'][number]): {
  text: string
  class: string
} {
  if (!risk.target_date) {
    return { text: 'Follow-up required · No target date', class: 'text-text-3' }
  }

  const [year, month, day] = risk.target_date.split('-').map(Number)
  const targetDate = Date.UTC(year ?? 0, (month ?? 1) - 1, day ?? 1)
  const today = new Date()
  const todayUtc = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate())
  const days = Math.round((targetDate - todayUtc) / 86_400_000)
  const visibleDate = new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeZone: 'UTC',
  }).format(new Date(targetDate))

  if (risk.overdue) {
    return { text: `Overdue by ${Math.abs(days)} days · ${visibleDate}`, class: 'text-error-text' }
  }
  if (days === 0) {
    return { text: `Due today · ${visibleDate}`, class: 'text-error-text' }
  }
  if (days <= 7) {
    return { text: `Due in ${days} days · ${visibleDate}`, class: 'text-error-text' }
  }
  if (days <= 30) {
    return { text: `Due in ${days} days · ${visibleDate}`, class: 'text-warning-text' }
  }
  return { text: `Due in ${days} days · ${visibleDate}`, class: 'text-text-2' }
}

/** The severity as it was reported. It does not set the priority. */
function visibleSeverity(data: Record<string, unknown>): string | null {
  const value = data['severity'] ?? data['severidad']
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

function deadlineBorder(risk: RiskSummary['requiring_attention'][number]): string {
  const className = deadlineContext(risk).class
  if (className === 'text-error-text') return 'border-error'
  if (className === 'text-warning-text') return 'border-warning'
  return 'border-border'
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Vulnerability summary
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Current status of findings and items requiring attention.
        </p>
      </div>
      <Button
        variant="secondary"
        @click="goToRisks()"
      >
        View all vulnerabilities
      </Button>
    </header>
    <VulnerabilityNavigation />
    <p
      v-if="error"
      class="border border-error bg-error-subtle p-3 text-sm text-error-text"
      role="alert"
    >
      {{ error }}
    </p>
    <Loading v-if="loading" />
    <template v-else-if="resumen">
      <RiskPortfolioSummaryView :summary="resumen" />
      <section
        class="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4"
        aria-label="Current status indicators"
      >
        <MetricCard
          label="Open vulnerabilities"
          :value="resumen.open"
          description="Current status"
        />
        <MetricCard
          label="Overdue"
          :value="resumen.overdue"
          description="Target date has passed"
        />
        <MetricCard
          label="Pending follow-ups"
          :value="resumen.pending_follow_ups"
          description="No follow-up recorded this month"
        />
        <MetricCard
          label="Active acceptances"
          :value="resumen.current_acceptances"
          description="Decision is still valid"
        />
      </section>
      <Panel title="Needs attention">
        <p class="mb-2 text-xs text-text-3">
          Ordered by overdue status and nearest remediation target. Severity is shown as reported and does not determine priority.
        </p>
        <p
          v-if="resumen.requiring_attention.length === 0"
          class="text-sm text-text-3"
        >
          No vulnerabilities need attention.
        </p>
        <ul
          v-else
          class="divide-y divide-border"
        >
          <li
            v-for="risk in resumen.requiring_attention"
            :key="risk.id"
            class="flex items-start justify-between gap-3 border-l-2 py-3 pl-3"
            :class="deadlineBorder(risk)"
          >
            <div>
              <RouterLink
                :to="{ path: '/risks', query: { document_id: risk.document_id, risk_id: risk.id } }"
                class="text-sm font-medium text-enlace hover:underline"
              >
                {{ visibleCode(risk) }} · {{ risk.title }}
              </RouterLink>
              <p class="mt-1 text-xs text-text-3">
                {{ risk.document_name }} · {{ visibleStatus(risk.status) }} · {{ risk.assignee ?? 'Unassigned' }}
              </p>
              <p
                class="mt-1 text-xs font-semibold"
                :class="deadlineContext(risk).class"
              >
                {{ deadlineContext(risk).text }}
              </p>
              <p
                v-if="visibleSeverity(risk.data)"
                class="mt-1 text-xs text-text-3"
              >
                Severity as reported: {{ visibleSeverity(risk.data) }}
              </p>
            </div>
            <span
              v-if="risk.overdue"
              class="text-xs font-medium text-error-text"
            >Overdue</span>
          </li>
        </ul>
      </Panel>
    </template>
    <p
      v-else
      class="text-sm text-text-3"
    >
      No vulnerability summary was received.
    </p>
  </div>
</template>
