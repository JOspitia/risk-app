<script setup lang="ts">
/**
 * Attention inbox (home).
 *
 * It answers one question: what requires a decision now (section 11.1 of
 * `docs/FRONTEND-ARCHITECTURE.md`). Two blocks, in this order: the indicators
 * and the attention list.
 *
 * The indicators are the metrics workspace (ADR-88): the default layout is
 * the four indicators of ADR-79, and the user may arrange them. The attention
 * list is never replaced: it is the inbox.
 *
 * What it deliberately does not show, and why: no per-status counters (they
 * answer "how many are in each state", not "what do I have to do"), no panel
 * that repeats its own button, and no operational activity (jobs and retries
 * are the process, not the decision).
 */
import { computed, onMounted, ref } from 'vue'

import AttentionList from '@/components/AttentionList.vue'
import Button from '@/components/Button.vue'
import EmptyState from '@/components/EmptyState.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import Loading from '@/components/Loading.vue'
import MetricsConfigureDialog from '@/components/MetricsConfigureDialog.vue'
import MetricsWorkspace from '@/components/MetricsWorkspace.vue'
import MetricCard from '@/components/MetricCard.vue'
import Panel from '@/components/Panel.vue'
import { getRiskSummary } from '@/services/risks'
import type { RiskSummary } from '@/services/risks'
import type { MetricWidgetInput } from '@/services/metrics'
import { useMetricsWorkspaceStore } from '@/stores/metricsWorkspace'
import { usePermissionsStore } from '@/stores/permissions'

const permissions = usePermissionsStore()
const workspace = useMetricsWorkspaceStore()
const summary = ref<RiskSummary | null>(null)
const loading = ref(true)
const error = ref('')
const configuring = ref(false)

const canViewPortfolio = computed(() => permissions.has('documents.view'))

/**
 * Whether the home shows its default indicators.
 *
 * The workspace is an addition to the home, never a requirement: when the
 * workspace cannot be loaded, the four indicators of ADR-79 are read from the
 * summary, and the attention list stays. The screen is never blank.
 */
const showDefaultIndicators = computed(() => workspace.failed)

async function loadSummary(): Promise<void> {
  if (!canViewPortfolio.value) {
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    summary.value = await getRiskSummary()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Could not load the portfolio.'
  } finally {
    loading.value = false
  }
}

async function saveLayout(widgets: MetricWidgetInput[]): Promise<void> {
  if (await workspace.save(widgets)) {
    configuring.value = false
  }
}

async function resetLayout(): Promise<void> {
  if (await workspace.reset()) {
    configuring.value = false
  }
}

onMounted(async () => {
  await permissions.load()
  await loadSummary()
  if (canViewPortfolio.value) {
    await workspace.load()
  }
})
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-border pb-4">
      <h1 class="text-xl font-semibold text-text">
        Attention
      </h1>
      <p class="mt-1 text-sm text-text-3">
        What requires a decision now.
      </p>
    </header>

    <InlineNotice
      v-if="error"
      tone="error"
      :message="error"
    />
    <Button
      v-if="error"
      variant="secondary"
      @click="loadSummary"
    >
      Retry
    </Button>
    <Loading v-if="loading" />
    <template v-else-if="canViewPortfolio && summary">
      <MetricsWorkspace
        v-if="!showDefaultIndicators"
        :results="workspace.results"
        :configurable="canViewPortfolio"
        @configure="configuring = true"
      />

      <section
        v-else
        class="grid grid-cols-2 gap-3 xl:grid-cols-4"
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
        <AttentionList :items="summary.requiring_attention" />
      </Panel>
    </template>
    <EmptyState
      v-else-if="!canViewPortfolio"
      title="Portfolio access is unavailable"
    />
    <EmptyState
      v-else
      title="No portfolio summary available"
    />

    <MetricsConfigureDialog
      :open="configuring"
      :widgets="workspace.widgets"
      :saving="workspace.saving"
      :error="workspace.error"
      @close="configuring = false"
      @save="saveLayout"
      @reset="resetLayout"
    />
  </div>
</template>
