<script setup lang="ts">
import RiskPortfolioList from '@/components/RiskPortfolioList.vue'
import VulnerabilityNavigation from '@/components/VulnerabilityNavigation.vue'
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-border pb-4">
      <h1 class="text-xl font-semibold text-text">
        Acceptances
      </h1>
      <p class="mt-1 text-sm text-text-3">
        Review accepted risks, their expiry dates, and supporting PDFs. Expired acceptances require follow-up again.
      </p>
    </header>
    <VulnerabilityNavigation />
    <RiskPortfolioList mode="acceptances" />
  </div>
</template>
