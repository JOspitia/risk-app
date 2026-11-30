<script setup lang="ts">
/**
 * Editor de plantilla de extracción (HU-11).
 *
 * La pantalla es `/plantillas/:id` y la protege `plantillas.editar`: lo tiene
 * solo el administrador. El permiso se comprueba en el caso de uso del
 * backend (regla 2.2 de `AGENTS.md`).
 *
 * La misma pantalla crea y edita. La ruta de creación es
 * `/plantillas/nueva`:
 *
 * - **Creando**: el nombre se escribe. Es el nombre lo que identifica la
 *   plantilla dentro de la organización (S2).
 * - **Editando**: el nombre se muestra como texto y no se puede cambiar.
 *   Guardar crea una **versión nueva**; la anterior queda intacta (CA-01).
 *
 * El esquema es JSON a mano (fuera de alcance 1 de la HU: no hay editor
 * visual). **Los errores van en el campo que los produjo**: un esquema que no
 * es JSON no se manda, y el 422 del backend que nombra una construcción no
 * soportada aparece en el campo del esquema (sección 12 de
 * `docs/ARQUITECTURA-FRONTEND.md`).
 *
 * El historial de versiones permite activar una versión anterior (7.4) y
 * desactivar la activa. Desactivar pide confirmación: la plantilla se queda
 * sin versión activa y los análisis nuevos fallan con 422 hasta que se active
 * una (SP-12).
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ErrorApi } from '@/api/cliente'
import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import CampoAreaTexto from '@/components/CampoAreaTexto.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import Cargando from '@/components/Cargando.vue'
import Dialogo from '@/components/Dialogo.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import Panel from '@/components/Panel.vue'
import {
  activarVersion,
  crearPlantilla,
  desactivarVersion,
  editarPlantilla,
  ID_PLANTILLA_NUEVA,
  obtenerPlantilla,
  type PlantillaDetalle,
} from '@/services/plantillas'

/**
 * Las construcciones de JSON Schema que el motor no admite.
 *
 * El backend las rechaza al guardar (SP-03) y el error **nombra** la que no
 * sirve. Esta lista es la que la pantalla mira para saber si el error que
 * llega es del esquema.
 */
const CONSTRUCCIONES_NO_SOPORTADAS = [
  'oneOf',
  'anyOf',
  'allOf',
  'not',
  'patternProperties',
  'dependentSchemas',
  'if/then/else',
]

const route = useRoute()
const router = useRouter()

/** El identificador de la plantilla de la ruta. */
const idPlantilla = computed(() => {
  const valor = route.params['id']
  if (typeof valor === 'string') return valor
  if (Array.isArray(valor) && typeof valor[0] === 'string') return valor[0]
  return ''
})

/** La plantilla todavía no existe: esta es la ruta de creación. */
const esNueva = computed(() => idPlantilla.value === ID_PLANTILLA_NUEVA)

/** El detalle de la plantilla que se está editando. */
const plantilla = ref<PlantillaDetalle | null>(null)

/** Los valores del formulario. */
const nombre = ref('')
const instruccion = ref('')
/** El esquema como texto: lo que la persona escribe. */
const esquemaTexto = ref('')

/** Los errores, cada uno en su campo. */
const errorNombre = ref<string | null>(null)
const errorInstruccion = ref<string | null>(null)
const errorEsquema = ref<string | null>(null)

/** El mensaje de la API, si la operación falló. Vive en la pantalla. */
const error = ref<string | null>(null)
/** El aviso de éxito de la última operación. */
const exito = ref<string | null>(null)

/** La pantalla está cargando el detalle. */
const cargando = ref(false)
/** El guardado está en marcha. */
const guardando = ref(false)

/** El diálogo de desactivación está abierto. */
const confirmandoDesactivar = ref(false)
/** La versión que se va a desactivar. */
const versionADesactivar = ref<number | null>(null)

onMounted(() => {
  if (!esNueva.value) {
    void cargarPlantilla()
  }
})

/** El texto de la versión activa. */
const textoDeLaVersion = computed(() => {
  const version = plantilla.value?.version_activa ?? null
  return version === null ? 'Sin versión activa' : `Versión ${version}`
})

/**
 * El error es del esquema.
 *
 * El backend rechaza un esquema que usa una construcción que el motor no
 * admite, y el mensaje la nombra (SP-03). Cualquier otro error no es del
 * esquema y va al aviso de la pantalla.
 */
function esErrorDeEsquema(fallo: ErrorApi): boolean {
  const texto = `${fallo.codigo} ${fallo.detalle}`.toLowerCase()
  if (texto.includes('esquema')) {
    return true
  }
  return CONSTRUCCIONES_NO_SOPORTADAS.some((construccion) =>
    texto.includes(construccion.toLowerCase()),
  )
}

/**
 * Lee el esquema que la persona escribió.
 *
 * El esquema viaja al backend como **objeto JSON**: si el texto no es un
 * JSON válido, o no es un objeto, la pantalla lo dice en el campo y **no
 * llama a la API** (SP-02).
 */
function leerEsquema(texto: string): Record<string, unknown> | null {
  let valor: unknown
  try {
    valor = JSON.parse(texto)
  } catch {
    return null
  }
  if (typeof valor !== 'object' || valor === null || Array.isArray(valor)) {
    return null
  }
  return valor as Record<string, unknown>
}

/** Carga el detalle de la plantilla y llena el formulario. */
async function cargarPlantilla(): Promise<void> {
  cargando.value = true
  error.value = null
  try {
    const detalle = await obtenerPlantilla(idPlantilla.value)
    if (detalle === null) {
      error.value =
        'La API respondió con una plantilla que no se puede mostrar. Revise la conexión e inténtelo de nuevo.'
      return
    }
    plantilla.value = detalle
    instruccion.value = detalle.instruccion
    esquemaTexto.value = JSON.stringify(detalle.esquema, null, 2)
  } catch (fallo) {
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'No se pudo consultar la plantilla. Revise la conexión e inténtelo de nuevo.'
  } finally {
    cargando.value = false
  }
}

/**
 * Guarda la plantilla.
 *
 * Creando, la manda con su nombre. Editando, **no manda el nombre**: crea
 * una versión nueva y la anterior queda intacta (CA-01).
 */
async function guardar(): Promise<void> {
  error.value = null
  exito.value = null
  errorNombre.value = null
  errorInstruccion.value = null
  errorEsquema.value = null

  if (esNueva.value && nombre.value.trim() === '') {
    errorNombre.value = 'La plantilla necesita un nombre.'
    return
  }
  if (instruccion.value.trim() === '') {
    errorInstruccion.value = 'La plantilla necesita una instrucción.'
    return
  }
  const esquema = leerEsquema(esquemaTexto.value)
  if (esquema === null) {
    errorEsquema.value =
      'El esquema no es un JSON válido. Corrija el texto y guarde de nuevo.'
    return
  }

  guardando.value = true
  try {
    if (esNueva.value) {
      const creada = await crearPlantilla({
        nombre: nombre.value.trim(),
        instruccion: instruccion.value,
        esquema: esquema,
      })
      if (creada === null) {
        error.value =
          'La API respondió con una plantilla que no se puede mostrar. Intente de nuevo.'
        return
      }
      // La plantilla ya existe: el listado la muestra.
      await router.push({ name: 'plantillas' })
      return
    }

    const editada = await editarPlantilla(idPlantilla.value, {
      instruccion: instruccion.value,
      esquema: esquema,
    })
    if (editada === null) {
      error.value =
        'La API respondió con una plantilla que no se puede mostrar. Intente de nuevo.'
      return
    }
    exito.value = `Versión ${editada.version} guardada. La versión anterior queda intacta.`
    await cargarPlantilla()
  } catch (fallo) {
    if (fallo instanceof ErrorApi && esErrorDeEsquema(fallo)) {
      // El error es del esquema: va en su campo (sección 12).
      errorEsquema.value = fallo.detalle
      return
    }
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'No se pudo guardar la plantilla. Revise la conexión e inténtelo de nuevo.'
  } finally {
    guardando.value = false
  }
}

/** Activa una versión anterior (7.4). */
async function activar(version: number): Promise<void> {
  guardando.value = true
  error.value = null
  exito.value = null
  try {
    const activada = await activarVersion(idPlantilla.value, version)
    if (activada === null) {
      error.value =
        'La API respondió con una plantilla que no se puede mostrar. Intente de nuevo.'
      return
    }
    exito.value = `Versión ${version} activada.`
    await cargarPlantilla()
  } catch (fallo) {
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'No se pudo activar la versión. Revise la conexión e inténtelo de nuevo.'
  } finally {
    guardando.value = false
  }
}

/** Pide la confirmación antes de desactivar una versión. */
function pedirDesactivacion(version: number): void {
  versionADesactivar.value = version
  confirmandoDesactivar.value = true
}

/**
 * Desactiva la versión.
 *
 * La plantilla se queda sin versión activa: los análisis nuevos fallan con
 * 422 hasta que se active una versión (SP-12). Los análisis que ya usaron la
 * plantilla siguen consultables (CA-07).
 */
async function confirmarDesactivacion(): Promise<void> {
  const version = versionADesactivar.value
  if (version === null) {
    return
  }
  guardando.value = true
  error.value = null
  exito.value = null
  try {
    const desactivada = await desactivarVersion(idPlantilla.value, version)
    confirmandoDesactivar.value = false
    versionADesactivar.value = null
    if (desactivada === null) {
      error.value =
        'La API respondió con una plantilla que no se puede mostrar. Intente de nuevo.'
      return
    }
    exito.value = `Versión ${version} desactivada. La plantilla no tiene versión activa hasta que se active una.`
    await cargarPlantilla()
  } catch (fallo) {
    confirmandoDesactivar.value = false
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'No se pudo desactivar la versión. Revise la conexión e inténtelo de nuevo.'
  } finally {
    guardando.value = false
  }
}
</script>

<template>
  <div>
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          {{ esNueva ? 'Nueva plantilla' : 'Editar plantilla' }}
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          <template v-if="esNueva">
            Los campos que se le piden al modelo y la instrucción de extracción.
          </template>
          <template v-else-if="plantilla !== null">
            {{ plantilla.nombre }} · {{ textoDeLaVersion }}
          </template>
        </p>
      </div>

      <!-- La única acción primaria de la pantalla. -->
      <Boton
        id="guardar-plantilla"
        variante="primario"
        :deshabilitado="guardando || cargando || (!esNueva && plantilla === null)"
        @click="guardar"
      >
        Guardar
      </Boton>
    </header>

    <AvisoEnLinea
      v-if="error !== null"
      class="mt-6"
      :mensaje="error"
    />

    <AvisoEnLinea
      v-if="exito !== null"
      class="mt-6"
      :mensaje="exito"
      tono="exito"
    />

    <Cargando
      v-if="cargando"
      class="mt-6"
    />

    <template v-else-if="esNueva || plantilla !== null">
      <Panel
        class="mt-6"
        titulo="Definición de la plantilla"
      >
        <!--
          El nombre solo se escribe al crear. Editando, el nombre identifica
          la plantilla y no se puede cambiar (S2).
        -->
        <CampoTexto
          v-if="esNueva"
          id="nombre"
          v-model="nombre"
          etiqueta="Nombre"
          :error="errorNombre"
          :deshabilitado="guardando"
          ayuda="Identifica la plantilla dentro de la organización."
        />

        <div
          v-else-if="plantilla !== null"
          class="flex flex-col gap-1"
        >
          <span class="text-sm font-semibold text-texto-2">
            Nombre
          </span>
          <p class="text-base text-texto">
            {{ plantilla.nombre }}
          </p>
          <p class="text-xs text-texto-3">
            El nombre identifica la plantilla y no se puede cambiar.
          </p>
        </div>

        <CampoTexto
          id="instruccion"
          v-model="instruccion"
          class="mt-4"
          etiqueta="Instrucción"
          :error="errorInstruccion"
          :deshabilitado="guardando"
          ayuda="Se envía tal cual en el prompt. No se concatena con el documento."
        />

        <CampoAreaTexto
          id="esquema"
          v-model="esquemaTexto"
          class="mt-4"
          etiqueta="Esquema (JSON)"
          :error="errorEsquema"
          :deshabilitado="guardando"
          ayuda="JSON Schema con el subconjunto que admite el motor: type, properties, required, items, enum y additionalProperties."
          placeholder="Escriba el esquema en JSON"
        />
      </Panel>

      <Panel
        v-if="!esNueva && plantilla !== null"
        class="mt-4"
        titulo="Historial de versiones"
      >
        <table class="w-full border-collapse text-sm">
          <caption class="sr-only">
            Versiones de la plantilla, con su estado y cuántos análisis usaron cada una
          </caption>
          <thead>
            <tr>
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
                  Análisis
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
              v-for="version in plantilla.versiones"
              :key="version.version"
              class="border-b border-borde"
            >
              <th
                scope="row"
                class="px-2 py-1.5 text-left font-mono font-normal text-texto"
              >
                Versión {{ version.version }}
              </th>

              <td class="px-2 py-1.5">
                <InsigniaEstado
                  :texto="version.activa ? 'Activa' : 'Inactiva'"
                  :tono="version.activa ? 'exito' : 'neutro'"
                />
              </td>

              <td class="px-2 py-1.5 text-right tabular-nums text-texto-2">
                {{ version.analisis }} análisis
              </td>

              <td class="px-2 py-1.5 text-right">
                <Boton
                  v-if="!version.activa"
                  :id="`activar-version-${version.version}`"
                  variante="fantasma"
                  :deshabilitado="guardando"
                  @click="activar(version.version)"
                >
                  Activar
                </Boton>
                <Boton
                  v-else
                  :id="`desactivar-version-${version.version}`"
                  variante="fantasma"
                  :deshabilitado="guardando"
                  @click="pedirDesactivacion(version.version)"
                >
                  Desactivar
                </Boton>
              </td>
            </tr>
          </tbody>
        </table>
      </Panel>
    </template>

    <Dialogo
      :abierto="confirmandoDesactivar"
      titulo="Desactivar la versión"
      @cerrar="confirmandoDesactivar = false"
    >
      <p class="text-sm text-texto-2">
        La plantilla se queda sin versión activa. Los análisis nuevos fallan
        con 422 hasta que se active una versión. Los análisis que ya usaron la
        plantilla siguen consultables.
      </p>

      <template #acciones>
        <Boton
          variante="secundario"
          @click="confirmandoDesactivar = false"
        >
          Cancelar
        </Boton>
        <Boton
          id="confirmar-desactivar"
          variante="peligro"
          :deshabilitado="guardando"
          @click="confirmarDesactivacion"
        >
          Desactivar
        </Boton>
      </template>
    </Dialogo>
  </div>
</template>
