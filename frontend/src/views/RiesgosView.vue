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
import { listarRiesgos, registrarSeguimientoPentest } from '@/services/riesgos'
import type { Riesgo } from '@/services/riesgos'
import {
  abrirRespuestaRiesgo,
  listarRespuestasRiesgo,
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
const riesgosPentest = ref<Riesgo[]>([])
const respuestas = ref<Record<string, RespuestaRiesgo[]>>({})
const riesgosSeleccionados = ref<string[]>([])
const notaSeguimiento = ref('')
const guardandoSeguimiento = ref(false)
const mensaje = ref('')
const tonoMensaje = ref<'error' | 'exito'>('exito')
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

async function cargarRiesgosPentest(documentoId: string): Promise<void> {
  try {
    const resultado = await listarRiesgos({ documento_id: documentoId, size: 100 })
    riesgosPentest.value = resultado.datos
    respuestas.value = Object.fromEntries(await Promise.all(
      resultado.datos.map(async (riesgo) => [riesgo.id, await listarRespuestasRiesgo(riesgo.id)] as const),
    ))
    riesgosSeleccionados.value = []
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load pentest findings.'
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
        <Boton
          variante="secundario"
          @click="router.replace({ query: {} })"
        >
          All pentests
        </Boton>
      </div>
      <AvisoEnLinea
        v-if="mensaje"
        :mensaje="mensaje"
        :tono="tonoMensaje"
      />
      <section class="space-y-3 border border-borde bg-superficie p-4">
        <h3 class="font-semibold text-texto">
          Record a pentest follow-up
        </h3>
        <p class="text-sm text-texto-3">
          Select one or more vulnerabilities. Follow-ups are dated history and can be repeated without a schedule.
        </p>
        <div class="max-h-56 space-y-2 overflow-auto border border-borde p-3">
          <article
            v-for="riesgo in riesgosPentest"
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
            <label class="ml-6 block text-xs text-enlace">
              Upload response PDF
              <input
                class="mt-1 block"
                type="file"
                accept="application/pdf,.pdf"
                @change="cargarPdfRespuesta(riesgo.id, $event)"
              >
            </label>
          </article>
          <p
            v-if="riesgosPentest.length === 0"
            class="text-sm text-texto-3"
          >
            No findings available for this report.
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
        <Boton
          :deshabilitado="guardandoSeguimiento || riesgosSeleccionados.length === 0 || !notaSeguimiento.trim()"
          @click="abrirBorradorSeguimiento"
        >
          Save follow-up
        </Boton>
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
            class="flex flex-wrap items-center justify-between gap-3 border border-borde bg-superficie p-4"
          >
            <div>
              <p class="font-semibold text-texto">
                {{ pentest.nombre_evaluacion || pentest.nombre_archivo }}
              </p>
              <p class="text-xs text-texto-3">
                {{ pentest.fecha_reporte || 'Report date not set' }} · Owner: {{ pentest.owner_defecto_nombre || 'Unassigned' }}
              </p>
            </div>
            <Boton
              variante="secundario"
              @click="abrirPentest(pentest.documento_id)"
            >
              View findings / follow up
            </Boton>
          </article>
        </section>
      </section>
    </div>
  </div>
</template>
