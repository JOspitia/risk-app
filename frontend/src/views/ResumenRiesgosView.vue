<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import Panel from '@/components/Panel.vue'
import TarjetaCifra from '@/components/TarjetaCifra.vue'
import { obtenerResumenRiesgos } from '@/services/riesgos'
import type { ResumenRiesgos } from '@/services/riesgos'

const resumen = ref<ResumenRiesgos | null>(null)
const cargando = ref(true)
const error = ref('')
const router = useRouter()

onMounted(async () => {
  try {
    resumen.value = await obtenerResumenRiesgos()
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load the vulnerability summary.'
  } finally {
    cargando.value = false
  }
})

function irARiesgos(estado?: string): void {
  void router.push({ path: '/riesgos', query: estado ? { estado } : {} })
}

function estadoVisible(valor: string): string {
  const etiquetas: Record<string, string> = {
    abierta: 'Open',
    en_remediacion: 'In remediation',
    pendiente_retest: 'Pending retest',
    pendiente_validacion: 'Pending validation',
    aceptada: 'Accepted',
    cerrada: 'Closed',
  }
  return etiquetas[valor] ?? valor
}

function codigoVisible(datos: Record<string, unknown>, clave: string): string {
  return typeof datos['codigo'] === 'string' ? datos['codigo'] : clave
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          Vulnerability summary
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          Current status of findings and items requiring attention.
        </p>
      </div>
      <Boton
        variante="secundario"
        @click="irARiesgos()"
      >
        View all vulnerabilities
      </Boton>
    </header>
    <nav
      class="flex flex-wrap gap-4 border-b border-borde text-sm"
      aria-label="Vulnerability sections"
    >
      <RouterLink
        to="/resumen"
        class="border-b-2 border-primario pb-2 text-texto"
        aria-current="page"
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
    </nav>
    <p
      v-if="error"
      class="border border-error bg-error-tenue p-3 text-sm text-error-texto"
      role="alert"
    >
      {{ error }}
    </p>
    <Cargando v-if="cargando" />
    <template v-else-if="resumen">
      <section
        class="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4"
        aria-label="Current status indicators"
      >
        <TarjetaCifra
          etiqueta="Open vulnerabilities"
          :valor="resumen.abiertos"
          descripcion="Current status"
        />
        <TarjetaCifra
          etiqueta="Overdue"
          :valor="resumen.vencidos"
          descripcion="Target date has passed"
        />
        <TarjetaCifra
          etiqueta="Pending follow-ups"
          :valor="resumen.seguimientos_pendientes"
          descripcion="No follow-up recorded this month"
        />
        <TarjetaCifra
          etiqueta="Active acceptances"
          :valor="resumen.aceptaciones_vigentes"
          descripcion="Decision is still valid"
        />
      </section>
      <div class="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Panel titulo="Needs attention">
          <p
            v-if="resumen.requieren_atencion.length === 0"
            class="text-sm text-texto-3"
          >
            No vulnerabilities need attention.
          </p>
          <ul
            v-else
            class="divide-y divide-borde"
          >
            <li
              v-for="riesgo in resumen.requieren_atencion"
              :key="riesgo.id"
              class="flex items-start justify-between gap-3 py-3"
            >
              <div>
                <RouterLink
                  :to="{ path: '/riesgos', query: { busqueda: codigoVisible(riesgo.datos, riesgo.clave) } }"
                  class="text-sm font-medium text-enlace hover:underline"
                >
                  {{ codigoVisible(riesgo.datos, riesgo.clave) }} · {{ riesgo.titulo }}
                </RouterLink>
                <p class="mt-1 text-xs text-texto-3">
                  {{ riesgo.documento_nombre }} · {{ riesgo.responsable ?? 'Unassigned' }}
                </p>
              </div>
              <span
                v-if="riesgo.vencido"
                class="text-xs font-medium text-error-texto"
              >Overdue</span>
            </li>
          </ul>
        </Panel>
        <Panel titulo="Vulnerability status">
          <ul class="divide-y divide-borde">
            <li
              v-for="(cantidad, estado) in resumen.por_estado"
              :key="estado"
              class="flex items-center justify-between py-2"
            >
              <button
                class="text-sm text-enlace hover:underline"
                type="button"
                @click="irARiesgos(String(estado))"
              >
                {{ estadoVisible(String(estado)) }}
              </button>
              <span class="font-mono text-sm tabular-nums text-texto">{{ cantidad }}</span>
            </li>
          </ul>
        </Panel>
      </div>
    </template>
    <p
      v-else
      class="text-sm text-texto-3"
    >
      No vulnerability summary was received.
    </p>
  </div>
</template>
