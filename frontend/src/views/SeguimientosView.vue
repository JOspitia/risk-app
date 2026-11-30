<script setup lang="ts">
import PortafolioListaRiesgos from '@/components/PortafolioListaRiesgos.vue'
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Pending follow-ups
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Open vulnerabilities without an active acceptance or a follow-up recorded this month.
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
        class="border-b-2 border-primario pb-2 text-texto"
        aria-current="page"
      >Follow-ups</RouterLink>
      <RouterLink
        to="/aceptaciones"
        class="pb-2 text-enlace"
      >Acceptances</RouterLink>
    </nav>
    <PortafolioListaRiesgos modo="seguimientos" />
  </div>
</template>
