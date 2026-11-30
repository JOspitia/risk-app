<script setup lang="ts">
/**
 * Listado de plantillas de extracción (HU-11).
 *
 * La pantalla es `/plantillas` y la protege `plantillas.ver`: lo tienen los
 * tres roles. El permiso se comprueba en el caso de uso del backend; aquí
 * decide qué botones se ven (regla 2.2 de `AGENTS.md`).
 *
 * Lo que muestra:
 *
 * 1. **Las plantillas visibles**: las de la organización y las del sistema,
 *    cada una con su versión y si está activa (7.1).
 * 2. **De qué organización es cada una** (EC-02): la del sistema lleva una
 *    etiqueta clara y la de la organización no la lleva, porque es la de
 *    quien está mirando.
 * 3. **Qué se puede editar**: las plantillas del sistema no se editan desde
 *    la interfaz (SP-07), y la acción de editar necesita `plantillas.editar`.
 *
 * La pantalla tiene los tres estados obligatorios: cargando, vacía y con
 * error (sección 12 de `docs/ARQUITECTURA-FRONTEND.md`).
 */
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import Panel from '@/components/Panel.vue'
import {
  ID_PLANTILLA_NUEVA,
  listarPlantillas,
  type Plantilla,
} from '@/services/plantillas'
import { usePermisosStore } from '@/stores/permisos'

const permisos = usePermisosStore()

/** Las plantillas visibles. */
const plantillas = ref<Plantilla[]>([])
/** La pantalla está pidiendo el listado. */
const cargando = ref(true)
/** El mensaje de la API, si la consulta falló. Vive en la pantalla. */
const error = ref<string | null>(null)

onMounted(() => {
  // Los permisos son de la sesión: se consultan una vez, al entrar.
  void permisos.cargar()
  void cargarPlantillas()
})

/** Pide el listado de plantillas. */
async function cargarPlantillas(): Promise<void> {
  cargando.value = true
  error.value = null
  try {
    plantillas.value = await listarPlantillas()
  } catch (fallo) {
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'No se pudo consultar el listado de plantillas. Revise la conexión e inténtelo de nuevo.'
  } finally {
    cargando.value = false
  }
}

/** Crear y editar una plantilla necesita `plantillas.editar`. */
const puedeEditar = computed(() => permisos.tiene('plantillas.editar'))

/**
 * Una plantilla se puede editar cuando es de la organización.
 *
 * Las del sistema no se editan desde la interfaz (SP-07): las ve todo el
 * mundo, pero cambiarlas es cosa del administrador del sistema.
 */
function sePuedeEditar(plantilla: Plantilla): boolean {
  return puedeEditar.value && !plantilla.es_del_sistema
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          Plantillas
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          Los campos que se le piden al modelo y la instrucción de extracción.
        </p>
      </div>

      <!--
        La acción primaria de la pantalla: una sola. Sin el permiso de
        editar no se ofrece: el texto no promete lo que la persona no puede
        hacer.
      -->
      <RouterLink
        v-if="puedeEditar"
        :to="`/plantillas/${ID_PLANTILLA_NUEVA}`"
        class="inline-flex h-8 items-center border border-transparent bg-primario px-3 text-sm font-medium text-white hover:bg-primario-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primario"
      >
        Crear plantilla
      </RouterLink>
    </header>

    <AvisoEnLinea
      v-if="error !== null"
      class="mt-6"
      :mensaje="error"
    />

    <Boton
      v-if="error !== null"
      id="reintentar-listado"
      class="mt-3"
      variante="secundario"
      @click="cargarPlantillas"
    >
      Reintentar
    </Boton>

    <Cargando
      v-if="cargando"
      class="mt-6"
    />

    <Panel
      v-else-if="error === null"
      class="mt-6"
      titulo="Plantillas visibles"
    >
      <EstadoVacio
        v-if="plantillas.length === 0"
        titulo="Todavía no hay plantillas"
        texto="No hay ninguna plantilla de extracción en esta organización. Con el permiso de editar puede crear la primera."
      />

      <table
        v-else
        class="w-full border-collapse text-sm"
      >
        <caption class="sr-only">
          Plantillas visibles, con su origen, su versión y su estado
        </caption>
        <thead>
          <tr>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Plantilla
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Versión
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Estado
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-right"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Acciones
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="plantilla in plantillas"
            :key="plantilla.plantilla_id"
            class="border-b border-borde"
          >
            <th
              scope="row"
              class="px-2 py-1.5 text-left font-normal"
            >
              <span class="font-semibold text-texto-2">
                {{ plantilla.nombre }}
              </span>
              <!--
                La del sistema lleva su etiqueta (EC-02): la de la
                organización no la lleva, porque es la de quien mira.
              -->
              <InsigniaEstado
                v-if="plantilla.es_del_sistema"
                class="ml-2"
                texto="Del sistema"
                tono="neutro"
              />
            </th>

            <td class="px-2 py-1.5 font-mono text-texto-2">
              {{ plantilla.version }}
            </td>

            <td class="px-2 py-1.5">
              <InsigniaEstado
                :texto="plantilla.activa ? 'Activa' : 'Inactiva'"
                :tono="plantilla.activa ? 'exito' : 'neutro'"
              />
            </td>

            <td class="px-2 py-1.5 text-right">
              <RouterLink
                v-if="sePuedeEditar(plantilla)"
                :to="`/plantillas/${plantilla.plantilla_id}`"
                class="text-sm text-enlace hover:text-texto focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primario"
              >
                Editar
              </RouterLink>
            </td>
          </tr>
        </tbody>
      </table>
    </Panel>
  </div>
</template>
