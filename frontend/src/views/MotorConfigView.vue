<script setup lang="ts">
/**
 * Configuracion del motor IA (HU-04).
 *
 * La pantalla es `/motor` y la protege `configuracion.ver`: el permiso se
 * comprueba en el caso de uso del backend, aqui solo decide que rutas se ven
 * (regla 2.2 de `AGENTS.md`).
 *
 * Lo que hace, y es todo lo que hace:
 *
 * 1. **Muestra la configuracion efectiva**: el modelo que esta en vigor, los
 *    parametros con los que se analiza y **de donde** sale cada valor
 *    (CA-01).
 * 2. **Deja cambiar el modelo** de una lista, y avisa cuando el modelo
 *    elegido no cabe en el equipo (CA-07, SP-03).
 * 3. **Muestra el tamano de bloque derivado** y el motivo por el que sale
 *    asi. El tamano **no se escribe**: se calcula (CA-02).
 * 4. **Ajusta la temperatura, la ventana de contexto y el solapamiento**
 *    (capacidad 6).
 * 5. **Detecta la capacidad del equipo y sugiere un modelo**, sin aplicarlo
 *    solo: la persona decide (CA-06, EC-04).
 * 6. **Guarda** en el ambito personal o en el de la organizacion. El ambito
 *    de la organizacion exige `configuracion.editar` (SP-01).
 *
 * El tamano de bloque que se ve aqui es una **vista previa**: el que
 * guarda el backend es el que el backend calcula, y coincide porque los dos
 * usan la misma formula (`SKILL.md` 10.2.3).
 */
import { computed, onMounted, ref } from 'vue'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import Deslizador from '@/components/Deslizador.vue'
import Dialogo from '@/components/Dialogo.vue'
import ModeloEnElEquipo from '@/components/ModeloEnElEquipo.vue'
import Panel from '@/components/Panel.vue'
import {
  advertenciaDeMemoria,
  sugerirModelo,
  TAMANO_MAXIMO_MODELO_MB,
} from '@/services/capacidad'
import { motivoDelTamano, paginasPorBloque } from '@/services/tamanoBloque'
import { useCapacidadStore } from '@/stores/capacidad'
import { useMotorStore, type Ambito, type ModeloMotor } from '@/stores/motor'
import { usePermisosStore } from '@/stores/permisos'

const motor = useMotorStore()
const permisos = usePermisosStore()
const capacidad = useCapacidadStore()

/** El ambito que se esta editando. */
const ambito = ref<Ambito>('usuario')

/** Los valores del formulario. El tamano de bloque **no** esta: se deriva. */
const modelo = ref('')
const ventana = ref(4096)
const solapamiento = ref(1)
const temperatura = ref(0.1)

/** Lo que el equipo reporta. La deteccion nunca lanza: si falla, se dice. */
const capacidadEquipo = computed(() => capacidad.capacidad)

/** El aviso de la ultima accion. Vive en la pantalla: un error no es un toast. */
const aviso = ref<{ texto: string; tono: 'error' | 'alerta' | 'exito' } | null>(null)

/** El guardado esta en marcha. */
const guardando = ref(false)

/** El dialogo de borrado esta abierto. */
const confirmandoBorrado = ref(false)

/** El dialogo de guardado en el ambito de la organizacion esta abierto. */
const confirmandoGuardado = ref(false)

onMounted(() => {
  void (async () => {
    await motor.cargar()
    aplicar(motor.configuracion)
    await capacidad.detectar()
  })()
})

/** Los ambitos que se pueden editar. */
const opcionesDeAmbito = computed(() => {
  const opciones = [{ valor: 'usuario', texto: 'Mi configuracion' }]
  if (permisos.tiene('configuracion.editar')) {
    opciones.push({ valor: 'organizacion', texto: 'La de la organizacion' })
  }
  return opciones
})

/** El modelo elegido, en el catalogo. `null` si ya no esta (SP-08). */
const modeloActual = computed<ModeloMotor | null>(
  () => motor.modelos.find((unModelo) => unModelo.clave === modelo.value) ?? null,
)

/** Opciones descargables; conserva la actual aunque supere el limite. */
const opcionesDeModelo = computed(() =>
  motor.modelos
    .filter(
      (unModelo) =>
        unModelo.vram_estimada_mb <= TAMANO_MAXIMO_MODELO_MB ||
        unModelo.clave === modelo.value,
    )
    .map((unModelo) => ({
      valor: unModelo.clave,
      texto:
        unModelo.vram_estimada_mb > TAMANO_MAXIMO_MODELO_MB
          ? `${unModelo.nombre} (supera el limite de ${TAMANO_MAXIMO_MODELO_MB} MB)`
          : unModelo.nombre,
    })),
)

const modeloSuperaLimite = computed(
  () =>
    modeloActual.value !== null &&
    modeloActual.value.vram_estimada_mb > TAMANO_MAXIMO_MODELO_MB,
)

/** La ventana maxima: la del modelo. La ventana pertenece al modelo. */
const maximoVentana = computed(() => modeloActual.value?.ventana_contexto ?? 4096)

/** Las paginas por bloque, segun la ventana elegida. */
const paginas = computed(() => paginasPorBloque(ventana.value))

/** El motivo por el que el bloque sale como sale (capacidad 5). */
const motivo = computed(() => motivoDelTamano(ventana.value))

/** El solapamiento tiene que ser menor que el bloque. */
const maximoSolapamiento = computed(() => Math.max(0, paginas.value - 1))

/** El modelo que el equipo puede correr, si se puede saber. */
const sugerencia = computed(() =>
  sugerirModelo(motor.modelos, capacidad.vramEstimadaMb),
)

/** El aviso cuando el modelo elegido no cabe en el equipo (CA-07). */
const advertenciaMemoria = computed(() =>
  modeloActual.value === null
    ? null
    : advertenciaDeMemoria(modeloActual.value, capacidad.vramEstimadaMb),
)

/** El modelo guardado ya no esta en el catalogo (SP-08). */
const modeloNoDisponible = computed(
  () => modelo.value !== '' && modeloActual.value === null,
)

/** El modelo en modo thinking: ralentiza la extraccion (suposicion 6). */
const modeloPensador = computed(() => modeloActual.value?.modo_thinking === true)

/** No se puede guardar un modelo que no esta en el catalogo. */
const puedeGuardar = computed(
  () =>
    modelo.value !== '' &&
    modeloActual.value !== null &&
    !modeloSuperaLimite.value &&
    !guardando.value,
)

/** Llena el formulario con los valores de una configuracion. */
function aplicar(configuracion: typeof motor.configuracion): void {
  if (configuracion === null) {
    return
  }
  modelo.value = configuracion.modelo
  ventana.value = configuracion.ventana_contexto
  solapamiento.value = configuracion.overlap_paginas
  temperatura.value = configuracion.temperatura
}

/**
 * Elige un modelo.
 *
 * Al cambiar de modelo, la ventana vuelve a la del modelo: la ventana
 * **pertenece** al modelo (suposicion 4 de la HU-04).
 */
function elegirModelo(nuevo: string): void {
  const elegido = motor.modelos.find((unModelo) => unModelo.clave === nuevo)
  if (elegido !== undefined && elegido.vram_estimada_mb > TAMANO_MAXIMO_MODELO_MB) {
    aviso.value = {
      texto: `El modelo supera el limite de descarga de ${TAMANO_MAXIMO_MODELO_MB} MB. Elija uno mas pequeno.`,
      tono: 'error',
    }
    return
  }

  modelo.value = nuevo
  if (elegido !== undefined) {
    ventana.value = elegido.ventana_contexto
  }
}

/** Cambia de ambito. El de la organizacion se pide al servidor. */
async function cambiarAmbito(nuevo: string): Promise<void> {
  if (nuevo !== 'organizacion') {
    ambito.value = 'usuario'
    aplicar(motor.configuracion)
    return
  }

  ambito.value = 'organizacion'
  await motor.cargarDeOrganizacion()
  aplicar(motor.configuracionDeOrganizacion)
}

/**
 * Guarda la configuracion del ambito que se esta editando.
 *
 * En el ambito de la **organizacion** el cambio afecta a todo el equipo, asi
 * que se pide confirmacion explicita antes de escribir (HU-04, 7.3).
 */
async function guardar(): Promise<void> {
  if (ambito.value === 'organizacion') {
    confirmandoGuardado.value = true
    return
  }
  await ejecutarGuardado()
}

/** Escribe la configuracion. */
async function ejecutarGuardado(): Promise<void> {
  guardando.value = true
  const resultado = await motor.guardar({
    ambito: ambito.value,
    modelo: modelo.value,
    ventana_contexto: ventana.value,
    overlap_paginas: solapamiento.value,
    temperatura: temperatura.value,
  })
  guardando.value = false
  confirmandoGuardado.value = false

  if (!resultado.ok) {
    aviso.value = { texto: resultado.mensaje, tono: 'error' }
    return
  }

  aviso.value = { texto: resultado.mensaje, tono: 'exito' }
  aplicar(
    ambito.value === 'organizacion'
      ? motor.configuracionDeOrganizacion
      : motor.configuracion,
  )
}

/**
 * Borra la configuracion personal.
 *
 * Es un borrado explicito: al borrar, vuelve a aplicar la de la
 * organizacion (CA-04).
 */
async function borrarPersonal(): Promise<void> {
  const resultado = await motor.borrarPersonal()
  confirmandoBorrado.value = false

  if (!resultado.ok) {
    aviso.value = { texto: resultado.mensaje, tono: 'error' }
    return
  }

  aviso.value = { texto: resultado.mensaje, tono: 'exito' }
  aplicar(motor.configuracion)
}

/** El valor de la ventana, en tokens. */
function formatoTokens(valor: number): string {
  return `${valor} tokens`
}

/** El valor del solapamiento, en paginas. */
function formatoPaginas(valor: number): string {
  return `${valor} ${valor === 1 ? 'pagina' : 'paginas'}`
}

/** El valor de la temperatura, con dos decimales. */
function formatoTemperatura(valor: number): string {
  return valor.toFixed(2)
}
</script>

<template>
  <main class="p-5">
    <header class="flex items-start justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          Configuracion del motor
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          El modelo con el que se analiza y los parametros que usa.
        </p>
      </div>

      <div class="flex items-end gap-2">
        <CampoSeleccion
          id="ambito"
          etiqueta="Ambito de la configuracion"
          ocultar-etiqueta
          :model-value="ambito"
          :opciones="opcionesDeAmbito"
          :deshabilitado="guardando"
          @update:model-value="cambiarAmbito"
        />

        <Boton
          id="guardar-configuracion"
          variante="primario"
          :deshabilitado="!puedeGuardar"
          @click="guardar"
        >
          Guardar
        </Boton>
      </div>
    </header>

    <AvisoEnLinea
      v-if="motor.error !== null"
      class="mt-6"
      :mensaje="motor.error"
    />

    <AvisoEnLinea
      v-if="aviso !== null"
      class="mt-6"
      :mensaje="aviso.texto"
      :tono="aviso.tono"
    />

    <Cargando
      v-if="!motor.cargados && motor.error === null"
      class="mt-6"
    />

    <template v-if="motor.cargados">
      <Panel
        class="mt-6"
        titulo="Modelo del motor"
      >
        <CampoSeleccion
          id="modelo"
          etiqueta="Modelo"
          :model-value="modelo"
          :opciones="opcionesDeModelo"
          :deshabilitado="guardando"
          @update:model-value="elegirModelo"
        />

        <p
          v-if="modeloActual !== null && modeloActual.nota !== null"
          class="mt-2 text-xs text-texto-3"
        >
          {{ modeloActual.nota }}
        </p>

        <AvisoEnLinea
          v-if="modeloPensador"
          class="mt-3"
          tono="alerta"
          mensaje="Modo thinking: este modelo genera tokens de razonamiento que consumen ventana y ralentizan la extraccion. Para extraccion estructurada se recomiendan Phi-4 mini y Llama 3.2 3B."
        />

        <AvisoEnLinea
          v-if="modeloNoDisponible"
          class="mt-3"
          tono="error"
          mensaje="El modelo guardado ya no esta en el catalogo. La configuracion sigue siendo valida para leer, pero no se puede volver a guardar con el."
        />

        <AvisoEnLinea
          v-if="modeloSuperaLimite"
          class="mt-3"
          tono="error"
          :mensaje="`El modelo guardado supera el limite de descarga de ${TAMANO_MAXIMO_MODELO_MB} MB. Elija uno mas pequeno para guardar otra configuracion.`"
        />

        <AvisoEnLinea
          v-if="advertenciaMemoria !== null"
          class="mt-3"
          tono="alerta"
          :mensaje="advertenciaMemoria"
        />

        <div
          v-if="sugerencia !== null && sugerencia.clave !== modelo"
          class="mt-3 border-t border-borde pt-3"
        >
          <p class="text-sm text-texto-2">
            Para este equipo, el modelo mas grande que cabe es
            {{ sugerencia.nombre }} ({{ sugerencia.vram_estimada_mb }} MB de VRAM
            estimada).
          </p>
          <Boton
            id="usar-sugerido"
            variante="fantasma"
            class="mt-1"
            @click="elegirModelo(sugerencia.clave)"
          >
            Usar este modelo
          </Boton>
        </div>

        <p
          v-if="capacidadEquipo !== null && capacidadEquipo.motivo !== null"
          class="mt-3 text-xs text-texto-3"
        >
          {{ capacidadEquipo.motivo }}
        </p>
      </Panel>

      <Panel
        class="mt-4"
        titulo="Modelo en este equipo"
      >
        <ModeloEnElEquipo
          :modelo="modeloActual"
          :compatible="capacidad.compatible"
          :motivo="capacidad.motivo"
        />

        <p
          v-if="modeloActual === null"
          class="text-sm text-texto-2"
        >
          No hay ningun modelo disponible para preparar en este equipo. Elija
          un modelo del catalogo.
        </p>
      </Panel>

      <Panel
        class="mt-4"
        titulo="Parametros"
      >
        <div class="grid gap-4 lg:grid-cols-3">
          <Deslizador
            id="ventana-contexto"
            v-model="ventana"
            etiqueta="Ventana de contexto"
            :min="2048"
            :max="maximoVentana"
            :paso="128"
            :formato-valor="formatoTokens"
            :deshabilitado="guardando"
            ayuda="Es la ventana del modelo. Bajarla hace el bloque mas pequeno."
          />

          <Deslizador
            id="solapamiento"
            v-model="solapamiento"
            etiqueta="Solapamiento entre bloques"
            :min="0"
            :max="maximoSolapamiento"
            :paso="1"
            :formato-valor="formatoPaginas"
            :deshabilitado="guardando"
            ayuda="Paginas que se repiten entre un bloque y el siguiente. Con cero, un dato que cae justo en el corte se puede perder."
          />

          <Deslizador
            id="temperatura"
            v-model="temperatura"
            etiqueta="Temperatura"
            :min="0"
            :max="1"
            :paso="0.05"
            :formato-valor="formatoTemperatura"
            :deshabilitado="guardando"
            ayuda="Baja para analisis de riesgos: el modelo extrae, no inventa."
          />
        </div>

        <div class="mt-4 border-t border-borde pt-3">
          <p class="text-sm font-semibold text-texto-2">
            Tamano de bloque
          </p>
          <p class="font-mono text-sm tabular-nums text-texto">
            {{ paginas }} {{ paginas === 1 ? 'pagina por bloque' : 'paginas por bloque' }}
          </p>
          <p class="mt-1 text-xs text-texto-3">
            {{ motivo }}
          </p>
        </div>

        <div class="mt-4 border-t border-borde pt-3">
          <Boton
            id="borrar-configuracion"
            variante="fantasma"
            :deshabilitado="guardando || ambito !== 'usuario'"
            @click="confirmandoBorrado = true"
          >
            Borrar mi configuracion
          </Boton>
        </div>
      </Panel>
    </template>

    <Dialogo
      :abierto="confirmandoGuardado"
      titulo="Cambiar la configuracion del equipo"
      @cerrar="confirmandoGuardado = false"
    >
      <p class="text-sm text-texto-2">
        Este cambio afecta a todas las personas de la organizacion: sus
        analisis usaran estos valores. Quien tenga su propia configuracion
        personal seguira usando la suya.
      </p>

      <template #acciones>
        <Boton
          variante="secundario"
          @click="confirmandoGuardado = false"
        >
          Cancelar
        </Boton>
        <Boton
          id="confirmar-guardado"
          variante="primario"
          :deshabilitado="guardando"
          @click="ejecutarGuardado"
        >
          Guardar para la organizacion
        </Boton>
      </template>
    </Dialogo>

    <Dialogo
      :abierto="confirmandoBorrado"
      titulo="Borrar la configuracion personal"
      @cerrar="confirmandoBorrado = false"
    >
      <p class="text-sm text-texto-2">
        Se borra la configuracion guardada por esta persona. Si la organizacion
        tiene una, esa vuelve a aplicarse; si no, se aplican los valores por
        defecto del sistema.
      </p>

      <template #acciones>
        <Boton
          variante="secundario"
          @click="confirmandoBorrado = false"
        >
          Cancelar
        </Boton>
        <Boton
          id="confirmar-borrado"
          variante="peligro"
          @click="borrarPersonal"
        >
          Borrar
        </Boton>
      </template>
    </Dialogo>
  </main>
</template>
