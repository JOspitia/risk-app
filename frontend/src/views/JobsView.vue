<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { apiClient, errorFromResponse } from '@/api/client'
import ProgressBar from '@/components/ProgressBar.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import type { components } from '@/api/types'

type TrabajoApi = components['schemas']['app__adapters__http__schemas__jobs__TrabajoResource']
type Actividad = {
  id_reporte: string; tipo: string; message: string | null; pagina_inicio: number | null
  pagina_fin: number | null; duracion_ms: number | null; creado_en: string
}
type Trabajo = {
  id: string; documento_id: string; status: string; progreso: number; paso_actual: string | null
  duracion_ms: number | null; creado_en: string; iniciado_en: string | null
  reintentos_reanudacion: number; actividades?: Actividad[]
  nombre_evaluacion?: string | null; nombre_archivo?: string | null; servicio?: string | null
  version_servicio?: string | null; owner_defecto_nombre?: string | null
}

function mapearTrabajo(trabajo: TrabajoApi): Trabajo {
  const actividades = trabajo.activities?.map((actividad): Actividad => ({
    id_reporte: actividad.report_id,tipo: actividad.type, message: actividad.message,
    pagina_inicio: actividad.start_page, pagina_fin: actividad.end_page,
    duracion_ms: actividad.duration_ms, creado_en: actividad.created_at ?? '',
  }))
  const statusLocal: Record<string, string> = {
    queued: 'en_cola', in_progress: 'en_proceso', completed: 'completado',
    error: 'error', canceled: 'cancelado', interrupted: 'interrumpido',
  }
  return {
    id: trabajo.id, documento_id: trabajo.document_id, status: statusLocal[trabajo.status] ?? trabajo.status,
    progreso: trabajo.progress, paso_actual: trabajo.current_step, duracion_ms: trabajo.duration_ms,
    creado_en: trabajo.created_at, iniciado_en: trabajo.started_at,
    reintentos_reanudacion: trabajo.retry_count, ...(actividades ? { actividades } : {}),
    ...(trabajo.evaluation_name !== undefined ? { nombre_evaluacion: trabajo.evaluation_name } : {}),
    ...(trabajo.file_name !== undefined ? { nombre_archivo: trabajo.file_name } : {}),
    ...(trabajo.service !== undefined ? { servicio: trabajo.service } : {}),
    ...(trabajo.service_version !== undefined ? { version_servicio: trabajo.service_version } : {}),
    ...(trabajo.default_owner_name !== undefined ? { owner_defecto_nombre: trabajo.default_owner_name } : {}),
  }
}

const trabajos = ref<Trabajo[]>([])
const router = useRouter()
const trabajoSeleccionado = ref<Trabajo | null>(null)
const cargando = ref(true)
const error = ref<string | null>(null)
const consultandoDetalle = ref(false)
let intervalo: ReturnType<typeof setInterval> | null = null
let consultaEnCurso = false

const hayTrabajosActivos = computed(() =>
  trabajos.value.some((trabajo) => ['en_cola', 'en_proceso'].includes(trabajo.status)),
)

onMounted(() => {
  void cargarTrabajos()
  intervalo = setInterval(() => {
    if (hayTrabajosActivos.value) void cargarTrabajos()
    const seleccionado = trabajoSeleccionado.value
    if (seleccionado !== null && ['en_cola', 'en_proceso'].includes(seleccionado.status)) {
      void verActividades(seleccionado.id, false)
    }
  }, 2000)
})

onUnmounted(() => {
  if (intervalo !== null) clearInterval(intervalo)
})

async function cargarTrabajos(): Promise<void> {
  if (consultaEnCurso) return
  consultaEnCurso = true
  try {
    const response = await apiClient.GET('/api/v1/jobs', { params: { query: { limit: 20 } } })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    trabajos.value = (response.data?.data ?? []).map(mapearTrabajo)
    if (trabajoSeleccionado.value !== null) {
      const actualizado = trabajos.value.find((trabajo) => trabajo.id === trabajoSeleccionado.value?.id)
      if (actualizado !== undefined) {
        trabajoSeleccionado.value = {
          ...actualizado,
          actividades: trabajoSeleccionado.value.actividades ?? [],
        }
      }
    }
    error.value = null
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load analysis jobs.'
  } finally {
    cargando.value = false
    consultaEnCurso = false
  }
}

async function verActividades(trabajoId: string, mostrarCarga = true): Promise<void> {
  if (mostrarCarga) consultandoDetalle.value = true
  try {
    const response = await apiClient.GET('/api/v1/jobs/{job_id}', {
      params: { path: { job_id: trabajoId } },
    })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    trabajoSeleccionado.value = response.data?.data ? mapearTrabajo(response.data.data) : null
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load job details.'
  } finally {
    if (mostrarCarga) consultandoDetalle.value = false
  }
}

function statusVisible(status: string): string {
  const etiquetas: Record<string, string> = {
    en_cola: 'Queued',
    en_proceso: 'In progress',
    completado: 'Completed',
    error: 'Error',
    cancelado: 'Canceled',
    interrumpido: 'Interrupted',
  }
  return etiquetas[status] ?? status
}

function tonoEstado(status: string): 'success' | 'warning' | 'error' | 'info' | 'neutro' {
  if (status === 'completado') return 'success'
  if (status === 'error' || status === 'interrumpido') return 'error'
  if (status === 'en_proceso') return 'info'
  if (status === 'en_cola') return 'warning'
  return 'neutro'
}

/**
 * The current step of the analysis, as it is shown.
 *
 * The browser reports the step as free text, so the label is the reported
 * text. A job that has not started yet has no step.
 */
function visibleStep(step: string | null): string {
  if (step === null) return 'Waiting to start'
  return step
}

function duracion(trabajo: Trabajo): string {
  const segundos = Math.floor((trabajo.duracion_ms ?? 0) / 1000)
  return `${String(Math.floor(segundos / 60)).padStart(2, '0')}:${String(segundos % 60).padStart(2, '0')}`
}

function fecha(valor: string | null | undefined): string {
  if (valor == null) return '—'
  const fechaIntento = new Date(valor)
  return Number.isNaN(fechaIntento.getTime())
    ? '—'
    : new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeStyle: 'short' }).format(fechaIntento)
}

function nombrePentest(trabajo: Trabajo): string {
  return trabajo.nombre_evaluacion || trabajo.nombre_archivo || 'Pentest report'
}

function reintentar(trabajo: Trabajo): void {
  void router.push({ name: 'document-analysis', params: { id: trabajo.documento_id } })
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Analysis tracking
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Status, progress, and activity for analyses you started.
        </p>
      </div>
      <Button
        variant="secondary"
        @click="cargarTrabajos"
      >
        Refresh
      </Button>
    </header>

    <p
      v-if="error"
      class="border border-error-border bg-error-subtle p-3 text-sm text-error-text"
      role="alert"
    >
      {{ error }}
    </p>

    <Panel title="Recent jobs">
      <Loading v-if="cargando" />
      <EmptyState
        v-else-if="trabajos.length === 0"
        title="No analyses started"
        text="When you start an analysis from a document, its status will appear here."
      />
      <div
        v-else
        class="overflow-x-auto"
      >
        <table class="w-full border-collapse text-left text-sm">
          <caption class="sr-only">
            Recent analysis jobs
          </caption>
          <thead>
            <tr class="border-b border-border text-xs text-text-3">
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Pentest / report
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Attempt date
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Status
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Progress
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Duration
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Action
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="trabajo in trabajos"
              :key="trabajo.id"
              class="border-b border-border"
            >
              <td class="px-2 py-3 text-text-2">
                <p>{{ nombrePentest(trabajo) }}</p>
                <p class="text-xs text-text-3">
                  {{ trabajo.servicio || '—' }}<span v-if="trabajo.version_servicio"> · {{ trabajo.version_servicio }}</span>
                  <span v-if="trabajo.owner_defecto_nombre"> · {{ trabajo.owner_defecto_nombre }}</span>
                </p>
                <p class="text-xs text-text-3">
                  {{ trabajo.nombre_archivo || '—' }}
                </p>
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-xs text-text-2">
                {{ fecha(trabajo.iniciado_en ?? trabajo.creado_en) }}
              </td>
              <td class="px-2 py-3">
                <StatusBadge
                  :text="statusVisible(trabajo.status)"
                  :tone="tonoEstado(trabajo.status)"
                />
              </td>
              <td class="min-w-40 px-2 py-3">
                <ProgressBar
                  :percentage="trabajo.progreso"
                  :label="`Progress ${trabajo.progreso}%`"
                />
                <p class="mt-1 text-xs text-text-3">
                  {{ visibleStep(trabajo.paso_actual) }}
                </p>
              </td>
              <td class="px-2 py-3 font-mono text-xs text-text-2">
                {{ duracion(trabajo) }}
              </td>
              <td class="px-2 py-3">
                <div class="flex flex-wrap justify-end gap-2">
                  <Button
                    variant="ghost"
                    @click="verActividades(trabajo.id)"
                  >
                    View activity
                  </Button>
                  <Button
                    v-if="trabajo.status === 'interrumpido' && trabajo.reintentos_reanudacion < 3"
                    variant="secondary"
                    @click="reintentar(trabajo)"
                  >
                    Retry analysis
                  </Button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Panel>

    <Panel
      v-if="trabajoSeleccionado"
      title="Job activity"
    >
      <Loading v-if="consultandoDetalle" />
      <template v-else>
        <dl class="mb-3 grid gap-2 text-sm text-text-2 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt class="text-xs text-text-3">
              Pentest / report
            </dt>
            <dd>{{ nombrePentest(trabajoSeleccionado) }}</dd>
          </div>
          <div>
            <dt class="text-xs text-text-3">
              Service / version
            </dt>
            <dd>
              {{ trabajoSeleccionado.servicio || '—' }}<span v-if="trabajoSeleccionado.version_servicio"> · {{ trabajoSeleccionado.version_servicio }}</span>
            </dd>
          </div>
          <div>
            <dt class="text-xs text-text-3">
              Owner
            </dt>
            <dd>{{ trabajoSeleccionado.owner_defecto_nombre || '—' }}</dd>
          </div>
          <div>
            <dt class="text-xs text-text-3">
              Attempt date
            </dt>
            <dd>{{ fecha(trabajoSeleccionado.iniciado_en ?? trabajoSeleccionado.creado_en) }}</dd>
          </div>
        </dl>
        <EmptyState
          v-if="(trabajoSeleccionado.actividades ?? []).length === 0"
          title="This job has no activity yet"
        />
        <ol
          v-else
          class="space-y-2 border-l border-border pl-4"
        >
          <li
            v-for="actividad in trabajoSeleccionado.actividades"
            :key="actividad.id_reporte"
            class="text-sm text-text-2"
          >
            {{ actividad.message ?? actividad.tipo }}
            <span
              v-if="actividad.pagina_inicio !== null"
              class="text-xs text-text-3"
            >
              · pages {{ actividad.pagina_inicio }}–{{ actividad.pagina_fin }}
            </span>
          </li>
        </ol>
      </template>
    </Panel>
  </div>
</template>
