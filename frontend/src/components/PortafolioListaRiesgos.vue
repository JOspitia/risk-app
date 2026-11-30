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
import { usePermisosStore } from '@/stores/permisos'
import {
  actualizarRiesgo,
  listarAceptaciones,
  listarRiesgos,
  listarSeguimientos,
  obtenerRiesgo,
  registrarSeguimiento,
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
const busqueda = ref(typeof route.query.busqueda === 'string' ? route.query.busqueda : '')
const estado = ref(typeof route.query.estado === 'string' ? route.query.estado : '')
const servicio = ref(typeof route.query.servicio === 'string' ? route.query.servicio : '')
const version = ref(typeof route.query.version === 'string' ? route.query.version : '')
const muestraPuntaje = computed(() =>
  riesgos.value.some((riesgo) => {
    const puntaje = riesgo.datos['puntaje'] ?? riesgo.datos['score']
    const severidad = riesgo.datos['severidad'] ?? riesgo.datos['severity']
    return puntaje !== undefined || severidad !== undefined
  }),
)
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
  error.value = ''
  confirmacionDialogo.value = ''
  detalleAbierto.value = true
  try {
    seleccionado.value = await obtenerRiesgo(riesgo.id)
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

async function agregarSeguimiento(nota: string): Promise<void> {
  if (!seleccionado.value) return
  guardando.value = true
  error.value = ''
  try {
    await registrarSeguimiento(seleccionado.value.riesgo.id, nota)
    seleccionado.value = await obtenerRiesgo(seleccionado.value.riesgo.id)
    confirmacionDialogo.value = (
      'Follow-up saved. This vulnerability leaves the pending list until next month, '
      + 'but remains in All vulnerabilities and in this history.'
    )
    mensaje.value = 'Follow-up recorded.'
    await cargar()
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not record the follow-up.'
  } finally {
    guardando.value = false
  }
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

function puntajeVisible(riesgo: Riesgo): string {
  const puntaje = riesgo.datos['puntaje'] ?? riesgo.datos['score']
  const severidad = riesgo.datos['severidad'] ?? riesgo.datos['severity']
  const partes: string[] = []
  if (typeof puntaje === 'number' || typeof puntaje === 'string') partes.push(String(puntaje))
  if (typeof severidad === 'string') partes.push(severidad)
  return partes.join(' · ') || '—'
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
          <TablaColumna
            v-if="muestraPuntaje"
            encabezado
          >
            Score · severity
          </TablaColumna>
          <TablaColumna encabezado>
            Service · version
          </TablaColumna>
          <TablaColumna encabezado>
            Document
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
              :colspan="muestraPuntaje ? 7 : 6"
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
              <button
                type="button"
                class="text-left text-enlace underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-primario"
                @click="abrir(riesgo)"
              >
                <span class="font-mono text-xs">{{ codigoVisible(riesgo) }}</span>
                <span class="block text-sm text-texto">{{ riesgo.titulo }}</span>
                <span
                  v-if="!riesgo.detectado_en_analisis"
                  class="text-xs text-alerta-texto"
                >Not found in the latest analysis</span>
              </button>
            </TablaColumna>
            <TablaColumna v-if="muestraPuntaje">
              {{ puntajeVisible(riesgo) }}
            </TablaColumna>
            <TablaColumna>{{ servicioVisible(riesgo) }}</TablaColumna>
            <TablaColumna>{{ riesgo.documento_nombre }}</TablaColumna>
            <TablaColumna>
              <InsigniaEstado
                :texto="estadoVisible(riesgo.estado)"
                :tono="tonoEstado(riesgo.estado)"
              />
            </TablaColumna>
            <TablaColumna>{{ riesgo.responsable ?? 'Unassigned' }}</TablaColumna>
            <TablaColumna>
              <span :class="riesgo.vencido ? 'font-semibold text-error-texto' : ''">
                {{ modo === 'aceptaciones' ? riesgo.decision_fecha ?? '—' : riesgo.fecha_objetivo ?? '—' }}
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
      @seguimiento="agregarSeguimiento"
    />
  </section>
</template>
