<script setup lang="ts">
import { ref, watch } from 'vue'

import Boton from '@/components/Boton.vue'
import CampoAreaTexto from '@/components/CampoAreaTexto.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import Dialogo from '@/components/Dialogo.vue'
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
  seguimiento: [nota: string]
}>()

const estado = ref('abierta')
const responsable = ref('')
const fechaObjetivo = ref('')
const decision = ref('')
const fechaDecision = ref('')
const notas = ref('')
const notaHistorial = ref('')
const nuevaNota = ref('')
const error = ref('')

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
    nuevaNota.value = ''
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

function agregarSeguimiento(): void {
  const nota = nuevaNota.value.trim()
  if (!nota) {
    error.value = 'Enter a note to record the follow-up.'
    return
  }
  emit('seguimiento', nota)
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
            Confidence: {{ detalle.riesgo.confianza }}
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
                etiqueta="Management notes"
              />
              <CampoAreaTexto
                v-model="notaHistorial"
                class="md:col-span-2"
                etiqueta="Change note (optional)"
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

            <div class="space-y-2 border-t border-borde pt-3">
              <p class="text-sm text-texto-3">
                A follow-up adds a dated note to the history; it does not change the status, owner, or target date. After a follow-up is recorded this month, the vulnerability leaves the pending follow-ups list until next month. It remains in All vulnerabilities and in this history.
              </p>
              <CampoAreaTexto
                v-model="nuevaNota"
                etiqueta="Follow-up note"
              />
              <Boton
                variante="secundario"
                :deshabilitado="guardando"
                @click="agregarSeguimiento"
              >
                Add follow-up
              </Boton>
            </div>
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
            v-if="detalle.historial.length === 0"
            class="text-sm text-texto-3"
          >
            No activity recorded.
          </p>
          <ol
            v-else
            class="space-y-2"
          >
            <li
              v-for="evento in detalle.historial"
              :key="evento.id"
              class="border-l-2 border-borde pl-3"
            >
              <p class="text-sm text-texto">
                {{ tipoEventoVisible(evento.tipo) }} · {{ evento.nota ?? '' }}
              </p>
              <p class="text-xs text-texto-3">
                User: {{ evento.usuario_id ?? 'Deleted user' }}
              </p>
              <time class="text-xs text-texto-3">{{ new Date(evento.creado_en).toLocaleString('en-US') }}</time>
            </li>
          </ol>
        </section>
      </div>
    </template>
  </Dialogo>
</template>
