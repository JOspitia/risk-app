<script setup lang="ts">
/**
 * Portfolio breakdown.
 *
 * Presents the vulnerability status and the pentests grouped by service and
 * version. The section is rendered in two places: inside the vulnerability
 * summary screen, which passes the summary it already loaded, and on its own
 * screen (the portfolio summary route), where it loads the summary itself.
 *
 * The grouping is the point of the screen: a pentest belongs to a service and
 * a version, and the counts that matter are read per service, per version and
 * per status.
 */
import { computed, onMounted, ref } from 'vue'

import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import Panel from '@/components/Panel.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
import { getRiskSummary, listRisks } from '@/services/risks'
import type { Risk, RiskSummary } from '@/services/risks'

type PentestSummary = RiskSummary['by_pentest'][number]
type PentestGroup = {
  service: string
  versions: { version: string; reports: PentestSummary[] }[]
}

const props = withDefaults(
  defineProps<{
    /** Summary to present. When omitted, the screen loads its own. */
    summary?: RiskSummary | null
  }>(),
  {
    summary: null,
  },
)

const loadedSummary = ref<RiskSummary | null>(null)
const loading = ref(false)
const error = ref('')
const findingsByPentest = ref<Record<string, Risk[]>>({})
const loadingPentestId = ref<string | null>(null)

/** The presented summary: the one received, or the one this screen loaded. */
const summary = computed(() => props.summary ?? loadedSummary.value)

/** Whether the section opens on its own screen. */
const standalone = computed(() => props.summary === null)

const statusLabels: Record<string, string> = {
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

function visibleStatus(value: string): string {
  return statusLabels[value] ?? value
}

function visibleCode(risk: Risk): string {
  const code = risk.data['code']
  if (typeof code === 'string' && code.trim()) return code
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(risk.key) ? 'Finding' : risk.key
}

/** The pentests grouped by service and by version. */
const pentestGroups = computed<PentestGroup[]>(() => {
  const services = new Map<string, Map<string, PentestSummary[]>>()
  for (const pentest of summary.value?.by_pentest ?? []) {
    const service = pentest.service || 'Service not specified'
    const version = pentest.service_version || 'Version not specified'
    const versions = services.get(service) ?? new Map<string, PentestSummary[]>()
    const reports = versions.get(version) ?? []
    reports.push(pentest)
    versions.set(version, reports)
    services.set(service, versions)
  }
  return [...services.entries()].map(([service, versions]) => ({
    service,
    versions: [...versions.entries()].map(([version, reports]) => ({ version, reports })),
  }))
})

onMounted(async () => {
  if (!standalone.value) return
  loading.value = true
  try {
    loadedSummary.value = await getRiskSummary()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load the vulnerability summary.'
  } finally {
    loading.value = false
  }
})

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
</script>

<template>
  <div class="space-y-6">
    <template v-if="standalone">
      <header class="border-b border-border pb-4">
        <h1 class="text-xl font-semibold text-text">
          Portfolio summary
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Vulnerability status and pentests by service and version.
        </p>
      </header>
      <VulnerabilityNavigation />
      <Loading v-if="loading" />
    </template>

    <p
      v-if="error"
      class="border border-error bg-error-subtle p-3 text-sm text-error-text"
      role="alert"
    >
      {{ error }}
    </p>

    <section
      v-if="!loading && (!standalone || summary !== null)"
      class="space-y-3"
      aria-labelledby="portfolio-breakdown-title"
    >
      <header class="border-b border-border pb-2">
        <h2
          id="portfolio-breakdown-title"
          class="text-lg font-semibold text-text"
        >
          Portfolio breakdown
        </h2>
        <p class="mt-1 text-sm text-text-3">
          Vulnerability status and pentests by service and version.
        </p>
      </header>
      <div class="grid gap-4 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <Panel title="Vulnerability status">
          <ul class="divide-y divide-border">
            <li
              v-for="(count, status) in summary?.by_status ?? {}"
              :key="status"
              class="flex items-center justify-between gap-3 py-2"
            >
              <RouterLink
                class="text-sm text-enlace hover:underline"
                :to="{ path: '/risks', query: { status: String(status) } }"
              >
                {{ visibleStatus(String(status)) }}
              </RouterLink>
              <span class="font-mono text-sm tabular-nums text-text">{{ count }}</span>
            </li>
          </ul>
        </Panel>
        <section
          class="border border-border bg-surface p-4"
          aria-labelledby="pentest-breakdown-title"
        >
          <h3
            id="pentest-breakdown-title"
            class="mb-2 text-sm font-semibold text-text"
          >
            Pentests by service and version
          </h3>
          <p
            v-if="pentestGroups.length === 0"
            class="text-sm text-text-3"
          >
            No pentests with vulnerabilities are available.
          </p>
          <ul
            v-else
            class="divide-y divide-border"
          >
            <li
              v-for="service in pentestGroups"
              :key="service.service"
              class="space-y-2 py-3 first:pt-1 last:pb-1"
            >
              <h4 class="font-semibold text-text">
                {{ service.service }}
              </h4>
              <section
                v-for="version in service.versions"
                :key="version.version"
                class="space-y-2 border-l-2 border-border pl-3"
              >
                <h5 class="text-sm font-medium text-text-2">
                  Version {{ version.version }}
                </h5>
                <article
                  v-for="pentest in version.reports"
                  :key="pentest.document_id"
                  class="border border-border bg-surface p-3"
                >
                  <RouterLink
                    class="font-medium text-enlace hover:underline"
                    :to="{ path: '/risks', query: { document_id: pentest.document_id } }"
                  >
                    {{ pentest.evaluation_name }}
                  </RouterLink>
                  <p class="mt-1 text-sm text-text-2">
                    {{ pentest.total_vulnerabilities }} vulnerabilities · Owner: {{ pentest.owner || 'Unassigned' }}
                  </p>
                  <p class="mt-1 text-xs text-text-3">
                    {{ pentest.due_date ? `Expires ${pentest.due_date}` : 'No expiration date set' }}
                  </p>
                  <ul class="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs sm:grid-cols-3">
                    <li
                      v-for="(count, status) in pentest.by_status"
                      :key="status"
                      class="flex justify-between gap-2 text-text-3"
                    >
                      <span>{{ visibleStatus(status) }}</span>
                      <span class="font-mono tabular-nums text-text">{{ count }}</span>
                    </li>
                  </ul>
                  <Button
                    class="mt-2"
                    variant="ghost"
                    :disabled="loadingPentestId === pentest.document_id"
                    :aria-expanded="Boolean(findingsByPentest[pentest.document_id])"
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
                        {{ visibleCode(risk) }} · {{ risk.title }}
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
              </section>
            </li>
          </ul>
        </section>
      </div>
    </section>
  </div>
</template>
