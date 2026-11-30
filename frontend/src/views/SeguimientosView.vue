<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import CampoAreaTexto from '@/components/CampoAreaTexto.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import {
  listarSeguimientos,
  listarSeguimientosPentest,
  registrarSeguimientoPentest,
} from '@/services/riesgos'
import type { SeguimientoPentest } from '@/services/riesgos'
import { abrirRespuestaRiesgo, listarRespuestasPentest } from '@/services/respuestasRiesgo'
import type { RespuestaPentest } from '@/services/respuestasRiesgo'

type Pentest = {
  documento_id: string
  nombre_archivo: string
  servicio?: string | null
  version_servicio?: string | null
  nombre_evaluacion?: string | null
  fecha_vencimiento?: string | null
}

type GrupoPentests = { servicio: string; versiones: { version: string; reportes: Pentest[] }[] }

const pentests = ref<Pentest[]>([])
const cargando = ref(true)
const error = ref('')
const seguimientos = ref<SeguimientoPentest[]>([])
const respuestasPorPentest = ref<Record<string, RespuestaPentest[]>>({})
const pentestExpandido = ref<string | null>(null)
const busquedaHistorial = ref('')
const estadoCorreoHistorial = ref('')
const borradorSeguimiento = ref<{
  documentoId: string
  riesgoIds: string[]
  asunto: string
  nota: string
  destinatarios: string
} | null>(null)
const guardandoSeguimiento = ref(false)
const mensaje = ref('')
const tonoMensaje = ref<'error' | 'exito'>('exito')
const pentestsAgrupados = computed<GrupoPentests[]>(() => {
  const servicios = new Map<string, Map<string, Pentest[]>>()
  for (const pentest of pentests.value) {
    const servicio = pentest.servicio || 'Service not specified'
    const version = pentest.version_servicio || 'Version not specified'
    const versiones = servicios.get(servicio) ?? new Map<string, Pentest[]>()
    const reportes = versiones.get(version) ?? []
    reportes.push(pentest)
    versiones.set(version, reportes)
    servicios.set(servicio, versiones)
  }
  return [...servicios.entries()].map(([servicio, versiones]) => ({
    servicio,
    versiones: [...versiones.entries()].map(([version, reportes]) => ({ version, reportes })),
  }))
})

const seguimientosAgrupados = computed(() => {
  const grupos = new Map<string, { seguimiento: SeguimientoPentest; elementos: SeguimientoPentest[] }>()
  for (const seguimiento of seguimientos.value) {
    const grupo = grupos.get(seguimiento.documento_id) ?? { seguimiento, elementos: [] }
    grupo.elementos.push(seguimiento)
    grupos.set(seguimiento.documento_id, grupo)
  }
  const consulta = busquedaHistorial.value.trim().toLocaleLowerCase()
  return [...grupos.values()].map((grupo) => ({
    ...grupo,
    elementos: grupo.elementos.filter((seguimiento) =>
      (!estadoCorreoHistorial.value || seguimiento.correo_estado === estadoCorreoHistorial.value)
      && (!consulta || [
        seguimiento.servicio,
        seguimiento.version_servicio,
        seguimiento.nombre_evaluacion,
        seguimiento.documento_nombre,
        seguimiento.nota,
        ...seguimiento.vulnerabilidades.map((vulnerabilidad) =>
          `${vulnerabilidad.clave} ${vulnerabilidad.titulo}`),
      ].some((valor) => valor?.toLocaleLowerCase().includes(consulta))),
    ),
  })).filter((grupo) => grupo.elementos.length > 0)
})

const cantidadSeguimientosVisibles = computed(() =>
  seguimientosAgrupados.value.reduce((total, grupo) => total + grupo.elementos.length, 0),
)

const filtrosHistorialActivos = computed(() =>
  Boolean(busquedaHistorial.value.trim() || estadoCorreoHistorial.value),
)

onMounted(async () => {
  try {
    const respuesta = await cliente.GET('/api/v1/documentos', {
      params: { query: { page: 1, size: 100 } },
    })
    if (!respuesta.response.ok) {
      throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    }
    const pendientes = await listarSeguimientos()
    const documentosPendientes = new Set(pendientes.map((riesgo) => riesgo.documento_id))
    pentests.value = (respuesta.data?.data?.documentos ?? []).filter((documento) =>
      documentosPendientes.has(documento.documento_id),
    )
    seguimientos.value = await listarSeguimientosPentest()
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load pentests.'
  } finally {
    cargando.value = false
  }
})

async function cargarRespuestas(documentoId: string): Promise<void> {
  if (pentestExpandido.value === documentoId) {
    pentestExpandido.value = null
    return
  }
  pentestExpandido.value = documentoId
  try {
    respuestasPorPentest.value[documentoId] = await listarRespuestasPentest(documentoId)
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load response PDFs.'
  }
}

async function verRespuesta(ruta: string): Promise<void> {
  try {
    const url = await abrirRespuestaRiesgo(ruta)
    window.open(url, '_blank', 'noopener,noreferrer')
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not open the response PDF.'
  }
}

function prepararSeguimiento(seguimiento: SeguimientoPentest): void {
  const nombre = seguimiento.nombre_evaluacion || seguimiento.documento_nombre
  borradorSeguimiento.value = {
    documentoId: seguimiento.documento_id,
    riesgoIds: seguimiento.vulnerabilidades.map((vulnerabilidad) => vulnerabilidad.riesgo_id),
    asunto: `Follow-up - ${nombre}`,
    nota: notaVisible(seguimiento.nota),
    destinatarios: seguimiento.destinatarios.join(', '),
  }
}

function estadoCorreo(estado: string): string {
  if (estado === 'enviado') return 'Email sent'
  if (estado === 'error') return 'Email delivery failed'
  return 'Email not sent'
}

function tonoCorreo(estado: string): 'exito' | 'error' | 'neutro' {
  if (estado === 'enviado') return 'exito'
  if (estado === 'error') return 'error'
  return 'neutro'
}

function accionCorreo(seguimiento: SeguimientoPentest): string {
  if (seguimiento.correo_estado === 'enviado') return 'Edit and send a new email'
  if (seguimiento.correo_estado === 'error') return 'Edit and retry email'
  return 'Edit and send email'
}

function notaVisible(nota: string): string {
  return nota.replace(
    /\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b/gi,
    'Finding',
  )
}

async function guardarSeguimiento(enviarCorreo: boolean): Promise<void> {
  const borrador = borradorSeguimiento.value
  if (!borrador) return
  guardandoSeguimiento.value = true
  error.value = ''
  mensaje.value = ''
  try {
    const correoEstado = await registrarSeguimientoPentest(
      borrador.documentoId,
      borrador.riesgoIds,
      borrador.nota,
      enviarCorreo
        ? borrador.destinatarios.split(/[;,\n]/).map((valor) => valor.trim()).filter(Boolean)
        : [],
    )
    mensaje.value = correoEstado === 'error'
      ? 'Follow-up saved, but email delivery failed. Check the API logs for the SMTP failure category.'
      : correoEstado === 'enviado'
        ? 'Follow-up saved and email sent.'
        : 'Follow-up saved without sending an email.'
    tonoMensaje.value = correoEstado === 'error' ? 'error' : 'exito'
    borradorSeguimiento.value = null
    seguimientos.value = await listarSeguimientosPentest()
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not save the follow-up.'
  } finally {
    guardandoSeguimiento.value = false
  }
}
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Pending follow-ups
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Review pentests and record follow-ups for one or more vulnerabilities.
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
      <RouterLink
        to="/reportes"
        class="pb-2 text-enlace"
      >Reports</RouterLink>
    </nav>
    <AvisoEnLinea
      v-if="error"
      :mensaje="error"
      tono="error"
    />
    <AvisoEnLinea
      v-if="mensaje"
      :mensaje="mensaje"
      :tono="tonoMensaje"
    />
    <Cargando v-else-if="cargando" />
    <section
      v-else
      class="space-y-3"
    >
      <h2 class="text-lg font-semibold text-texto">
        Pentests
      </h2>
      <p
        v-if="pentests.length === 0"
        class="text-sm text-texto-3"
      >
        No pentests have been uploaded yet.
      </p>
      <section
        v-for="servicio in pentestsAgrupados"
        :key="servicio.servicio"
        class="space-y-3"
      >
        <h3 class="font-semibold text-texto">
          {{ servicio.servicio }}
        </h3>
        <div
          v-for="version in servicio.versiones"
          :key="version.version"
          class="space-y-2 border-l-2 border-borde pl-4"
        >
          <h4 class="text-sm font-medium text-texto-2">
            Version {{ version.version }}
          </h4>
          <article
            v-for="pentest in version.reportes"
            :key="pentest.documento_id"
            class="flex flex-wrap items-center justify-between gap-3 border border-borde bg-superficie p-4"
          >
            <div>
              <p class="font-semibold text-texto">
                {{ pentest.nombre_evaluacion || pentest.nombre_archivo }}
              </p>
              <p class="text-xs text-texto-3">
                {{ pentest.fecha_vencimiento ? `Expires ${pentest.fecha_vencimiento}` : 'No expiration date set' }}
              </p>
            </div>
            <div class="flex flex-wrap justify-end gap-2">
              <RouterLink
                class="text-enlace underline"
                :to="{ path: '/riesgos', query: { documento_id: pentest.documento_id } }"
              >Select vulnerabilities and follow up</RouterLink>
              <Boton
                variante="fantasma"
                @click="cargarRespuestas(pentest.documento_id)"
              >
                {{ pentestExpandido === pentest.documento_id ? 'Hide response PDFs' : 'View response PDFs' }}
              </Boton>
            </div>
            <ul
              v-if="pentestExpandido === pentest.documento_id"
              class="w-full space-y-1 text-sm"
            >
              <li
                v-if="(respuestasPorPentest[pentest.documento_id] ?? []).length === 0"
                class="text-texto-3"
              >
                No response PDFs have been uploaded for this pentest.
              </li>
              <li
                v-for="archivo in respuestasPorPentest[pentest.documento_id]"
                :key="archivo.id"
              >
                <Boton
                  variante="fantasma"
                  @click="verRespuesta(archivo.ruta_archivo)"
                >
                  {{ archivo.clave }} · {{ archivo.titulo }} — {{ archivo.nombre_archivo }} · {{ new Date(archivo.creado_en).toLocaleDateString() }}
                </Boton>
              </li>
            </ul>
          </article>
        </div>
      </section>
    </section>
    <section class="space-y-3 border-t border-borde pt-4">
      <h2 class="font-semibold text-texto">
        Follow-up history ({{ filtrosHistorialActivos
          ? `${cantidadSeguimientosVisibles} of ${seguimientos.length}`
          : seguimientos.length }})
      </h2>
      <section class="space-y-3 pt-2">
        <div class="grid gap-3 md:grid-cols-[minmax(0,1fr)_14rem]">
          <CampoTexto
            v-model="busquedaHistorial"
            etiqueta="Search follow-up history"
            placeholder="Report, vulnerability, or note"
          />
          <CampoSeleccion
            v-model="estadoCorreoHistorial"
            etiqueta="Email status"
            :opciones="[
              { valor: 'enviado', texto: 'Email sent' },
              { valor: 'error', texto: 'Delivery failed' },
              { valor: 'no_solicitado', texto: 'Not sent' },
            ]"
            placeholder="All email statuses"
          />
        </div>
        <p
          v-if="seguimientosAgrupados.length === 0"
          class="text-sm text-texto-3"
        >
          {{ seguimientos.length === 0 ? 'No follow-ups have been recorded yet.' : 'No follow-ups match these filters.' }}
        </p>
        <section
          v-for="grupo in seguimientosAgrupados"
          :key="grupo.seguimiento.documento_id"
          class="space-y-2"
          :aria-label="`Follow-up history for ${grupo.seguimiento.servicio || 'service not specified'}`"
        >
          <header class="border-b border-borde pb-2">
            <h3 class="font-semibold text-texto">
              {{ grupo.seguimiento.servicio || 'Service not specified' }} · {{ grupo.seguimiento.version_servicio || 'Version not specified' }}
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              {{ grupo.seguimiento.nombre_evaluacion || grupo.seguimiento.documento_nombre }}
            </p>
          </header>
          <ol class="relative space-y-0 pl-5 before:absolute before:bottom-3 before:left-[7px] before:top-3 before:w-px before:bg-borde">
            <li
              v-for="seguimiento in grupo.elementos"
              :key="seguimiento.id"
              class="relative border-b border-borde py-3 first:pt-1 last:border-b-0 last:pb-1"
            >
              <span
                class="absolute -left-[19px] top-4 h-2 w-2 rounded-full border border-primario bg-superficie"
                aria-hidden="true"
              />
              <article class="border border-borde bg-superficie-2 p-3">
                <header class="flex flex-wrap items-start justify-between gap-3 border-b border-borde pb-2">
                  <div>
                    <h4 class="text-sm font-semibold text-texto">
                      Follow-up
                    </h4>
                    <time
                      class="mt-1 block text-xs text-texto-3"
                      :datetime="seguimiento.creado_en"
                      :title="seguimiento.creado_en"
                    >
                      {{ new Date(seguimiento.creado_en).toLocaleString('en-US') }}
                    </time>
                  </div>
                  <InsigniaEstado
                    :texto="estadoCorreo(seguimiento.correo_estado)"
                    :tono="tonoCorreo(seguimiento.correo_estado)"
                  />
                </header>
                <div class="grid gap-3 pt-3 md:grid-cols-[minmax(0,1fr)_auto]">
                  <div class="min-w-0 space-y-3">
                    <section aria-label="Selected vulnerabilities">
                      <h5 class="text-xs font-semibold uppercase tracking-wide text-texto-3">
                        Selected vulnerabilities ({{ seguimiento.vulnerabilidades.length }})
                      </h5>
                      <ul class="mt-1 space-y-1">
                        <li
                          v-for="vulnerabilidad in seguimiento.vulnerabilidades"
                          :key="vulnerabilidad.riesgo_id"
                          class="flex flex-wrap items-baseline gap-x-2 text-sm"
                        >
                          <span class="font-mono text-xs text-primario-texto">{{ vulnerabilidad.clave }}</span>
                          <span class="text-texto">{{ vulnerabilidad.titulo }}</span>
                        </li>
                      </ul>
                    </section>
                    <section aria-label="Follow-up note">
                      <h5 class="text-xs font-semibold uppercase tracking-wide text-texto-3">
                        Follow-up note
                      </h5>
                      <blockquote class="mt-1 whitespace-pre-wrap break-words border-l-2 border-borde bg-fondo px-3 py-2 text-sm text-texto-2">
                        {{ notaVisible(seguimiento.nota) }}
                      </blockquote>
                    </section>
                  </div>
                  <div class="flex items-start md:border-l md:border-borde md:pl-3">
                    <Boton
                      variante="secundario"
                      :deshabilitado="guardandoSeguimiento"
                      @click="prepararSeguimiento(seguimiento)"
                    >
                      {{ accionCorreo(seguimiento) }}
                    </Boton>
                  </div>
                </div>
              </article>
            </li>
          </ol>
        </section>
      </section>
    </section>
    <section
      v-if="borradorSeguimiento"
      class="space-y-3 border border-borde bg-superficie p-4"
      aria-labelledby="history-follow-up-draft-title"
    >
      <h2
        id="history-follow-up-draft-title"
        class="font-semibold text-texto"
      >
        Review and edit the follow-up
      </h2>
      <p class="text-sm text-texto-3">
        The original entry stays unchanged. Saving your edits creates a new follow-up; if the original email was sent, you can send this new version too.
      </p>
      <p class="text-sm font-medium text-texto-2">
        {{ borradorSeguimiento.asunto }}
      </p>
      <CampoAreaTexto
        v-model="borradorSeguimiento.nota"
        etiqueta="Follow-up email and saved note"
        :filas="12"
      />
      <CampoTexto
        v-model="borradorSeguimiento.destinatarios"
        etiqueta="Email recipients"
        ayuda="Separate multiple addresses with commas or semicolons."
      />
      <div class="flex flex-wrap gap-2">
        <Boton
          variante="secundario"
          :deshabilitado="guardandoSeguimiento || !borradorSeguimiento.nota.trim()"
          @click="guardarSeguimiento(false)"
        >
          Save without sending
        </Boton>
        <Boton
          :deshabilitado="guardandoSeguimiento || !borradorSeguimiento.nota.trim() || !borradorSeguimiento.destinatarios.trim()"
          @click="guardarSeguimiento(true)"
        >
          Save and send email
        </Boton>
        <Boton
          variante="fantasma"
          :deshabilitado="guardandoSeguimiento"
          @click="borradorSeguimiento = null"
        >
          Cancel
        </Boton>
      </div>
    </section>
  </div>
</template>
