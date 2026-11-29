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
    error.value = fallo instanceof Error ? fallo.message : 'No se pudo consultar el seguimiento.'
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
    error.value = fallo instanceof Error ? fallo.message : 'No se pudo consultar el detalle del trabajo.'
  } finally {
    if (mostrarCarga) consultandoDetalle.value = false
  }
}

function estadoVisible(estado: string): string {
  const etiquetas: Record<string, string> = {
    en_cola: 'En cola',
    en_proceso: 'En proceso',
    completado: 'Completado',
    error: 'Error',
    cancelado: 'Cancelado',
    interrumpido: 'Interrumpido',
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

function duracion(trabajo: Trabajo): string {
  const segundos = Math.floor((trabajo.duracion_ms ?? 0) / 1000)
  return `${String(Math.floor(segundos / 60)).padStart(2, '0')}:${String(segundos % 60).padStart(2, '0')}`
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
          Seguimiento de análisis
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          Estado, progreso y actividades de los análisis iniciados por ti.
        </p>
      </div>
      <Boton
        variante="secundario"
        @click="cargarTrabajos"
      >
        Actualizar
      </Boton>
    </header>

    <p
      v-if="error"
      class="border border-error-borde bg-error-tenue p-3 text-sm text-error-texto"
      role="alert"
    >
      {{ error }}
    </p>

    <Panel titulo="Trabajos recientes">
      <Cargando v-if="cargando" />
      <EstadoVacio
        v-else-if="trabajos.length === 0"
        titulo="No hay análisis iniciados"
        texto="Cuando inicies un análisis desde un documento, su estado aparecerá aquí."
      />
      <div
        v-else
        class="overflow-x-auto"
      >
        <table class="w-full border-collapse text-left text-sm">
          <caption class="sr-only">
            Trabajos de análisis recientes
          </caption>
          <thead>
            <tr class="border-b border-borde text-xs text-texto-3">
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Documento
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Estado
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Progreso
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Tiempo
              </th>
              <th
                scope="col"
                class="px-2 py-2 font-medium"
              >
                Acción
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="trabajo in trabajos"
              :key="trabajo.id"
              class="border-b border-borde"
            >
              <td class="px-2 py-3 font-mono text-xs text-texto-2">
                {{ trabajo.documento_id }}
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
                  :etiqueta="`Progreso ${trabajo.progreso}%`"
                />
                <p class="mt-1 text-xs text-texto-3">
                  {{ trabajo.paso_actual ?? 'Esperando inicio' }}
                </p>
              </td>
              <td class="px-2 py-3 font-mono text-xs text-texto-2">
                {{ duracion(trabajo) }}
              </td>
              <td class="px-2 py-3">
                <button
                  class="text-sm text-enlace underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-primario"
                  type="button"
                  @click="verActividades(trabajo.id)"
                >
                  Ver actividades
                </button>
                <button
                  v-if="trabajo.estado === 'interrumpido' && trabajo.reintentos_reanudacion < 3"
                  class="ml-3 text-sm text-enlace underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-primario"
                  type="button"
                  @click="reintentar(trabajo)"
                >
                  Reintentar análisis
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Panel>

    <Panel
      v-if="trabajoSeleccionado"
      titulo="Actividades del trabajo"
    >
      <Cargando v-if="consultandoDetalle" />
      <template v-else>
        <p class="mb-3 text-xs text-texto-3">
          Trabajo {{ trabajoSeleccionado.id }}
        </p>
        <EstadoVacio
          v-if="(trabajoSeleccionado.actividades ?? []).length === 0"
          titulo="Este trabajo todavía no tiene actividades"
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
              · páginas {{ actividad.pagina_inicio }}–{{ actividad.pagina_fin }}
            </span>
          </li>
        </ol>
      </template>
    </Panel>
  </div>
</template>
