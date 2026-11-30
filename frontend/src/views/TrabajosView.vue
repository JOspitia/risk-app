<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import BarraProgreso from '@/components/BarraProgreso.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import Panel from '@/components/Panel.vue'
import type { components } from '@/api/types'

type Trabajo = components['schemas']['app__adapters__http__schemas__trabajos__TrabajoResource']

const trabajos = ref<Trabajo[]>([])
const router = useRouter()
const trabajoSeleccionado = ref<Trabajo | null>(null)
const cargando = ref(true)
const error = ref<string | null>(null)
const consultandoDetalle = ref(false)
let intervalo: ReturnType<typeof setInterval> | null = null
let consultaEnCurso = false

const hayTrabajosActivos = computed(() =>
  trabajos.value.some((trabajo) => ['en_cola', 'en_proceso'].includes(trabajo.estado)),
)

onMounted(() => {
  void cargarTrabajos()
  intervalo = setInterval(() => {
    if (hayTrabajosActivos.value) void cargarTrabajos()
    const seleccionado = trabajoSeleccionado.value
    if (seleccionado !== null && ['en_cola', 'en_proceso'].includes(seleccionado.estado)) {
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
    const respuesta = await cliente.GET('/api/v1/trabajos', { params: { query: { limite: 20 } } })
    if (!respuesta.response.ok) throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    trabajos.value = respuesta.data?.data ?? []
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
    const respuesta = await cliente.GET('/api/v1/trabajos/{trabajo_id}', {
      params: { path: { trabajo_id: trabajoId } },
    })
    if (!respuesta.response.ok) throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    trabajoSeleccionado.value = respuesta.data?.data ?? null
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load job details.'
  } finally {
    if (mostrarCarga) consultandoDetalle.value = false
  }
}

function estadoVisible(estado: string): string {
  const etiquetas: Record<string, string> = {
    en_cola: 'Queued',
    en_proceso: 'In progress',
    completado: 'Completed',
    error: 'Error',
    cancelado: 'Canceled',
    interrumpido: 'Interrupted',
  }
  return etiquetas[estado] ?? estado
}

function tonoEstado(estado: string): 'exito' | 'alerta' | 'error' | 'info' | 'neutro' {
  if (estado === 'completado') return 'exito'
  if (estado === 'error' || estado === 'interrumpido') return 'error'
  if (estado === 'en_proceso') return 'info'
  if (estado === 'en_cola') return 'alerta'
  return 'neutro'
}

function pasoVisible(paso: string | null): string {
  if (paso === null) return 'Waiting to start'
  const etiquetas: Record<string, string> = {
    persistido: 'Saved',
    extraccion: 'Extracting text',
    en_cola: 'Queued',
  }
  return etiquetas[paso] ?? paso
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
  void router.push({ name: 'documento-analisis', params: { id: trabajo.documento_id } })
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          Analysis tracking
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          Status, progress, and activity for analyses you started.
        </p>
      </div>
      <Boton
        variante="secundario"
        @click="cargarTrabajos"
      >
        Refresh
      </Boton>
    </header>

    <p
      v-if="error"
      class="border border-error-borde bg-error-tenue p-3 text-sm text-error-texto"
      role="alert"
    >
      {{ error }}
    </p>

    <Panel titulo="Recent jobs">
      <Cargando v-if="cargando" />
      <EstadoVacio
        v-else-if="trabajos.length === 0"
        titulo="No analyses started"
        texto="When you start an analysis from a document, its status will appear here."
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
            <tr class="border-b border-borde text-xs text-texto-3">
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
              class="border-b border-borde"
            >
              <td class="px-2 py-3 text-texto-2">
                <p>{{ nombrePentest(trabajo) }}</p>
                <p class="text-xs text-texto-3">
                  {{ trabajo.servicio || '—' }}<span v-if="trabajo.version_servicio"> · {{ trabajo.version_servicio }}</span>
                  <span v-if="trabajo.owner_defecto_nombre"> · {{ trabajo.owner_defecto_nombre }}</span>
                </p>
                <p class="text-xs text-texto-3">
                  {{ trabajo.nombre_archivo || '—' }}
                </p>
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-xs text-texto-2">
                {{ fecha(trabajo.iniciado_en ?? trabajo.creado_en) }}
              </td>
              <td class="px-2 py-3">
                <InsigniaEstado
                  :texto="estadoVisible(trabajo.estado)"
                  :tono="tonoEstado(trabajo.estado)"
                />
              </td>
              <td class="min-w-40 px-2 py-3">
                <BarraProgreso
                  :porcentaje="trabajo.progreso"
                  :etiqueta="`Progress ${trabajo.progreso}%`"
                />
                <p class="mt-1 text-xs text-texto-3">
                  {{ pasoVisible(trabajo.paso_actual) }}
                </p>
              </td>
              <td class="px-2 py-3 font-mono text-xs text-texto-2">
                {{ duracion(trabajo) }}
              </td>
              <td class="px-2 py-3">
                <div class="flex flex-wrap justify-end gap-2">
                  <Boton
                    variante="fantasma"
                    @click="verActividades(trabajo.id)"
                  >
                    View activity
                  </Boton>
                  <Boton
                    v-if="trabajo.estado === 'interrumpido' && trabajo.reintentos_reanudacion < 3"
                    variante="secundario"
                    @click="reintentar(trabajo)"
                  >
                    Retry analysis
                  </Boton>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Panel>

    <Panel
      v-if="trabajoSeleccionado"
      titulo="Job activity"
    >
      <Cargando v-if="consultandoDetalle" />
      <template v-else>
        <dl class="mb-3 grid gap-2 text-sm text-texto-2 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt class="text-xs text-texto-3">
              Pentest / report
            </dt>
            <dd>{{ nombrePentest(trabajoSeleccionado) }}</dd>
          </div>
          <div>
            <dt class="text-xs text-texto-3">
              Service / version
            </dt>
            <dd>
              {{ trabajoSeleccionado.servicio || '—' }}<span v-if="trabajoSeleccionado.version_servicio"> · {{ trabajoSeleccionado.version_servicio }}</span>
            </dd>
          </div>
          <div>
            <dt class="text-xs text-texto-3">
              Owner
            </dt>
            <dd>{{ trabajoSeleccionado.owner_defecto_nombre || '—' }}</dd>
          </div>
          <div>
            <dt class="text-xs text-texto-3">
              Attempt date
            </dt>
            <dd>{{ fecha(trabajoSeleccionado.iniciado_en ?? trabajoSeleccionado.creado_en) }}</dd>
          </div>
        </dl>
        <EstadoVacio
          v-if="(trabajoSeleccionado.actividades ?? []).length === 0"
          titulo="This job has no activity yet"
        />
        <ol
          v-else
          class="space-y-2 border-l border-borde pl-4"
        >
          <li
            v-for="actividad in trabajoSeleccionado.actividades"
            :key="actividad.id_reporte"
            class="text-sm text-texto-2"
          >
            {{ actividad.mensaje ?? actividad.tipo }}
            <span
              v-if="actividad.pagina_inicio !== null"
              class="text-xs text-texto-3"
            >
              · pages {{ actividad.pagina_inicio }}–{{ actividad.pagina_fin }}
            </span>
          </li>
        </ol>
      </template>
    </Panel>
  </div>
</template>
