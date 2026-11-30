<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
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
type PentestResumen = ResumenRiesgos['por_pentest'][number]

const pentestsAgrupados = computed(() => {
  const servicios = new Map<string, {
    servicio: string
    versiones: Map<string, PentestResumen[]>
  }>()

  for (const pentest of resumen.value?.por_pentest ?? []) {
    const nombreServicio = pentest.servicio || 'Service not specified'
    const nombreVersion = pentest.version_servicio || 'Version not specified'
    let grupoServicio = servicios.get(nombreServicio)
    if (!grupoServicio) {
      grupoServicio = { servicio: nombreServicio, versiones: new Map() }
      servicios.set(nombreServicio, grupoServicio)
    }
    const reportes = grupoServicio.versiones.get(nombreVersion) ?? []
    reportes.push(pentest)
    grupoServicio.versiones.set(nombreVersion, reportes)
  }

  return [...servicios.values()].map((servicio) => ({
    servicio: servicio.servicio,
    versiones: [...servicio.versiones.entries()].map(([version, reportes]) => ({ version, reportes })),
  }))
})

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

function contextoVencimiento(riesgo: ResumenRiesgos['requieren_atencion'][number]): {
  texto: string
  clase: string
} {
  if (!riesgo.fecha_objetivo) {
    return { texto: 'Follow-up required · No target date', clase: 'text-texto-3' }
  }

  const [year, month, day] = riesgo.fecha_objetivo.split('-').map(Number)
  const fechaObjetivo = Date.UTC(year ?? 0, (month ?? 1) - 1, day ?? 1)
  const hoy = new Date()
  const hoyUtc = Date.UTC(hoy.getUTCFullYear(), hoy.getUTCMonth(), hoy.getUTCDate())
  const dias = Math.round((fechaObjetivo - hoyUtc) / 86_400_000)
  const fechaVisible = new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeZone: 'UTC',
  }).format(new Date(fechaObjetivo))

  if (riesgo.vencido) {
    return { texto: `Overdue by ${Math.abs(dias)} days · ${fechaVisible}`, clase: 'text-error-texto' }
  }
  if (dias === 0) {
    return { texto: `Due today · ${fechaVisible}`, clase: 'text-error-texto' }
  }
  if (dias <= 7) {
    return { texto: `Due in ${dias} days · ${fechaVisible}`, clase: 'text-error-texto' }
  }
  if (dias <= 30) {
    return { texto: `Due in ${dias} days · ${fechaVisible}`, clase: 'text-alerta-texto' }
  }
  return { texto: `Due in ${dias} days · ${fechaVisible}`, clase: 'text-texto-2' }
}

function severidadVisible(datos: Record<string, unknown>): string | null {
  const valor = datos['severity'] ?? datos['severidad']
  return typeof valor === 'string' && valor.trim() ? valor.trim() : null
}

function bordeVencimiento(riesgo: ResumenRiesgos['requieren_atencion'][number]): string {
  const clase = contextoVencimiento(riesgo).clase
  if (clase === 'text-error-texto') return 'border-error'
  if (clase === 'text-alerta-texto') return 'border-alerta'
  return 'border-borde'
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
      <RouterLink
        to="/reportes"
        class="pb-2 text-enlace"
      >Reports</RouterLink>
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
        class="space-y-3"
        aria-labelledby="portfolio-breakdown-title"
      >
        <header class="border-b border-borde pb-2">
          <h2
            id="portfolio-breakdown-title"
            class="text-lg font-semibold text-texto"
          >
            Portfolio breakdown
          </h2>
          <p class="mt-1 text-sm text-texto-3">
            Vulnerability status and pentests by service and version.
          </p>
        </header>
        <div class="grid gap-4 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
          <Panel titulo="Vulnerability status">
            <ul class="divide-y divide-borde">
              <li
                v-for="(cantidad, estado) in resumen.por_estado"
                :key="estado"
                class="flex items-center justify-between gap-3 py-2"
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
          <section
            class="border border-borde bg-superficie p-4"
            aria-labelledby="pentest-breakdown-title"
          >
            <h3
              id="pentest-breakdown-title"
              class="mb-2 text-sm font-semibold text-texto"
            >
              Pentests by service and version
            </h3>
            <p
              v-if="pentestsAgrupados.length === 0"
              class="text-sm text-texto-3"
            >
              No pentests with vulnerabilities are available.
            </p>
            <ul
              v-else
              class="divide-y divide-borde"
            >
              <li
                v-for="servicio in pentestsAgrupados"
                :key="servicio.servicio"
                class="space-y-2 py-3 first:pt-1 last:pb-1"
              >
                <h4 class="font-semibold text-texto">
                  {{ servicio.servicio }}
                </h4>
                <section
                  v-for="version in servicio.versiones"
                  :key="version.version"
                  class="space-y-2 border-l-2 border-borde pl-3"
                >
                  <h5 class="text-sm font-medium text-texto-2">
                    Version {{ version.version }}
                  </h5>
                  <article
                    v-for="pentest in version.reportes"
                    :key="pentest.documento_id"
                    class="border border-borde bg-superficie p-3"
                  >
                    <RouterLink
                      class="font-medium text-enlace hover:underline"
                      :to="{ path: '/riesgos', query: { documento_id: pentest.documento_id } }"
                    >
                      {{ pentest.nombre_evaluacion }}
                    </RouterLink>
                    <p class="mt-1 text-sm text-texto-2">
                      {{ pentest.total_vulnerabilidades }} vulnerabilities · Owner: {{ pentest.owner || 'Unassigned' }}
                    </p>
                    <p class="mt-1 text-xs text-texto-3">
                      {{ pentest.fecha_vencimiento ? `Expires ${pentest.fecha_vencimiento}` : 'No expiration date set' }}
                    </p>
                    <ul class="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs sm:grid-cols-3">
                      <li
                        v-for="(cantidad, estado) in pentest.por_estado"
                        :key="estado"
                        class="flex justify-between gap-2 text-texto-3"
                      >
                        <span>{{ estadoVisible(estado) }}</span>
                        <span class="font-mono tabular-nums text-texto">{{ cantidad }}</span>
                      </li>
                    </ul>
                  </article>
                </section>
              </li>
            </ul>
          </section>
        </div>
      </section>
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
      <Panel titulo="Needs attention">
        <p class="mb-2 text-xs text-texto-3">
          Ordered by overdue status and nearest remediation target. Severity is shown as reported and does not determine priority.
        </p>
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
            class="flex items-start justify-between gap-3 border-l-2 py-3 pl-3"
            :class="bordeVencimiento(riesgo)"
          >
            <div>
              <RouterLink
                :to="{ path: '/riesgos', query: { documento_id: riesgo.documento_id, riesgo_id: riesgo.id } }"
                class="text-sm font-medium text-enlace hover:underline"
              >
                {{ typeof riesgo.datos['codigo'] === 'string' ? riesgo.datos['codigo'] : riesgo.clave }} · {{ riesgo.titulo }}
              </RouterLink>
              <p class="mt-1 text-xs text-texto-3">
                {{ riesgo.documento_nombre }} · {{ estadoVisible(riesgo.estado) }} · {{ riesgo.responsable ?? 'Unassigned' }}
              </p>
              <p
                class="mt-1 text-xs font-semibold"
                :class="contextoVencimiento(riesgo).clase"
              >
                {{ contextoVencimiento(riesgo).texto }}
              </p>
              <p
                v-if="severidadVisible(riesgo.datos)"
                class="mt-1 text-xs text-texto-3"
              >
                Severity as reported: {{ severidadVisible(riesgo.datos) }}
              </p>
            </div>
            <span
              v-if="riesgo.vencido"
              class="text-xs font-medium text-error-texto"
            >Overdue</span>
          </li>
        </ul>
      </Panel>
    </template>
    <p
      v-else
      class="text-sm text-texto-3"
    >
      No vulnerability summary was received.
    </p>
  </div>
</template>
