<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Toolbar from '@/components/Toolbar.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import SelectField from '@/components/SelectField.vue'
import TextField from '@/components/TextField.vue'
import EmptyState from '@/components/EmptyState.vue'
import Pagination from '@/components/Pagination.vue'
import RiskDetailsDialog from '@/components/RiskDetailsDialog.vue'
import TableColumn from '@/components/TableColumn.vue'
import DataTable from '@/components/DataTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { usePermissionsStore } from '@/stores/permissions'
import {
  updateRisk,
  listAcceptedRisks,
  listRisks,
  listFollowUpRisks,
  getRisk,
} from '@/services/risks'
import type { RiskManagementChanges, Risk, RiskDetails } from '@/services/risks'

const props = defineProps<{ mode: 'all' | 'follow-ups' | 'acceptances' }>()
const route = useRoute()
const router = useRouter()
const permissions = usePermissionsStore()
const risks = ref<Risk[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const message = ref('')
const dialogConfirmation = ref('')
const selectedRisk = ref<RiskDetails | null>(null)
const detailsOpen = ref(false)
const search = ref(typeof route.query.search === 'string' ? route.query.search : '')
const status = ref(typeof route.query.status === 'string' ? route.query.status : '')
const service = ref(typeof route.query.service === 'string' ? route.query.service : '')
const serviceVersion = ref(typeof route.query.version === 'string' ? route.query.version : '')
const showScore = computed(() =>
  risks.value.some((risk) => {
    const score = risk.data['puntaje'] ?? risk.data['score']
    const severity = risk.data['severidad'] ?? risk.data['severity']
    return score !== undefined || severity !== undefined
  }),
)
const risksByPentest = computed(() => {
  const groups = new Map<string, { service: string; version: string; report: string; risks: Risk[] }>()
  for (const risk of risks.value) {
    const group = groups.get(risk.document_id) ?? {
      service: risk.service || 'Service not specified',
      version: risk.service_version || 'Version not specified',
      report: risk.evaluation_name || risk.document_name,
      risks: [],
    }
    group.risks.push(risk)
    groups.set(risk.document_id, group)
  }
  return [...groups.entries()].map(([documentId, group]) => ({ documentId, ...group }))
})
let searchTimer: ReturnType<typeof setTimeout> | undefined

const statusOptions = [
  { value: 'open', text: 'Open' },
  { value: 'in_remediation', text: 'In remediation' },
  { value: 'pending_retest', text: 'Pending retest' },
  { value: 'pending_validation', text: 'Pending validation' },
  { value: 'accepted', text: 'Accepted' },
  { value: 'closed', text: 'Closed' },
]

async function loadRisks(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    if (props.mode === 'follow-ups') {
      risks.value = await listFollowUpRisks()
      total.value = risks.value.length
    } else if (props.mode === 'acceptances') {
      risks.value = await listAcceptedRisks()
      total.value = risks.value.length
    } else {
      const result = await listRisks({
        page: page.value,
        size: pageSize,
        ...(search.value ? { search: search.value } : {}),
        ...(status.value ? { status: status.value } : {}),
        ...(service.value ? { service: service.value } : {}),
        ...(serviceVersion.value ? { serviceVersion: serviceVersion.value } : {}),
        ...(typeof route.query.document_id === 'string'
          ? { documentId: route.query.document_id }
          : {}),
      })
      risks.value = result.items
      total.value = result.total
    }
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load vulnerabilities.'
  } finally {
    loading.value = false
  }
}

watch(
  () => [
    route.query.search,
    route.query.status,
    route.query.service,
    route.query.version,
    route.query.document_id,
    route.query.page,
  ],
  () => {
    search.value = typeof route.query.search === 'string' ? route.query.search : ''
    status.value = typeof route.query.status === 'string' ? route.query.status : ''
    service.value = typeof route.query.service === 'string' ? route.query.service : ''
    serviceVersion.value = typeof route.query.version === 'string' ? route.query.version : ''
    page.value = Number(route.query.page) || 1
    void loadRisks()
  },
)

watch(
  () => route.query.risk_id,
  (riskId) => {
    if (typeof riskId === 'string') void openRiskById(riskId)
  },
  { immediate: true },
)

onMounted(() => void loadRisks())
onUnmounted(() => {
  if (searchTimer !== undefined) clearTimeout(searchTimer)
})

async function applyFilters(): Promise<void> {
  page.value = 1
  const query = {
    ...route.query,
    search: search.value || undefined,
    status: status.value || undefined,
    service: service.value || undefined,
    version: serviceVersion.value || undefined,
    page: undefined,
  }
  await router.replace({ query })
  await loadRisks()
}

function searchAsYouType(): void {
  if (searchTimer !== undefined) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => void applyFilters(), 250)
}

async function changePage(nextPage: number): Promise<void> {
  page.value = nextPage
  await router.replace({ query: { ...route.query, page: String(nextPage) } })
  await loadRisks()
}

async function openRiskById(riskId: string): Promise<void> {
  error.value = ''
  dialogConfirmation.value = ''
  detailsOpen.value = true
  try {
    selectedRisk.value = await getRisk(riskId)
    if (!selectedRisk.value) {
      throw new Error('The requested vulnerability could not be found.')
    }
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not open the vulnerability.'
    detailsOpen.value = false
  }
}

async function openRisk(risk: Risk): Promise<void> {
  await openRiskById(risk.id)
}

function closeRisk(): void {
  detailsOpen.value = false
  selectedRisk.value = null
  if (typeof route.query.risk_id !== 'string') return
  const query = { ...route.query }
  delete query.risk_id
  void router.replace({ query })
}

async function saveRisk(changes: RiskManagementChanges): Promise<void> {
  if (!selectedRisk.value) return
  saving.value = true
  error.value = ''
  try {
    await updateRisk(selectedRisk.value.risk.id, changes)
    selectedRisk.value = await getRisk(selectedRisk.value.risk.id)
    dialogConfirmation.value = 'Management changes saved.'
    message.value = dialogConfirmation.value
    await loadRisks()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not update the vulnerability.'
  } finally {
    saving.value = false
  }
}

function visibleService(risk: Risk): string {
  if (!risk.service) return 'Service not specified'
  return `${risk.service}${risk.service_version ? ` · v${risk.service_version}` : ''}`
}

function visibleCode(risk: Risk): string {
  const code = risk.data['code']
  if (typeof code === 'string' && code.trim()) return code
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(risk.key) ? 'Finding' : risk.key
}

function visibleStatus(value: string): string {
  return statusOptions.find((option) => option.value === value)?.text ?? value
}

function visibleScore(risk: Risk): string {
  const score = risk.data['puntaje'] ?? risk.data['score']
  const severity = risk.data['severidad'] ?? risk.data['severity']
  const parts: string[] = []
  if (typeof score === 'number' || typeof score === 'string') parts.push(String(score))
  if (typeof severity === 'string') parts.push(severity)
  return parts.join(' · ') || '—'
}

function statusTone(value: string): 'success' | 'warning' | 'error' | 'info' | 'neutro' {
  if (value === 'closed') return 'success'
  if (value === 'accepted') return 'info'
  if (value === 'open') return 'warning'
  if (value === 'in_remediation') return 'info'
  return 'neutro'
}
</script>

<template>
  <section class="space-y-4">
    <Toolbar v-if="mode === 'all'">
      <TextField
        v-model="search"
        class="min-w-56 flex-1"
        label="Search"
        placeholder="Code, title, or owner"
        @update:model-value="searchAsYouType"
      />
      <SelectField
        v-model="status"
        label="Status"
        :options="statusOptions"
        placeholder="All statuses"
      />
      <TextField
        v-model="service"
        label="Service"
        placeholder="All"
        @keyup.enter="applyFilters"
      />
      <TextField
        v-model="serviceVersion"
        label="Version"
        placeholder="All"
        @keyup.enter="applyFilters"
      />
      <Button
        variante="secundario"
        @click="applyFilters"
      >
        Apply filters
      </Button>
    </Toolbar>

    <p
      v-if="error"
      class="border border-error bg-error-subtle p-3 text-sm text-error-text"
      role="alert"
    >
      {{ error }}
    </p>
    <p
      v-if="message"
      class="border-l-[3px] border-success bg-surface-2 p-3 text-sm text-success-text"
      role="status"
    >
      {{ message }}
    </p>

    <Loading v-if="loading" />
    <EmptyState
      v-else-if="risks.length === 0"
      title="No vulnerabilities to display"
      text="Vulnerabilities will appear when an analyzed document produces findings that match these filters."
    />
    <DataTable
      v-else
      accessible-title="Vulnerability portfolio"
    >
      <thead>
        <tr class="border-b border-border">
          <TableColumn header>
            Vulnerability
          </TableColumn>
          <TableColumn
            v-if="showScore"
            header
          >
            Score · severity
          </TableColumn>
          <TableColumn header>
            Service · version
          </TableColumn>
          <TableColumn header>
            Document
          </TableColumn>
          <TableColumn header>
            Status
          </TableColumn>
          <TableColumn header>
            Owner
          </TableColumn>
          <TableColumn header>
            {{ mode === 'acceptances' ? 'Decision expiry' : 'Target date' }}
          </TableColumn>
        </tr>
      </thead>
      <tbody>
        <template
          v-for="group in risksByPentest"
          :key="group.documentId"
        >
          <tr class="bg-surface-2">
            <td
              :colspan="showScore ? 7 : 6"
              class="px-3 py-2 text-left text-xs font-semibold text-text-2"
            >
              {{ group.service }} · {{ group.version }} — {{ group.report }}
            </td>
          </tr>
          <tr
            v-for="risk in group.risks"
            :key="risk.id"
            class="border-b border-border hover:bg-surface-2"
          >
            <TableColumn>
              <button
                type="button"
                class="text-left text-enlace underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-primary"
                @click="openRisk(risk)"
              >
                <span class="font-mono text-xs">{{ visibleCode(risk) }}</span>
                <span class="block text-sm text-text">{{ risk.title }}</span>
                <span
                  v-if="!risk.detected_in_analysis"
                  class="text-xs text-warning-text"
                >Not found in the latest analysis</span>
              </button>
            </TableColumn>
            <TableColumn v-if="showScore">
              {{ visibleScore(risk) }}
            </TableColumn>
            <TableColumn>{{ visibleService(risk) }}</TableColumn>
            <TableColumn>{{ risk.document_name }}</TableColumn>
            <TableColumn>
              <StatusBadge
                :text="visibleStatus(risk.status)"
                :tone="statusTone(risk.status)"
              />
            </TableColumn>
            <TableColumn>{{ risk.assignee ?? 'Unassigned' }}</TableColumn>
            <TableColumn>
              <span :class="risk.overdue ? 'font-semibold text-error-text' : ''">
                {{ mode === 'acceptances' ? risk.decision_at ?? '—' : risk.target_date ?? '—' }}
              </span>
            </TableColumn>
          </tr>
        </template>
      </tbody>
    </DataTable>

    <Pagination
      v-if="mode === 'all' && !loading && total > pageSize"
      :page="page"
      :total="total"
      :size="pageSize"
      @change="changePage"
    />

    <RiskDetailsDialog
      :open="detailsOpen"
      :detail="selectedRisk"
      :editable="permissions.has('risks.manage')"
      :saving="saving"
      :confirmation="dialogConfirmation"
      @close="closeRisk"
      @save="saveRisk"
    />
  </section>
</template>
