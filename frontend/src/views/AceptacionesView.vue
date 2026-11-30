<script setup lang="ts">
import PortafolioListaRiesgos from '@/components/PortafolioListaRiesgos.vue'
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Acceptances
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Review accepted risks, their expiry dates, and supporting PDFs. Expired acceptances require follow-up again.
      </p>
    </header>
    <nav
      class="flex flex-wrap gap-4 border-b border-borde text-sm"
      aria-label="Vulnerability sections"
    >
      <RouterLink
        to="/resumen"
        class="pb-2 text-enlace"
      >Summary</RouterLink>
      <RouterLink
        to="/riesgos"
        class="pb-2 text-enlace"
      >All vulnerabilities</RouterLink>
      <RouterLink
        to="/seguimientos"
        class="pb-2 text-enlace"
      >Follow-ups</RouterLink>
      <RouterLink
        to="/aceptaciones"
        class="border-b-2 border-primario pb-2 text-texto"
        aria-current="page"
      >Acceptances</RouterLink>
      <RouterLink
        to="/reportes"
        class="pb-2 text-enlace"
      >Reports</RouterLink>
    </nav>
    <PortafolioListaRiesgos modo="aceptaciones" />
  </div>
</template>
