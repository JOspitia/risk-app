<script setup lang="ts">
import { ref } from 'vue'

import Boton from '@/components/Boton.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import { descargarInformeRiesgos } from '@/services/informeRiesgos'
import type { FormatoInformeRiesgos, TipoInformeRiesgos } from '@/services/informeRiesgos'

const tipoInforme = ref<TipoInformeRiesgos>('general')
const formatoInforme = ref<FormatoInformeRiesgos>('xlsx')
const descargandoInforme = ref(false)
const errorInforme = ref('')

async function descargarInforme(): Promise<void> {
  descargandoInforme.value = true
  errorInforme.value = ''
  try {
    await descargarInformeRiesgos(tipoInforme.value, formatoInforme.value)
  } catch (fallo) {
    errorInforme.value = fallo instanceof Error ? fallo.message : 'Could not generate the vulnerability report.'
  } finally {
    descargandoInforme.value = false
  }
}
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Reports
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Export vulnerability reports in the format that fits your review.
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
        class="pb-2 text-enlace"
      >Acceptances</RouterLink>
      <RouterLink
        to="/reportes"
        class="border-b-2 border-primario pb-2 text-texto"
        aria-current="page"
      >Reports</RouterLink>
    </nav>
    <section
      class="max-w-4xl space-y-4 border border-borde bg-superficie p-4"
      aria-labelledby="export-report-title"
    >
      <h2
        id="export-report-title"
        class="text-lg font-semibold text-texto"
      >
        Export report
      </h2>
      <div class="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <CampoSeleccion
          v-model="tipoInforme"
          etiqueta="Report detail"
          :opciones="[
            { valor: 'general', texto: 'General · grouped by pentest' },
            { valor: 'detallado', texto: 'Detailed · one row per vulnerability' },
          ]"
        />
        <CampoSeleccion
          v-model="formatoInforme"
          etiqueta="File format"
          :opciones="[
            { valor: 'xlsx', texto: 'Excel (.xlsx)' },
            { valor: 'json', texto: 'JSON (.json)' },
            { valor: 'csv', texto: 'CSV (.csv)' },
          ]"
        />
        <Boton
          :deshabilitado="descargandoInforme"
          @click="descargarInforme"
        >
          {{ descargandoInforme ? 'Generating report…' : 'Export report' }}
        </Boton>
      </div>
      <p
        v-if="errorInforme"
        class="text-sm text-error-texto"
        role="alert"
      >
        {{ errorInforme }}
      </p>
      <p class="text-xs text-texto-3">
        Reports include only vulnerabilities visible to your account.
      </p>
    </section>
  </div>
</template>
