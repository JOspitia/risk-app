<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AttentionList from '@/components/AttentionList.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import Panel from '@/components/Panel.vue'
import MetricCard from '@/components/MetricCard.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
import RiskPortfolioSummaryView from '@/views/RiskPortfolioSummaryView.vue'
import { getRiskSummary } from '@/services/risks'
import type { RiskSummary } from '@/services/risks'

const summary = ref<RiskSummary | null>(null)
const loading = ref(true)
const error = ref('')
const router = useRouter()

onMounted(async () => {
  try {
    summary.value = await getRiskSummary()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load the vulnerability summary.'
  } finally {
    loading.value = false
  }
})

function goToRisks(status?: string): void {
  void router.push({ path: '/risks', query: status ? { status } : {} })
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
    <template v-else-if="summary">
      <RiskPortfolioSummaryView :summary="summary" />
      <section
        class="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4"
        aria-label="Current status indicators"
      >
        <MetricCard
          label="Open vulnerabilities"
          :value="summary.open"
          description="Current status"
        />
        <MetricCard
          label="Overdue"
          :value="summary.overdue"
          description="Target date has passed"
        />
        <MetricCard
          label="Pending follow-ups"
          :value="summary.pending_follow_ups"
          description="No follow-up recorded this month"
        />
        <MetricCard
          label="Active acceptances"
          :value="summary.current_acceptances"
          description="Decision is still valid"
        />
      </section>
      <Panel title="Needs attention">
        <p class="mb-2 text-xs text-text-3">
          Ordered by overdue status and nearest remediation target. Severity is shown as reported and does not determine priority.
        </p>
        <AttentionList
          :items="summary.requiring_attention"
          show-severity
        />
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
