<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/components/Button.vue'
import EmptyState from '@/components/EmptyState.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import Loading from '@/components/Loading.vue'
import Panel from '@/components/Panel.vue'
import { getRiskSummary } from '@/services/risks'
import type { RiskSummary } from '@/services/risks'
import { usePermissionsStore } from '@/stores/permissions'

const permissions = usePermissionsStore()
const router = useRouter()
const resumen = ref<RiskSummary | null>(null)
const loading = ref(true)
const error = ref('')

const canViewPortfolio = computed(() => permissions.has('documents.view'))
const canCreateReport = computed(() => permissions.has('documents.analyze'))
const nextAction = computed(() => {
  if (resumen.value?.requiring_attention.length) return 'Review attention items'
  if (resumen.value?.by_pentest.length) return 'Review the portfolio'
  return 'Create a report'
})

async function loadSummary(): Promise<void> {
  if (!canViewPortfolio.value) {
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    resumen.value = await getRiskSummary()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load the portfolio.'
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await permissions.load()
  await loadSummary()
})

function goToRisks(query: Record<string, string> = {}): void {
  void router.push({ path: '/risks', query })
}

function performNextAction(): void {
  if (resumen.value?.requiring_attention.length) {
    goToRisks({ status: 'open' })
  } else if (resumen.value?.by_pentest.length) {
    void router.push('/reports')
  } else if (canCreateReport.value) {
    void router.push('/documents/new')
  }
}

function visibleStatus(status: string): string {
  const etiquetas: Record<string, string> = {
    open: 'Open',
    in_remediation: 'In remediation',
    pending_retest: 'Pending retest',
    pending_validation: 'Pending validation',
    accepted: 'Accepted',
    closed: 'Closed',
  }
  return etiquetas[status] ?? status
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Portfolio overview
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Reports and items requiring attention.
        </p>
      </div>
      <Button
        v-if="canCreateReport"
        variante="primary"
        @click="router.push('/documents/new')"
      >
        New report
      </Button>
    </header>

    <InlineNotice
      v-if="error"
      tone="error"
      :message="error"
    />
    <Button
      v-if="error"
      variante="secundario"
      @click="loadSummary"
    >
      Retry
    </Button>
    <Loading v-if="loading" />
    <template v-else-if="canViewPortfolio && resumen">
      <Panel title="Portfolio by report">
        <EmptyState
          v-if="resumen.by_pentest.length === 0"
          title="No reports in the portfolio"
          text="Create a report to start tracking findings."
        >
          <Button
            v-if="canCreateReport"
            variante="primary"
            @click="router.push('/documents/new')"
          >
            New report
          </Button>
        </EmptyState>
        <ul
          v-else
          class="divide-y divide-border"
        >
          <li
            v-for="reporte in resumen.by_pentest"
            :key="reporte.document_id"
            class="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
          >
            <div>
              <RouterLink
                class="font-medium text-enlace hover:underline"
                  :to="{ path: '/risks', query: { document_id: reporte.document_id } }"
              >{{ reporte.service || 'Service not specified' }} · {{ reporte.service_version || 'Version not specified' }}</RouterLink>
              <p class="text-sm text-text-2">
                {{ reporte.evaluation_name }} · {{ reporte.total_vulnerabilities }} findings
              </p>
              <p class="text-xs text-text-3">
                Owner: {{ reporte.owner || 'Unassigned' }}
              </p>
            </div>
            <ul
              class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-text-3"
              aria-label="Finding counts by status"
            >
              <li
                v-for="(cantidad, status) in reporte.by_status"
                :key="status"
              >
                {{ visibleStatus(String(status)) }}: {{ cantidad }}
              </li>
            </ul>
          </li>
        </ul>
      </Panel>

      <div class="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(16rem,1fr)]">
        <Panel title="Needs attention">
          <EmptyState
            v-if="resumen.requiring_attention.length === 0"
            title="Nothing needs attention"
          />
          <ul
            v-else
            class="divide-y divide-border"
          >
            <li
              v-for="item in resumen.requiring_attention"
              :key="item.id"
              class="flex items-center justify-between gap-3 py-2"
            >
              <div class="min-w-0">
                <RouterLink
                  class="text-sm font-medium text-enlace hover:underline"
                  :to="{ path: '/risks', query: { document_id: item.document_id, risk_id: item.id } }"
                >{{ item.title }}</RouterLink>
                <p class="truncate text-xs text-text-3">
                  {{ item.document_name }} · {{ item.assignee ?? 'Unassigned' }}
                </p>
              </div>
              <span
                v-if="item.overdue"
                class="shrink-0 text-xs font-medium text-error-text"
              >Overdue</span>
            </li>
          </ul>
        </Panel>

        <Panel title="Next action">
          <p class="text-base font-medium text-text">
            {{ nextAction }}
          </p>
          <Button
            class="mt-3"
            variante="secundario"
            @click="performNextAction"
          >
            {{ nextAction }}
          </Button>
        </Panel>
      </div>
    </template>
    <EmptyState
      v-else-if="!canViewPortfolio"
      title="Portfolio access is unavailable"
    />
    <EmptyState
      v-else
      title="No portfolio summary available"
    />
  </div>
</template>
