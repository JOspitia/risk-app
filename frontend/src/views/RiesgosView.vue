<script setup lang="ts">
import PortafolioListaRiesgos from '@/components/PortafolioListaRiesgos.vue'
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Vulnerabilities
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Review findings extracted from documents and manage remediation.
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
        class="border-b-2 border-primario pb-2 text-texto"
        aria-current="page"
      >All vulnerabilities</RouterLink>
      <RouterLink
        to="/seguimientos"
        class="pb-2 text-enlace"
      >Follow-ups</RouterLink>
      <RouterLink
        to="/aceptaciones"
        class="pb-2 text-enlace"
      >Acceptances</RouterLink>
    </nav>
    <PortafolioListaRiesgos modo="todos" />
  </div>
</template>
