<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import PortafolioListaRiesgos from '@/components/PortafolioListaRiesgos.vue'
import CampoAreaTexto from '@/components/CampoAreaTexto.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import { actualizarPentest, listarRiesgos, registrarSeguimientoPentest } from '@/services/riesgos'
import type { DatosPentest, Riesgo } from '@/services/riesgos'
import {
  abrirRespuestaRiesgo,
  listarArchivosRespuestaPentest,
  listarRespuestasRiesgo,
  subirRespuestaPentest,
  subirRespuestaRiesgo,
} from '@/services/respuestasRiesgo'
import type { RespuestaRiesgo } from '@/services/respuestasRiesgo'

type Pentest = {
  documento_id: string
  nombre_archivo: string
  servicio?: string | null
  version_servicio?: string | null
  nombre_evaluacion?: string | null
  owner_defecto_nombre?: string | null
  owner_defecto_email?: string | null
  fecha_reporte?: string | null
  fecha_vencimiento?: string | null
}
type GrupoPentests = {
  servicio: string
  versiones: { version: string; reportes: Pentest[] }[]
}

const route = useRoute()
const router = useRouter()
const pentests = ref<Pentest[]>([])
const cargando = ref(false)
const error = ref('')
const riesgosPentestInline = ref<Record<string, Riesgo[]>>({})
const cargandoRiesgosInline = ref<Record<string, boolean>>({})
const erroresRiesgosInline = ref<Record<string, string>>({})
const riesgosPentest = ref<Riesgo[]>([])
const filtroVulnerabilidades = ref('')
const estadoFiltroVulnerabilidades = ref('')
const respuestas = ref<Record<string, RespuestaRiesgo[]>>({})
const respuestasPentest = ref<RespuestaRiesgo[]>([])
const riesgosSeleccionados = ref<string[]>([])
const vulnerabilidadesFiltradas = computed(() => {
  const consulta = filtroVulnerabilidades.value.trim().toLocaleLowerCase()
  return riesgosPentest.value.filter((riesgo) =>
    (!estadoFiltroVulnerabilidades.value || riesgo.estado === estadoFiltroVulnerabilidades.value)
    && (!consulta || [codigoVisible(riesgo), riesgo.titulo, riesgo.descripcion ?? '']
      .some((valor) => valor.toLocaleLowerCase().includes(consulta))),
  )
})
const notaSeguimiento = ref('')
const guardandoSeguimiento = ref(false)
const mensaje = ref('')
const tonoMensaje = ref<'error' | 'exito'>('exito')
const editandoPentest = ref(false)
const guardandoPentest = ref(false)
const formularioPentest = ref<DatosPentest | null>(null)
const borradorSeguimiento = ref<{
  documentoId: string
  riesgoIds: string[]
  asunto: string
  nota: string
  destinatarios: string
} | null>(null)
const pentestSeleccionado = computed(() => typeof route.query.documento_id === 'string'
  ? pentests.value.find((pentest) => pentest.documento_id === route.query.documento_id) ?? null
  : null)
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

function codigoVisible(riesgo: Riesgo): string {
  const codigo = riesgo.datos['codigo']
  if (typeof codigo === 'string' && codigo.trim()) return codigo
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(riesgo.clave) ? 'Finding' : riesgo.clave
}

function estadoVisible(estado: string): string {
  const etiquetas: Record<string, string> = {
    abierta: 'Open',
    en_remediacion: 'In remediation',
    pendiente_retest: 'Pending retest',
    pendiente_validacion: 'Pending validation',
    aceptada: 'Accepted',
    cerrada: 'Closed',
  }
  return etiquetas[estado] ?? estado
}

function ordenarPorFechaObjetivo(riesgos: Riesgo[]): Riesgo[] {
  return [...riesgos].sort((primero, segundo) => {
    if (primero.vencido !== segundo.vencido) return primero.vencido ? -1 : 1
    if (!primero.fecha_objetivo && !segundo.fecha_objetivo) return 0
    if (!primero.fecha_objetivo) return 1
    if (!segundo.fecha_objetivo) return -1
    return primero.fecha_objetivo.localeCompare(segundo.fecha_objetivo)
  })
}

function fechaObjetivoVisible(riesgo: Riesgo): string {
  if (!riesgo.fecha_objetivo) return 'No target date'
  const [year, month, day] = riesgo.fecha_objetivo.split('-').map(Number)
  const fecha = Date.UTC(year ?? 0, (month ?? 1) - 1, day ?? 1)
  const hoy = new Date()
  const hoyUtc = Date.UTC(hoy.getUTCFullYear(), hoy.getUTCMonth(), hoy.getUTCDate())
  const dias = Math.round((fecha - hoyUtc) / 86_400_000)
  const fechaTexto = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' })
    .format(new Date(fecha))
  if (riesgo.vencido || dias < 0) return `Overdue · ${fechaTexto}`
  if (dias === 0) return `Due today · ${fechaTexto}`
  return `Due in ${dias} days · ${fechaTexto}`
}

async function cargarHallazgosPentest(documentoId: string): Promise<void> {
  if (riesgosPentestInline.value[documentoId] || cargandoRiesgosInline.value[documentoId]) return
  cargandoRiesgosInline.value[documentoId] = true
  delete erroresRiesgosInline.value[documentoId]
  try {
    const resultado = await listarRiesgos({ documento_id: documentoId, size: 100 })
    riesgosPentestInline.value[documentoId] = ordenarPorFechaObjetivo(resultado.datos)
  } catch (fallo) {
    erroresRiesgosInline.value[documentoId] = fallo instanceof Error
      ? fallo.message
      : 'Could not load pentest vulnerabilities.'
  } finally {
    cargandoRiesgosInline.value[documentoId] = false
  }
}

function alExpandirPentest(evento: Event, documentoId: string): void {
  if ((evento.currentTarget as HTMLDetailsElement).open) void cargarHallazgosPentest(documentoId)
}

onMounted(async () => {
  cargando.value = true
  try {
    const respuesta = await cliente.GET('/api/v1/documentos', { params: { query: { page: 1, size: 100 } } })
    if (!respuesta.response.ok) throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    pentests.value = respuesta.data?.data?.documentos ?? []
    if (typeof route.query.documento_id === 'string') {
      await cargarRiesgosPentest(route.query.documento_id)
    }
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load pentests.'
  } finally {
    cargando.value = false
  }
})

watch(() => route.query.documento_id, (documentoId) => {
  if (typeof documentoId === 'string') void cargarRiesgosPentest(documentoId)
})

function abrirPentest(documentoId: string): void {
  void router.push({ query: { documento_id: documentoId } })
  void cargarRiesgosPentest(documentoId)
}

function iniciarEdicionPentest(): void {
  const pentest = pentestSeleccionado.value
  if (!pentest) return
  formularioPentest.value = {
    servicio: pentest.servicio ?? '',
    version_servicio: pentest.version_servicio ?? '',
    nombre_evaluacion: pentest.nombre_evaluacion ?? '',
    owner_defecto_nombre: pentest.owner_defecto_nombre ?? '',
    owner_defecto_email: pentest.owner_defecto_email ?? '',
    fecha_reporte: pentest.fecha_reporte ?? null,
    fecha_vencimiento: pentest.fecha_vencimiento ?? null,
  }
  editandoPentest.value = true
  error.value = ''
}

async function guardarPentest(): Promise<void> {
  const pentest = pentestSeleccionado.value
  const formulario = formularioPentest.value
  if (!pentest || !formulario) return
  guardandoPentest.value = true
  error.value = ''
  mensaje.value = ''
  try {
    const actualizado = await actualizarPentest(pentest.documento_id, formulario)
    if (actualizado) {
      pentests.value = pentests.value.map((fila) => fila.documento_id === actualizado.documento_id
        ? { ...fila, ...actualizado }
        : fila)
    }
    editandoPentest.value = false
    formularioPentest.value = null
    mensaje.value = 'Pentest details updated. Existing vulnerability owners were not changed.'
    tonoMensaje.value = 'exito'
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not update pentest details.'
  } finally {
    guardandoPentest.value = false
  }
}

async function cargarRiesgosPentest(documentoId: string): Promise<void> {
  try {
    const resultado = await listarRiesgos({ documento_id: documentoId, size: 100 })
    riesgosPentest.value = resultado.datos
    const [archivosPentest, archivosVulnerabilidades] = await Promise.all([
      listarArchivosRespuestaPentest(documentoId),
      Promise.all(resultado.datos.map(async (riesgo) => [
        riesgo.id,
        await listarRespuestasRiesgo(riesgo.id),
      ] as const)),
    ])
    respuestasPentest.value = archivosPentest
    respuestas.value = Object.fromEntries(archivosVulnerabilidades)
    riesgosSeleccionados.value = []
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load pentest findings.'
  }
}

async function cargarPdfRespuestaPentest(evento: Event): Promise<void> {
  const entrada = evento.target as HTMLInputElement
  const archivo = entrada.files?.[0]
  const documentoId = pentestSeleccionado.value?.documento_id
  if (!archivo || !documentoId) return
  try {
    await subirRespuestaPentest(documentoId, archivo)
    respuestasPentest.value = await listarArchivosRespuestaPentest(documentoId)
    mensaje.value = 'Pentest response PDF uploaded privately.'
    tonoMensaje.value = 'exito'
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not upload the pentest response PDF.'
  } finally {
    entrada.value = ''
  }
}

async function cargarPdfRespuesta(riesgoId: string, evento: Event): Promise<void> {
  const entrada = evento.target as HTMLInputElement
  const archivo = entrada.files?.[0]
  if (!archivo) return
  try {
    await subirRespuestaRiesgo(riesgoId, archivo)
    respuestas.value[riesgoId] = await listarRespuestasRiesgo(riesgoId)
    mensaje.value = 'Response PDF uploaded privately.'
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not upload the response PDF.'
  } finally {
    entrada.value = ''
  }
}

async function abrirPdfRespuesta(ruta: string): Promise<void> {
  try {
    const url = await abrirRespuestaRiesgo(ruta)
    window.open(url, '_blank', 'noopener,noreferrer')
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not open the response PDF.'
  }
}

function abrirBorradorSeguimiento(): void {
  const pentest = pentestSeleccionado.value
  const seleccionados = riesgosPentest.value.filter((riesgo) =>
    riesgosSeleccionados.value.includes(riesgo.id),
  )
  if (!pentest || seleccionados.length === 0) return
  const nombre = pentest.nombre_evaluacion || pentest.nombre_archivo
  const vulnerabilidades = seleccionados
    .map((riesgo) => `- ${codigoVisible(riesgo)} · ${riesgo.titulo}`)
    .join('\n')
  borradorSeguimiento.value = {
    documentoId: pentest.documento_id,
    riesgoIds: seleccionados.map((riesgo) => riesgo.id),
    asunto: `Follow-up - ${nombre}`,
    nota: [
      `Follow-up - ${nombre}`,
      `Pentest: ${nombre}`,
      `Service: ${pentest.servicio || 'Service not specified'}`,
      `Service version: ${pentest.version_servicio || 'Version not specified'}`,
      `Owner: ${pentest.owner_defecto_nombre || 'Unassigned'}`,
      '',
      'Selected vulnerabilities:',
      vulnerabilidades,
      '',
      notaSeguimiento.value.trim(),
    ].join('\n'),
    destinatarios: pentest.owner_defecto_email || '',
  }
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
        : 'Follow-up saved.'
    tonoMensaje.value = correoEstado === 'error' ? 'error' : 'exito'
    notaSeguimiento.value = ''
    borradorSeguimiento.value = null
    riesgosSeleccionados.value = []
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
        Pentests
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Browse reports by service and version, then manage their findings.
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
    <Cargando v-else-if="cargando" />
    <template v-else-if="pentestSeleccionado">
      <div class="flex items-center justify-between gap-3 border-b border-borde pb-3">
        <div>
          <h2 class="text-lg font-semibold text-texto">
            {{ pentestSeleccionado.servicio }} · Version {{ pentestSeleccionado.version_servicio }}
          </h2>
          <p class="text-sm text-texto-3">
            {{ pentestSeleccionado.nombre_evaluacion }} · Owner: {{ pentestSeleccionado.owner_defecto_nombre }}
          </p>
        </div>
        <div class="flex justify-end gap-2">
          <Boton
            variante="secundario"
            @click="iniciarEdicionPentest"
          >
            Edit pentest details
          </Boton>
          <Boton
            variante="secundario"
            @click="router.replace({ query: {} })"
          >
            All pentests
          </Boton>
        </div>
      </div>
      <form
        v-if="editandoPentest && formularioPentest"
        class="space-y-4 border border-borde bg-superficie p-4"
        @submit.prevent="guardarPentest"
      >
        <div class="grid gap-3 md:grid-cols-2">
          <CampoTexto
            v-model="formularioPentest.servicio"
            etiqueta="Service"
            requerido
          />
          <CampoTexto
            v-model="formularioPentest.version_servicio"
            etiqueta="Service version"
            requerido
          />
          <CampoTexto
            v-model="formularioPentest.nombre_evaluacion"
            etiqueta="Report name"
            requerido
          />
          <CampoTexto
            v-model="formularioPentest.owner_defecto_nombre"
            etiqueta="Owner name"
            requerido
          />
          <CampoTexto
            v-model="formularioPentest.owner_defecto_email"
            etiqueta="Owner email"
            tipo="email"
            requerido
          />
          <label class="flex flex-col gap-1 text-sm font-semibold text-texto-2">
            Report date
            <input
              v-model="formularioPentest.fecha_reporte"
              type="date"
              class="h-8 border border-borde-control bg-fondo px-2 font-normal text-texto"
            >
          </label>
          <label class="flex flex-col gap-1 text-sm font-semibold text-texto-2">
            Expiration date
            <input
              v-model="formularioPentest.fecha_vencimiento"
              type="date"
              class="h-8 border border-borde-control bg-fondo px-2 font-normal text-texto"
            >
          </label>
        </div>
        <p class="text-xs text-texto-3">
          Changing the pentest owner does not reassign owners already set on individual vulnerabilities.
        </p>
        <div class="flex justify-end gap-2">
          <Boton
            type="submit"
            :deshabilitado="guardandoPentest"
          >
            {{ guardandoPentest ? 'Saving…' : 'Save pentest' }}
          </Boton>
          <Boton
            variante="secundario"
            :deshabilitado="guardandoPentest"
            @click="editandoPentest = false; formularioPentest = null"
          >
            Cancel
          </Boton>
        </div>
      </form>
      <AvisoEnLinea
        v-if="mensaje"
        :mensaje="mensaje"
        :tono="tonoMensaje"
      />
      <section class="space-y-3 border-b border-borde pb-4">
        <h3 class="font-semibold text-texto">
          Pentest response PDFs
        </h3>
        <p class="text-sm text-texto-3">
          Attach a response to this pentest, or attach it to an individual vulnerability below.
        </p>
        <ul
          v-if="respuestasPentest.length"
          class="space-y-1 text-sm"
        >
          <li
            v-for="respuesta in respuestasPentest"
            :key="respuesta.id"
          >
            <button
              class="text-enlace underline"
              type="button"
              @click="abrirPdfRespuesta(respuesta.ruta_archivo)"
            >
              {{ respuesta.nombre_archivo }} · {{ new Date(respuesta.creado_en).toLocaleDateString() }}
            </button>
          </li>
        </ul>
        <p
          v-else
          class="text-sm text-texto-3"
        >
          No response PDFs are attached to this pentest.
        </p>
        <div class="flex flex-wrap items-center gap-2 text-xs">
          <label
            for="respuesta-pdf-pentest"
            class="inline-flex h-8 cursor-pointer items-center border border-borde-control bg-superficie-2 px-3 text-texto hover:bg-superficie-3 focus-within:outline-2 focus-within:outline-primario"
          >
            Choose pentest response PDF
          </label>
          <input
            id="respuesta-pdf-pentest"
            class="sr-only"
            type="file"
            accept="application/pdf,.pdf"
            @change="cargarPdfRespuestaPentest"
          >
          <span class="text-texto-3">PDF only</span>
        </div>
      </section>
      <section class="space-y-3 border-b border-borde pb-4">
        <h3 class="font-semibold text-texto">
          Record a pentest follow-up
        </h3>
        <p class="text-sm text-texto-3">
          Select one or more vulnerabilities. Follow-ups are dated history and can be repeated without a schedule.
        </p>
        <div class="grid gap-3 sm:grid-cols-[minmax(0,1fr)_14rem]">
          <CampoTexto
            v-model="filtroVulnerabilidades"
            etiqueta="Find a vulnerability"
            placeholder="Search by title or finding ID"
          />
          <CampoSeleccion
            v-model="estadoFiltroVulnerabilidades"
            etiqueta="Filter by status"
            :opciones="[
              { valor: 'abierta', texto: 'Open' },
              { valor: 'en_remediacion', texto: 'In remediation' },
              { valor: 'pendiente_retest', texto: 'Pending retest' },
              { valor: 'pendiente_validacion', texto: 'Pending validation' },
              { valor: 'aceptada', texto: 'Accepted' },
              { valor: 'cerrada', texto: 'Closed' },
            ]"
            placeholder="All statuses"
          />
        </div>
        <div class="max-h-72 space-y-2 overflow-auto border border-borde p-3">
          <article
            v-for="riesgo in vulnerabilidadesFiltradas"
            :key="riesgo.id"
            class="space-y-2 border-b border-borde py-2 text-sm"
          >
            <label class="flex items-start gap-2">
              <input
                v-model="riesgosSeleccionados"
                type="checkbox"
                :value="riesgo.id"
              >
              <span>{{ codigoVisible(riesgo) }} · {{ riesgo.titulo }}</span>
            </label>
            <ul
              v-if="respuestas[riesgo.id]?.length"
              class="ml-6 space-y-1 text-xs"
            >
              <li
                v-for="respuesta in respuestas[riesgo.id]"
                :key="respuesta.id"
              >
                <button
                  class="text-enlace underline"
                  type="button"
                  @click="abrirPdfRespuesta(respuesta.ruta_archivo)"
                >
                  {{ respuesta.nombre_archivo }} · {{ new Date(respuesta.creado_en).toLocaleDateString() }}
                </button>
              </li>
            </ul>
            <div class="ml-6 flex flex-wrap items-center gap-2 text-xs">
              <label
                :for="`respuesta-pdf-${riesgo.id}`"
                class="inline-flex h-8 cursor-pointer items-center border border-borde-control bg-superficie-2 px-3 text-texto hover:bg-superficie-3 focus-within:outline-2 focus-within:outline-primario"
              >
                Choose response PDF
              </label>
              <input
                :id="`respuesta-pdf-${riesgo.id}`"
                class="sr-only"
                type="file"
                accept="application/pdf,.pdf"
                @change="cargarPdfRespuesta(riesgo.id, $event)"
              >
              <span class="text-texto-3">PDF only</span>
            </div>
          </article>
          <p
            v-if="vulnerabilidadesFiltradas.length === 0"
            class="text-sm text-texto-3"
          >
            {{ riesgosPentest.length === 0 ? 'No findings available for this report.' : 'No vulnerabilities match this search.' }}
          </p>
        </div>
        <CampoAreaTexto
          v-model="notaSeguimiento"
          etiqueta="Additional follow-up details"
          :filas="3"
        />
        <p class="text-sm text-texto-3">
          Save follow-up opens an editable email template. The record is saved after you choose whether to send it.
        </p>
        <div class="flex justify-end">
          <Boton
            :deshabilitado="guardandoSeguimiento || riesgosSeleccionados.length === 0 || !notaSeguimiento.trim()"
            @click="abrirBorradorSeguimiento"
          >
            Save follow-up
          </Boton>
        </div>
      </section>
      <section
        v-if="borradorSeguimiento"
        class="space-y-3 border border-borde bg-superficie p-4"
        aria-labelledby="follow-up-draft-title"
      >
        <h3
          id="follow-up-draft-title"
          class="font-semibold text-texto"
        >
          Review and edit the follow-up
        </h3>
        <p class="text-sm text-texto-3">
          This exact message will be saved. Choose whether to send it by email.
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
        <div class="flex flex-wrap justify-end gap-2">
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
      <PortafolioListaRiesgos modo="todos" />
    </template>
    <div
      v-else
      class="space-y-4"
    >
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
        <h2 class="text-lg font-semibold text-texto">
          {{ servicio.servicio }}
        </h2>
        <section
          v-for="version in servicio.versiones"
          :key="version.version"
          class="space-y-2 border-l-2 border-borde pl-4"
        >
          <h3 class="text-sm font-medium text-texto-2">
            Version {{ version.version }}
          </h3>
          <article
            v-for="pentest in version.reportes"
            :key="pentest.documento_id"
            class="border border-borde bg-superficie p-4"
          >
            <div class="flex flex-wrap items-start justify-between gap-3">
              <details
                class="min-w-0 flex-1"
                @toggle="alExpandirPentest($event, pentest.documento_id)"
              >
                <summary class="cursor-pointer">
                  <span class="font-semibold text-texto">
                    {{ pentest.nombre_evaluacion || pentest.nombre_archivo }}
                  </span>
                  <span class="mt-1 block text-xs text-texto-3">
                    {{ pentest.fecha_reporte || 'Report date not set' }} · Owner: {{ pentest.owner_defecto_nombre || 'Unassigned' }}
                  </span>
                </summary>
                <div class="mt-3 border-t border-borde pt-3">
                  <Cargando v-if="cargandoRiesgosInline[pentest.documento_id]" />
                  <p
                    v-else-if="erroresRiesgosInline[pentest.documento_id]"
                    class="text-sm text-error-texto"
                    role="alert"
                  >
                    {{ erroresRiesgosInline[pentest.documento_id] }}
                  </p>
                  <p
                    v-else-if="riesgosPentestInline[pentest.documento_id]?.length === 0"
                    class="text-sm text-texto-3"
                  >
                    No vulnerabilities are available for this pentest.
                  </p>
                  <ul
                    v-else-if="riesgosPentestInline[pentest.documento_id]"
                    class="divide-y divide-borde"
                    aria-label="Vulnerabilities ordered by target date"
                  >
                    <li
                      v-for="riesgo in riesgosPentestInline[pentest.documento_id]"
                      :key="riesgo.id"
                      class="border-l-2 py-2 pl-3"
                      :class="riesgo.vencido ? 'border-error' : 'border-borde'"
                    >
                      <RouterLink
                        :to="{ path: '/riesgos', query: { documento_id: pentest.documento_id, riesgo_id: riesgo.id } }"
                        class="text-sm font-medium text-enlace hover:underline"
                      >
                        {{ codigoVisible(riesgo) }} · {{ riesgo.titulo }}
                      </RouterLink>
                      <p class="mt-1 text-xs text-texto-3">
                        {{ estadoVisible(riesgo.estado) }} · {{ riesgo.responsable || 'Unassigned' }}
                        <span aria-hidden="true"> · </span>
                        <span :class="riesgo.vencido ? 'font-semibold text-error-texto' : ''">
                          {{ fechaObjetivoVisible(riesgo) }}
                        </span>
                      </p>
                    </li>
                  </ul>
                </div>
              </details>
              <Boton
                variante="secundario"
                @click="abrirPentest(pentest.documento_id)"
              >
                View findings / follow up
              </Boton>
            </div>
          </article>
        </section>
      </section>
    </div>
  </div>
</template>
