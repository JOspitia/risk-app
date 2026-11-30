<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BarraHerramientas from '@/components/BarraHerramientas.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import Paginacion from '@/components/Paginacion.vue'
import RiesgoDetalleDialogo from '@/components/RiesgoDetalleDialogo.vue'
import TablaColumna from '@/components/TablaColumna.vue'
import TablaDatos from '@/components/TablaDatos.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import { abrirRespuestaRiesgo, listarRespuestasRiesgo, subirRespuestaRiesgo } from '@/services/respuestasRiesgo'
import type { RespuestaRiesgo } from '@/services/respuestasRiesgo'
import { usePermisosStore } from '@/stores/permisos'
import {
  actualizarRiesgo,
  listarAceptaciones,
  listarRiesgos,
  listarSeguimientos,
  obtenerRiesgo,
} from '@/services/riesgos'
import type { GestionRiesgo, Riesgo, RiesgoDetalle } from '@/services/riesgos'

const props = defineProps<{ modo: 'todos' | 'seguimientos' | 'aceptaciones' }>()
const route = useRoute()
const router = useRouter()
const permisos = usePermisosStore()
const riesgos = ref<Riesgo[]>([])
const total = ref(0)
const pagina = ref(1)
const tamano = 20
const cargando = ref(true)
const guardando = ref(false)
const error = ref('')
const mensaje = ref('')
const confirmacionDialogo = ref('')
const seleccionado = ref<RiesgoDetalle | null>(null)
const detalleAbierto = ref(false)
const respuestasAceptacion = ref<Record<string, RespuestaRiesgo[]>>({})
const subiendoRespuesta = ref<string | null>(null)
const busqueda = ref(typeof route.query.busqueda === 'string' ? route.query.busqueda : '')
const estado = ref(typeof route.query.estado === 'string' ? route.query.estado : '')
const servicio = ref(typeof route.query.servicio === 'string' ? route.query.servicio : '')
const version = ref(typeof route.query.version === 'string' ? route.query.version : '')
const riesgosPorPentest = computed(() => {
  const grupos = new Map<string, { servicio: string; version: string; reporte: string; riesgos: Riesgo[] }>()
  for (const riesgo of riesgos.value) {
    const grupo = grupos.get(riesgo.documento_id) ?? {
      servicio: riesgo.servicio || 'Service not specified',
      version: riesgo.version_servicio || 'Version not specified',
      reporte: riesgo.nombre_evaluacion || riesgo.documento_nombre,
      riesgos: [],
    }
    grupo.riesgos.push(riesgo)
    grupos.set(riesgo.documento_id, grupo)
  }
  return [...grupos.entries()].map(([documentoId, grupo]) => ({ documentoId, ...grupo }))
})
let temporizadorBusqueda: ReturnType<typeof setTimeout> | undefined

const opcionesEstado = [
  { valor: 'abierta', texto: 'Open' },
  { valor: 'en_remediacion', texto: 'In remediation' },
  { valor: 'pendiente_retest', texto: 'Pending retest' },
  { valor: 'pendiente_validacion', texto: 'Pending validation' },
  { valor: 'aceptada', texto: 'Accepted' },
  { valor: 'cerrada', texto: 'Closed' },
]

async function cargar(): Promise<void> {
  cargando.value = true
  error.value = ''
  try {
    if (props.modo === 'seguimientos') {
      riesgos.value = await listarSeguimientos()
      total.value = riesgos.value.length
    } else if (props.modo === 'aceptaciones') {
      riesgos.value = await listarAceptaciones()
      total.value = riesgos.value.length
      respuestasAceptacion.value = Object.fromEntries(
        await Promise.all(riesgos.value.map(async (riesgo) => [
          riesgo.id,
          await listarRespuestasRiesgo(riesgo.id),
        ] as const)),
      )
    } else {
      const resultado = await listarRiesgos({
        page: pagina.value,
        size: tamano,
        ...(busqueda.value ? { busqueda: busqueda.value } : {}),
        ...(estado.value ? { estado: estado.value } : {}),
        ...(servicio.value ? { servicio: servicio.value } : {}),
        ...(version.value ? { version_servicio: version.value } : {}),
        ...(typeof route.query.documento_id === 'string'
          ? { documento_id: route.query.documento_id }
          : {}),
      })
      riesgos.value = resultado.datos
      total.value = resultado.total
      const riesgoId = route.query.riesgo_id
      if (typeof riesgoId === 'string' && seleccionado.value?.riesgo.id !== riesgoId) {
        await abrirPorId(riesgoId)
      }
    }
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not load vulnerabilities.'
  } finally {
    cargando.value = false
  }
}

watch(
  () => [
    route.query.busqueda,
    route.query.estado,
    route.query.servicio,
    route.query.version,
    route.query.documento_id,
    route.query.page,
  ],
  () => {
    busqueda.value = typeof route.query.busqueda === 'string' ? route.query.busqueda : ''
    estado.value = typeof route.query.estado === 'string' ? route.query.estado : ''
    servicio.value = typeof route.query.servicio === 'string' ? route.query.servicio : ''
    version.value = typeof route.query.version === 'string' ? route.query.version : ''
    pagina.value = Number(route.query.page) || 1
    void cargar()
  },
)

onMounted(() => void cargar())
onUnmounted(() => {
  if (temporizadorBusqueda !== undefined) clearTimeout(temporizadorBusqueda)
})

async function aplicarFiltros(): Promise<void> {
  pagina.value = 1
  const query = {
    ...route.query,
    busqueda: busqueda.value || undefined,
    estado: estado.value || undefined,
    servicio: servicio.value || undefined,
    version: version.value || undefined,
    page: undefined,
  }
  await router.replace({ query })
  await cargar()
}

function buscarAlEscribir(): void {
  if (temporizadorBusqueda !== undefined) clearTimeout(temporizadorBusqueda)
  temporizadorBusqueda = setTimeout(() => void aplicarFiltros(), 250)
}

async function cambiarPagina(nueva: number): Promise<void> {
  pagina.value = nueva
  await router.replace({ query: { ...route.query, page: String(nueva) } })
  await cargar()
}

async function abrir(riesgo: Riesgo): Promise<void> {
  await abrirPorId(riesgo.id)
}

async function abrirPorId(riesgoId: string): Promise<void> {
  error.value = ''
  confirmacionDialogo.value = ''
  detalleAbierto.value = true
  try {
    seleccionado.value = await obtenerRiesgo(riesgoId)
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not open the vulnerability.'
    detalleAbierto.value = false
  }
}

async function guardar(cambios: GestionRiesgo): Promise<void> {
  if (!seleccionado.value) return
  guardando.value = true
  error.value = ''
  try {
    await actualizarRiesgo(seleccionado.value.riesgo.id, cambios)
    seleccionado.value = await obtenerRiesgo(seleccionado.value.riesgo.id)
    confirmacionDialogo.value = 'Management changes saved.'
    mensaje.value = confirmacionDialogo.value
    await cargar()
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not update the vulnerability.'
  } finally {
    guardando.value = false
  }
}

async function cargarRespuestaAceptacion(riesgoId: string, evento: Event): Promise<void> {
  const entrada = evento.target
  if (!(entrada instanceof HTMLInputElement)) return
  const archivo = entrada.files?.[0]
  entrada.value = ''
  if (!archivo) return
  subiendoRespuesta.value = riesgoId
  error.value = ''
  try {
    await subirRespuestaRiesgo(riesgoId, archivo)
    respuestasAceptacion.value[riesgoId] = await listarRespuestasRiesgo(riesgoId)
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not upload the acceptance PDF.'
  } finally {
    subiendoRespuesta.value = null
  }
}

async function verRespuestaAceptacion(ruta: string): Promise<void> {
  try {
    const url = await abrirRespuestaRiesgo(ruta)
    window.open(url, '_blank', 'noopener,noreferrer')
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not open the acceptance PDF.'
  }
}

function elegirPdfAceptacion(riesgoId: string): void {
  document.getElementById(`aceptacion-pdf-${riesgoId}`)?.click()
}

function servicioVisible(riesgo: Riesgo): string {
  if (!riesgo.servicio) return 'Service not specified'
  return `${riesgo.servicio}${riesgo.version_servicio ? ` · v${riesgo.version_servicio}` : ''}`
}

function codigoVisible(riesgo: Riesgo): string {
  const codigo = riesgo.datos['codigo']
  if (typeof codigo === 'string' && codigo.trim()) return codigo
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(riesgo.clave) ? 'Finding' : riesgo.clave
}

function estadoVisible(valor: string): string {
  return opcionesEstado.find((opcion) => opcion.valor === valor)?.texto ?? valor
}

function tonoEstado(valor: string): 'exito' | 'alerta' | 'error' | 'info' | 'neutro' {
  if (valor === 'cerrada') return 'exito'
  if (valor === 'aceptada') return 'info'
  if (valor === 'abierta') return 'alerta'
  if (valor === 'en_remediacion') return 'info'
  return 'neutro'
}
</script>

<template>
  <section class="space-y-4">
    <BarraHerramientas v-if="modo === 'todos'">
      <CampoTexto
        v-model="busqueda"
        class="min-w-56 flex-1"
        etiqueta="Search"
        placeholder="Code, title, or owner"
        @update:model-value="buscarAlEscribir"
      />
      <details class="min-w-40">
        <summary class="cursor-pointer pb-1 text-sm font-medium text-enlace">
          More filters
        </summary>
        <div class="grid gap-3 border border-borde bg-superficie p-3 sm:grid-cols-3">
          <CampoSeleccion
            v-model="estado"
            etiqueta="Status"
            :opciones="opcionesEstado"
            placeholder="All statuses"
          />
          <CampoTexto
            v-model="servicio"
            etiqueta="Service"
            placeholder="All"
            @keyup.enter="aplicarFiltros"
          />
          <CampoTexto
            v-model="version"
            etiqueta="Version"
            placeholder="All"
            @keyup.enter="aplicarFiltros"
          />
          <Boton
            variante="secundario"
            @click="aplicarFiltros"
          >
            Apply filters
          </Boton>
        </div>
      </details>
    </BarraHerramientas>

    <p
      v-if="error"
      class="border border-error bg-error-tenue p-3 text-sm text-error-texto"
      role="alert"
    >
      {{ error }}
    </p>
    <p
      v-if="mensaje"
      class="border-l-[3px] border-exito bg-superficie-2 p-3 text-sm text-exito-texto"
      role="status"
    >
      {{ mensaje }}
    </p>

    <Cargando v-if="cargando" />
    <EstadoVacio
      v-else-if="riesgos.length === 0"
      titulo="No vulnerabilities to display"
      texto="Vulnerabilities will appear when an analyzed document produces findings that match these filters."
    />
    <TablaDatos
      v-else
      titulo-accesible="Portafolio de vulnerabilidades"
    >
      <thead>
        <tr class="border-b border-borde">
          <TablaColumna encabezado>
            Vulnerability
          </TablaColumna>
          <TablaColumna encabezado>
            Service · version
          </TablaColumna>
          <TablaColumna encabezado>
            Status
          </TablaColumna>
          <TablaColumna encabezado>
            Owner
          </TablaColumna>
          <TablaColumna encabezado>
            {{ modo === 'aceptaciones' ? 'Decision expiry' : 'Target date' }}
          </TablaColumna>
        </tr>
      </thead>
      <tbody>
        <template
          v-for="grupo in riesgosPorPentest"
          :key="grupo.documentoId"
        >
          <tr class="bg-superficie-2">
            <td
              :colspan="5"
              class="px-3 py-2 text-left text-xs font-semibold text-texto-2"
            >
              {{ grupo.servicio }} · {{ grupo.version }} — {{ grupo.reporte }}
            </td>
          </tr>
          <tr
            v-for="riesgo in grupo.riesgos"
            :key="riesgo.id"
            class="border-b border-borde hover:bg-superficie-2"
          >
            <TablaColumna>
              <div class="space-y-1">
                <button
                  type="button"
                  class="text-left text-enlace underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-primario"
                  @click="abrir(riesgo)"
                >
                  <span class="font-mono text-xs">{{ codigoVisible(riesgo) }}</span>
                  <span class="block text-sm text-texto">{{ riesgo.titulo }}</span>
                </button>
                <span
                  v-if="!riesgo.detectado_en_analisis"
                  class="block text-xs text-alerta-texto"
                >Not found in the latest analysis</span>
                <span
                  v-if="modo === 'aceptaciones'"
                  class="mt-1 block space-y-1"
                >
                  <span
                    v-for="archivo in respuestasAceptacion[riesgo.id] ?? []"
                    :key="archivo.id"
                    class="block"
                  >
                    <Boton
                      variante="fantasma"
                      @click.stop="verRespuestaAceptacion(archivo.ruta_archivo)"
                    >
                      {{ archivo.nombre_archivo }} · {{ new Date(archivo.creado_en).toLocaleDateString() }}
                    </Boton>
                  </span>
                  <Boton
                    v-if="permisos.tiene('riesgos.editar')"
                    variante="fantasma"
                    :deshabilitado="subiendoRespuesta === riesgo.id"
                    :aria-controls="`aceptacion-pdf-${riesgo.id}`"
                    @click="elegirPdfAceptacion(riesgo.id)"
                  >
                    {{ subiendoRespuesta === riesgo.id ? 'Uploading…' : 'Add acceptance PDF' }}
                  </Boton>
                  <input
                    v-if="permisos.tiene('riesgos.editar')"
                    :id="`aceptacion-pdf-${riesgo.id}`"
                    class="sr-only"
                    type="file"
                    accept="application/pdf,.pdf"
                    :disabled="subiendoRespuesta === riesgo.id"
                    @change="cargarRespuestaAceptacion(riesgo.id, $event)"
                  >
                </span>
              </div>
            </TablaColumna>
            <TablaColumna>{{ servicioVisible(riesgo) }}</TablaColumna>
            <TablaColumna>
              <InsigniaEstado
                :texto="estadoVisible(riesgo.estado)"
                :tono="tonoEstado(riesgo.estado)"
              />
            </TablaColumna>
            <TablaColumna>{{ riesgo.responsable ?? 'Unassigned' }}</TablaColumna>
            <TablaColumna>
              <span :class="riesgo.vencido ? 'font-semibold text-error-texto' : ''">
                <template v-if="modo === 'aceptaciones'">
                  {{ riesgo.decision === 'excepcion' ? 'Exception' : 'Acceptance' }} · {{ riesgo.decision_fecha ?? '—' }}
                </template>
                <template v-else>{{ riesgo.fecha_objetivo ?? '—' }}</template>
              </span>
            </TablaColumna>
          </tr>
        </template>
      </tbody>
    </TablaDatos>

    <Paginacion
      v-if="modo === 'todos' && !cargando && total > tamano"
      :pagina="pagina"
      :total="total"
      :tamano="tamano"
      @cambiar="cambiarPagina"
    />

    <RiesgoDetalleDialogo
      :abierto="detalleAbierto"
      :detalle="seleccionado"
      :editable="permisos.tiene('riesgos.editar')"
      :guardando="guardando"
      :confirmacion="confirmacionDialogo"
      @cerrar="detalleAbierto = false"
      @guardar="guardar"
    />
  </section>
</template>
