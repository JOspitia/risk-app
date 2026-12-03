<script setup lang="ts">
import { ref } from 'vue'

import Button from '@/components/Button.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import Panel from '@/components/Panel.vue'
import SelectField from '@/components/SelectField.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
import { downloadRiskReport } from '@/services/riskReport'
import type { RiskReportFormat, RiskReportType } from '@/services/riskReport'

const reportType = ref<RiskReportType>('general')
const reportFormat = ref<RiskReportFormat>('xlsx')
const downloadingReport = ref(false)
const reportError = ref('')

async function downloadReport(): Promise<void> {
  downloadingReport.value = true
  reportError.value = ''
  try {
    await downloadRiskReport(reportType.value, reportFormat.value)
  } catch (failure) {
    reportError.value = failure instanceof Error
      ? failure.message
      : 'Could not generate the vulnerability report.'
  } finally {
    downloadingReport.value = false
  }
}
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-border pb-4">
      <h1 class="text-xl font-semibold text-text">
        Vulnerability reports
      </h1>
      <p class="mt-1 text-sm text-text-3">
        Generate a report of vulnerabilities visible to your account.
      </p>
    </header>

    <VulnerabilityNavigation />

    <Panel title="Export vulnerability data">
      <div class="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <SelectField
          v-model="reportType"
          label="Report detail"
          :options="[
            { value: 'general', text: 'General · grouped by pentest' },
            { value: 'detailed', text: 'Detailed · one row per vulnerability' },
          ]"
        />
        <SelectField
          v-model="reportFormat"
          label="File format"
          :options="[
            { value: 'xlsx', text: 'Excel (.xlsx)' },
            { value: 'json', text: 'JSON (.json)' },
            { value: 'csv', text: 'CSV (.csv)' },
          ]"
        />
        <Button
          :disabled="downloadingReport"
          @click="downloadReport"
        >
          {{ downloadingReport ? 'Generating report…' : 'Download report' }}
        </Button>
      </div>
      <InlineNotice
        v-if="reportError"
        class="mt-3"
        :message="reportError"
        tone="error"
      />
      <p class="mt-2 text-xs text-text-3">
        Reports include only vulnerabilities visible to your account.
      </p>
    </Panel>
  </div>
</template>
