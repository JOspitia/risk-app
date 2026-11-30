<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import Boton from '@/components/Boton.vue'
import CampoAreaTexto from '@/components/CampoAreaTexto.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import Dialogo from '@/components/Dialogo.vue'
import { etiquetaConfianza } from '@/shared/confianza'
import type { GestionRiesgo, RiesgoDetalle } from '@/services/riesgos'

const props = defineProps<{
  abierto: boolean
  detalle: RiesgoDetalle | null
  editable: boolean
  guardando?: boolean
  confirmacion?: string
}>()

const emit = defineEmits<{
  cerrar: []
  guardar: [cambios: GestionRiesgo]
}>()

const estado = ref('abierta')
const responsable = ref('')
const fechaObjetivo = ref('')
const decision = ref('')
const fechaDecision = ref('')
const notas = ref('')
const notaHistorial = ref('')
const error = ref('')
type TipoFiltroHistorial = 'all' | 'estado' | 'seguimiento' | 'decision' | 'asignacion'
type EventoHistorial = RiesgoDetalle['historial'][number]
type GrupoHistorial = {
  id: string
  eventos: [EventoHistorial, ...EventoHistorial[]]
}

const filtroHistorial = ref<TipoFiltroHistorial>('all')
const mostrarHistorialCompleto = ref(false)
const opcionesFiltroHistorial: { valor: TipoFiltroHistorial; texto: string }[] = [
  { valor: 'all', texto: 'All' },
  { valor: 'estado', texto: 'Status' },
  { valor: 'seguimiento', texto: 'Follow-ups' },
  { valor: 'decision', texto: 'Decisions' },
  { valor: 'asignacion', texto: 'Assignments' },
]

const historialAgrupado = computed<GrupoHistorial[]>(() => {
  const grupos: GrupoHistorial[] = []
  for (const evento of props.detalle?.historial ?? []) {
    const esCambioGestion = ['estado', 'decision', 'asignacion', 'nota'].includes(evento.tipo)
    const grupoExistente = esCambioGestion
      ? grupos.find((grupo) => {
          const primero = grupo.eventos[0]
          return ['estado', 'decision', 'asignacion', 'nota'].includes(primero.tipo)
            && primero.creado_en === evento.creado_en
            && primero.usuario_id === evento.usuario_id
            && primero.nota === evento.nota
        })
      : undefined

    if (grupoExistente) {
      grupoExistente.eventos.push(evento)
    } else {
      grupos.push({ id: evento.id, eventos: [evento] })
    }
  }
  return grupos
})

const historialFiltrado = computed(() => historialAgrupado.value.filter((grupo) =>
  filtroHistorial.value === 'all'
  || grupo.eventos.some((evento) => evento.tipo === filtroHistorial.value),
))

const historialVisible = computed(() => mostrarHistorialCompleto.value
  ? historialFiltrado.value
  : historialFiltrado.value.slice(0, 5))

watch(filtroHistorial, () => {
  mostrarHistorialCompleto.value = false
})

const estados = [
  { valor: 'abierta', texto: 'Open' },
  { valor: 'en_remediacion', texto: 'In remediation' },
  { valor: 'pendiente_retest', texto: 'Pending retest' },
  { valor: 'pendiente_validacion', texto: 'Pending validation' },
  { valor: 'aceptada', texto: 'Accepted' },
  { valor: 'cerrada', texto: 'Closed' },
]
const decisiones = [
  { valor: 'aceptacion', texto: 'Acceptance' },
  { valor: 'excepcion', texto: 'Exception' },
]

watch(
  () => props.detalle,
  (detalle) => {
    if (!detalle) return
    const riesgo = detalle.riesgo
    estado.value = riesgo.estado
    responsable.value = riesgo.responsable ?? ''
    fechaObjetivo.value = riesgo.fecha_objetivo ?? ''
    decision.value = riesgo.decision ?? ''
    fechaDecision.value = riesgo.decision_fecha ?? ''
    notas.value = riesgo.notas ?? ''
    notaHistorial.value = ''
    error.value = ''
  },
  { immediate: true },
)

function guardar(): void {
  error.value = ''
  if (estado.value === 'cerrada' && !notaHistorial.value.trim() && !notas.value.trim()) {
    error.value = 'Enter a closure validation note.'
    return
  }
  if (estado.value === 'aceptada' && (!decision.value || !fechaDecision.value)) {
    error.value = 'An acceptance requires a decision type and an expiry date.'
    return
  }
  emit('guardar', {
    estado: estado.value,
    responsable: responsable.value || null,
    fecha_objetivo: fechaObjetivo.value || null,
    decision: decision.value || null,
    decision_fecha: fechaDecision.value || null,
    notas: notas.value || null,
    nota_historial: notaHistorial.value || null,
  })
}

function etiquetaCampo(valor: string): string {
  const etiquetas: Record<string, string> = {
    codigo: 'Code',
    puntaje: 'Score',
    score: 'Score',
    severidad: 'Severity',
    severity: 'Severity',
    recomendacion: 'Recommendation',
    recommendation: 'Recommendation',
    version_servicio: 'Service version',
  }
  return etiquetas[valor] ?? valor.replaceAll('_', ' ')
}

function codigoVisible(datos: Record<string, unknown>, clave: string): string {
  return typeof datos['codigo'] === 'string' ? datos['codigo'] : clave
}

function tipoEventoVisible(valor: string): string {
  const tipos: Record<string, string> = {
    seguimiento: 'Follow-up',
    estado: 'Status change',
    asignacion: 'Assignment',
    decision: 'Decision',
    nota: 'Note',
  }
  return tipos[valor] ?? valor
}

function estadoVisible(valor: string): string {
  return estados.find((opcion) => opcion.valor === valor)?.texto ?? valor
}

function nombreEventoVisible(evento: RiesgoDetalle['historial'][number]): string {
  if (evento.usuario_nombre) return evento.usuario_nombre
  return evento.usuario_id ? 'Former user' : 'Unknown user'
}

function tituloGrupoHistorial(grupo: GrupoHistorial): string {
  const tipos = new Set(grupo.eventos.map((evento) => evento.tipo))
  if (tipos.size > 1) return 'Management changes'
  return tipoEventoVisible(grupo.eventos[0].tipo)
}

function cambioHistorialVisible(evento: EventoHistorial): string {
  if (evento.tipo === 'decision') return 'Decision updated'
  if (evento.tipo === 'asignacion') return 'Owner or target date updated'
  if (evento.tipo === 'nota') return 'Management note added'
  return tipoEventoVisible(evento.tipo)
}

function fechaExactaVisible(valor: string): string {
  return new Date(valor).toLocaleString('en-US')
}

function decisionVisible(valor: string): string {
  return decisiones.find((opcion) => opcion.valor === valor)?.texto ?? valor
}

function paginasEvidencia(evidencia: Record<string, unknown>): string {
  const paginas = evidencia['paginas']
  return Array.isArray(paginas) ? paginas.join(', ') : '—'
}

function citaEvidencia(evidencia: Record<string, unknown>): string | null {
  const cita = evidencia['cita']
  return typeof cita === 'string' ? cita : null
}
</script>

<template>
  <Dialogo
    :abierto="abierto"
    :titulo="detalle?.riesgo.titulo ?? 'Vulnerability'"
    ancho="amplio"
    @cerrar="emit('cerrar')"
  >
    <template v-if="detalle">
      <div class="space-y-5">
        <p
          v-if="confirmacion"
          class="border-l-[3px] border-exito bg-superficie-2 p-3 text-sm text-exito-texto"
          role="status"
        >
          {{ confirmacion }}
        </p>
        <section
          aria-labelledby="riesgo-extraido"
          class="space-y-2"
        >
          <h3
            id="riesgo-extraido"
            class="text-sm font-semibold text-texto"
          >
            Vulnerability details
          </h3>
          <p class="text-xs text-texto-3">
            {{ detalle.riesgo.documento_nombre }} · {{ codigoVisible(detalle.riesgo.datos, detalle.riesgo.clave) }}
          </p>
          <p
            v-if="detalle.riesgo.descripcion"
            class="text-sm text-texto-2"
          >
            {{ detalle.riesgo.descripcion }}
          </p>
          <p
            v-if="detalle.riesgo.confianza"
            class="text-xs text-texto-3"
          >
            Confidence: {{ etiquetaConfianza(detalle.riesgo.confianza) }}
          </p>
          <div
            v-if="detalle.riesgo.evidencia"
            class="border-l-2 border-borde pl-3"
          >
            <p class="text-xs font-semibold text-texto-3">
              Evidence · pages {{ paginasEvidencia(detalle.riesgo.evidencia) }}
            </p>
            <blockquote
              v-if="citaEvidencia(detalle.riesgo.evidencia)"
              class="mt-1 text-sm text-texto-2"
            >
              {{ citaEvidencia(detalle.riesgo.evidencia) }}
            </blockquote>
          </div>
          <dl class="grid grid-cols-1 gap-2 border-l-2 border-borde pl-3 sm:grid-cols-2">
            <div
              v-for="(valor, clave) in detalle.riesgo.datos"
              :key="clave"
            >
              <dt class="text-xs capitalize text-texto-3">
                {{ etiquetaCampo(String(clave)) }}
              </dt>
              <dd class="text-sm text-texto-2">
                {{ Array.isArray(valor) ? valor.join(', ') : String(valor ?? '—') }}
              </dd>
            </div>
          </dl>
          <p
            v-if="!detalle.riesgo.detectado_en_analisis"
            class="text-xs text-alerta-texto"
            role="status"
          >
            This vulnerability was not found in the latest analysis. Its management history is preserved.
          </p>
        </section>

        <section
          class="space-y-3 border-t border-borde pt-4"
          aria-labelledby="riesgo-gestion"
        >
          <h3
            id="riesgo-gestion"
            class="text-sm font-semibold text-texto"
          >
            Vulnerability management
          </h3>
          <template v-if="editable">
            <p class="text-sm text-texto-3">
              Update the status, owner, or dates, then save your changes. The owner can be anyone in your organization and does not need an account.
            </p>
            <div class="grid grid-cols-1 gap-3 md:grid-cols-2">
              <CampoSeleccion
                v-model="estado"
                etiqueta="Status"
                :opciones="estados"
              />
              <CampoTexto
                v-model="responsable"
                etiqueta="Owner"
              />
              <label class="flex flex-col gap-1 text-sm font-semibold text-texto-2">
                Remediation target date
                <input
                  v-model="fechaObjetivo"
                  type="date"
                  class="h-8 border border-borde-control bg-fondo px-2 text-texto"
                >
              </label>
              <CampoSeleccion
                v-model="decision"
                etiqueta="Decision"
                :opciones="decisiones"
                placeholder="No decision"
              />
              <label class="flex flex-col gap-1 text-sm font-semibold text-texto-2">
                Decision expiry date
                <input
                  v-model="fechaDecision"
                  type="date"
                  class="h-8 border border-borde-control bg-fondo px-2 text-texto"
                >
              </label>
              <CampoAreaTexto
                v-model="notas"
                class="md:col-span-2"
                etiqueta="Ongoing management notes"
                ayuda="Persistent notes kept on this vulnerability. They are separate from dated history entries."
              />
              <CampoAreaTexto
                v-model="notaHistorial"
                class="md:col-span-2"
                etiqueta="History note for these changes (optional)"
                ayuda="This note is added to the history when you save a status, owner, date, or decision change."
              />
            </div>
            <p
              v-if="error"
              class="text-sm text-error-texto"
              role="alert"
            >
              {{ error }}
            </p>
            <Boton
              variante="primario"
              :deshabilitado="guardando"
              @click="guardar"
            >
              Save management changes
            </Boton>
          </template>
          <dl
            v-else
            class="grid grid-cols-2 gap-2 text-sm"
          >
            <dt class="text-texto-3">
              Status
            </dt><dd class="text-texto">
              {{ estadoVisible(detalle.riesgo.estado) }}
            </dd>
            <dt class="text-texto-3">
              Owner
            </dt><dd class="text-texto">
              {{ detalle.riesgo.responsable ?? 'Unassigned' }}
            </dd>
            <dt class="text-texto-3">
              Target date
            </dt><dd class="text-texto">
              {{ detalle.riesgo.fecha_objetivo ?? '—' }}
            </dd>
            <dt class="text-texto-3">
              Decision
            </dt><dd class="text-texto">
              {{ detalle.riesgo.decision ? decisionVisible(detalle.riesgo.decision) : '—' }}
            </dd>
          </dl>
        </section>

        <section
          class="space-y-2 border-t border-borde pt-4"
          aria-labelledby="riesgo-historial"
        >
          <h3
            id="riesgo-historial"
            class="text-sm font-semibold text-texto"
          >
            History
          </h3>
          <p
            v-if="historialAgrupado.length === 0"
            class="text-sm text-texto-3"
          >
            No activity recorded.
          </p>
          <template v-else>
            <div
              class="flex flex-wrap gap-2"
              role="group"
              aria-label="Filter history"
            >
              <button
                v-for="opcion in opcionesFiltroHistorial"
                :key="opcion.valor"
                type="button"
                class="h-8 border px-3 text-sm"
                :class="filtroHistorial === opcion.valor
                  ? 'border-primario bg-primario-tenue text-texto'
                  : 'border-borde-control bg-superficie-2 text-texto-3 hover:text-texto'"
                :aria-pressed="filtroHistorial === opcion.valor"
                @click="filtroHistorial = opcion.valor"
              >
                {{ opcion.texto }}
              </button>
            </div>
            <p
              v-if="historialFiltrado.length === 0"
              class="text-sm text-texto-3"
            >
              No history entries match this filter.
            </p>
            <ol
              v-if="historialFiltrado.length > 0"
              class="relative space-y-0 pl-5 before:absolute before:bottom-3 before:left-[7px] before:top-3 before:w-px before:bg-borde"
            >
              <li
                v-for="grupo in historialVisible"
                :key="grupo.id"
                class="relative border-b border-borde py-3 first:pt-1 last:border-b-0 last:pb-1"
              >
                <span
                  class="absolute -left-[19px] top-4 h-2 w-2 rounded-full border border-primario bg-superficie"
                  aria-hidden="true"
                />
                <div class="border border-borde bg-superficie-2 p-3">
                  <div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
                    <p class="text-sm font-semibold text-texto">
                      {{ tituloGrupoHistorial(grupo) }}
                    </p>
                    <p class="text-xs text-texto-3">
                      {{ nombreEventoVisible(grupo.eventos[0]) }}
                      <span aria-hidden="true"> · </span>
                      <time
                        :datetime="grupo.eventos[0].creado_en"
                        :title="grupo.eventos[0].creado_en"
                      >
                        {{ fechaExactaVisible(grupo.eventos[0].creado_en) }}
                      </time>
                    </p>
                  </div>
                  <ul
                    v-if="grupo.eventos.length > 1"
                    class="mt-2 space-y-1 text-sm text-texto-2"
                  >
                    <li
                      v-for="evento in grupo.eventos"
                      :key="evento.id"
                      class="flex flex-wrap items-center gap-2"
                    >
                      <template v-if="evento.tipo === 'estado' && evento.estado_anterior && evento.estado_nuevo">
                        <span>{{ cambioHistorialVisible(evento) }}:</span>
                        <span class="border border-borde-control bg-superficie px-2 py-1">
                          {{ estadoVisible(evento.estado_anterior) }}
                        </span>
                        <span
                          aria-hidden="true"
                          class="text-texto-3"
                        >→</span>
                        <span class="border border-primario bg-primario-tenue px-2 py-1">
                          {{ estadoVisible(evento.estado_nuevo) }}
                        </span>
                      </template>
                      <span v-else>{{ cambioHistorialVisible(evento) }}</span>
                    </li>
                  </ul>
                  <div
                    v-else-if="grupo.eventos[0].tipo === 'estado' && grupo.eventos[0].estado_anterior && grupo.eventos[0].estado_nuevo"
                    class="mt-2 flex flex-wrap items-center gap-2 text-sm font-semibold text-texto"
                  >
                    <span class="border border-borde-control bg-superficie px-2 py-1">
                      {{ estadoVisible(grupo.eventos[0].estado_anterior) }}
                    </span>
                    <span
                      aria-hidden="true"
                      class="text-texto-3"
                    >→</span>
                    <span class="border border-primario bg-primario-tenue px-2 py-1">
                      {{ estadoVisible(grupo.eventos[0].estado_nuevo) }}
                    </span>
                  </div>
                  <p
                    v-else-if="grupo.eventos[0].tipo !== 'seguimiento' && grupo.eventos[0].tipo !== 'nota'"
                    class="mt-1 text-sm text-texto-2"
                  >
                    {{ cambioHistorialVisible(grupo.eventos[0]) }}
                  </p>
                  <blockquote
                    v-if="grupo.eventos[0].nota"
                    class="mt-2 border-l-2 border-borde bg-fondo px-3 py-2 text-sm whitespace-pre-wrap text-texto-2"
                  >
                    {{ grupo.eventos[0].nota }}
                  </blockquote>
                </div>
              </li>
            </ol>
            <Boton
              v-if="historialFiltrado.length > 5"
              variante="fantasma"
              @click="mostrarHistorialCompleto = !mostrarHistorialCompleto"
            >
              {{ mostrarHistorialCompleto ? 'Show fewer entries' : `View full history (${historialFiltrado.length - 5} older)` }}
            </Boton>
          </template>
        </section>
      </div>
    </template>
  </Dialogo>
</template>
