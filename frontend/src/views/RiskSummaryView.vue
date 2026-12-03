<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import Loading from '@/components/Loading.vue'
import Panel from '@/components/Panel.vue'
import MetricCard from '@/components/MetricCard.vue'
import Button from '@/components/Button.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
import { getRiskSummary, listRisks } from '@/services/risks'
import type { Risk, RiskSummary } from '@/services/risks'

const resumen = ref<RiskSummary | null>(null)
const loading = ref(true)
const error = ref('')
const router = useRouter()
const findingsByPentest = ref<Record<string, Risk[]>>({})
const loadingPentestId = ref<string | null>(null)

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
  void router.push({ path: '/risks', query: status ? { status: status } : {} })
}

function visibleStatus(value: string): string {
  const etiquetas: Record<string, string> = {
    abierta: 'Open',
    en_remediacion: 'In remediation',
    pendiente_retest: 'Pending retest',
    pendiente_validacion: 'Pending validation',
    aceptada: 'Accepted',
    cerrada: 'Closed',
    open: 'Open',
    in_remediation: 'In remediation',
    pending_retest: 'Pending retest',
    pending_validation: 'Pending validation',
    accepted: 'Accepted',
    closed: 'Closed',
  }
  return etiquetas[value] ?? value
}

async function togglePentestFindings(documentId: string): Promise<void> {
  if (findingsByPentest.value[documentId]) {
    const next = { ...findingsByPentest.value }
    delete next[documentId]
    findingsByPentest.value = next
    return
  }
  loadingPentestId.value = documentId
  try {
    const result = await listRisks({ documentId, size: 100 })
    findingsByPentest.value = { ...findingsByPentest.value, [documentId]: result.items }
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load pentest vulnerabilities.'
  } finally {
    loadingPentestId.value = null
  }
}

function visibleCode(data: Record<string, unknown>, key: string): string {
  if (typeof data['code'] === 'string') return data['code']
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(key) ? 'Finding' : key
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
      <Panel title="Pentests by service and version">
        <p
          v-if="resumen.by_pentest.length === 0"
          class="text-sm text-text-3"
        >
          No pentests with vulnerabilities are available.
        </p>
        <div
          v-else
          class="divide-y divide-border"
        >
          <article
            v-for="pentest in resumen.by_pentest"
            :key="pentest.document_id"
            class="py-3"
          >
            <RouterLink
              class="font-medium text-enlace hover:underline"
               :to="{ path: '/risks', query: { document_id: pentest.document_id } }"
            >{{ pentest.service || 'Service not specified' }} · {{ pentest.service_version || 'Version not specified' }}</RouterLink>
            <p class="text-sm text-text-2">
              {{ pentest.evaluation_name }} · {{ pentest.total_vulnerabilities }} vulnerabilities · Owner: {{ pentest.owner || 'Unassigned' }}
            </p>
            <p class="text-xs text-text-3">
              {{ pentest.due_date ? `Expires ${pentest.due_date}` : 'No expiration date set' }}
            </p>
            <ul class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-3">
              <li
                v-for="(cantidad, status) in pentest.by_status"
                :key="status"
              >
                {{ visibleStatus(status) }}: {{ cantidad }}
              </li>
            </ul>
            <Button
              class="mt-3"
              variante="fantasma"
              :disabled="loadingPentestId === pentest.document_id"
              @click="togglePentestFindings(pentest.document_id)"
            >
              {{ loadingPentestId === pentest.document_id
                ? 'Loading vulnerabilities…'
                : findingsByPentest[pentest.document_id]
                  ? 'Hide vulnerabilities'
                  : 'Show vulnerabilities' }}
            </Button>
            <ul
              v-if="findingsByPentest[pentest.document_id]"
              class="mt-2 divide-y divide-border border-t border-border"
            >
              <li
                v-for="risk in findingsByPentest[pentest.document_id]"
                :key="risk.id"
                class="py-2"
              >
                <RouterLink
                  class="text-sm text-enlace hover:underline"
                  :to="{ path: '/risks', query: { document_id: pentest.document_id, risk_id: risk.id } }"
                >
                  {{ visibleCode(risk.data, risk.key) }} · {{ risk.title }}
                </RouterLink>
              </li>
              <li
                v-if="findingsByPentest[pentest.document_id]?.length === 0"
                class="py-2 text-sm text-text-3"
              >
                No vulnerabilities found in this pentest.
              </li>
            </ul>
          </article>
        </div>
      </Panel>
      <div class="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Panel title="Needs attention">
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
              class="flex items-start justify-between gap-3 py-3"
            >
              <div>
                <RouterLink
                  :to="{ path: '/risks', query: { document_id: risk.document_id, risk_id: risk.id } }"
                  class="text-sm font-medium text-enlace hover:underline"
                >
                  {{ visibleCode(risk.data, risk.key) }} · {{ risk.title }}
                </RouterLink>
                <p class="mt-1 text-xs text-text-3">
                  {{ risk.document_name }} · {{ risk.assignee ?? 'Unassigned' }}
                </p>
              </div>
              <span
                v-if="risk.overdue"
                class="text-xs font-medium text-error-text"
              >Overdue</span>
            </li>
          </ul>
        </Panel>
        <Panel title="Vulnerability status">
          <ul class="divide-y divide-border">
            <li
              v-for="(cantidad, status) in resumen.by_status"
              :key="status"
              class="flex items-center justify-between py-2"
            >
              <button
                class="text-sm text-enlace hover:underline"
                type="button"
                @click="goToRisks(String(status))"
              >
                {{ visibleStatus(String(status)) }}
              </button>
              <span class="font-mono text-sm tabular-nums text-text">{{ cantidad }}</span>
            </li>
          </ul>
        </Panel>
      </div>
    </template>
    <p
      v-else
      class="text-sm text-text-3"
    >
      No vulnerability summary was received.
    </p>
  </div>
</template>
