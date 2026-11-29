<script setup lang="ts">
/**
 * El modelo en este equipo (HU-05).
 *
 * Esta es la pieza que hace que la descarga sea una **decision** y no una
 * sorpresa: dice si el modelo esta en el equipo, deja aceptarlo o borrarlo,
 * y muestra el avance de la descarga.
 *
 * Lo que decide, y es todo lo que decide:
 *
 * 1. **Si el equipo puede correr el motor.** Sin WebGPU no hay analisis en el
 *    equipo, y la v1 no tiene otro camino (SP-01, DP-11): el aviso dice que
 *    falta, por que y que hacer, y **no se ofrece la descarga**.
 * 2. **Si el modelo ya esta en el equipo.** Si esta, no se descarga nada y la
 *    aplicacion funciona sin conexion (CA-07, CA-11).
 * 3. **La descarga**, con su dialogo de aceptacion (CA-03) y su progreso
 *    visible (CA-05).
 * 4. **El borrado**, para quien quiera liberar espacio (CA-10).
 */
import { computed, ref, watch } from 'vue'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import BarraProgreso from '@/components/BarraProgreso.vue'
import Boton from '@/components/Boton.vue'
import DialogoDescargaModelo from '@/components/DialogoDescargaModelo.vue'
import Dialogo from '@/components/Dialogo.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import {
  bytesDeModelo,
  formatoTamano,
  formatoTiempoRestante,
} from '@/services/motorNavegador'
import { TAMANO_MAXIMO_MODELO_MB } from '@/services/capacidad'
import { useCapacidadStore } from '@/stores/capacidad'
import { useDescargasStore } from '@/stores/descargas'
import type { ModeloMotor } from '@/stores/motor'

/**
 * La documentacion de WebGPU para Chrome.
 *
 * El aviso de SP-08 tiene que llevar a la documentacion del navegador: la
 * persona que ve "falta WebGPU" no sabe lo que es eso, y sin un sitio donde
 * leerlo el aviso no sirve de nada.
 */
const DOCUMENTACION_WEBGPU = 'https://developer.chrome.com/docs/web-platform/webgpu'

const props = defineProps<{
  /** El modelo del que se habla. `null` cuando todavia no hay ninguno. */
  modelo: ModeloMotor | null
  /** El equipo puede correr el motor. */
  compatible: boolean
  /** El motivo por el que el equipo no sirve. */
  motivo: string | null
}>()

const descargas = useDescargasStore()
const capacidad = useCapacidadStore()

/** El dialogo de aceptacion de la descarga esta abierto. */
const descargandoAhora = ref(false)

/** El dialogo de confirmacion del borrado esta abierto. */
const confirmandoBorrado = ref(false)

/** El estado del modelo en este equipo. */
const estado = computed(() =>
  props.modelo === null ? null : descargas.estadoDe(props.modelo.clave),
)

/** Los bytes que ocupa el modelo. */
const bytesTotales = computed(() =>
  props.modelo === null ? 0 : bytesDeModelo(props.modelo.vram_estimada_mb),
)

/** El modelo no se puede descargar por encima del tope estricto de HU-05. */
const superaLimite = computed(
  () => props.modelo !== null && props.modelo.vram_estimada_mb > TAMANO_MAXIMO_MODELO_MB,
)

/** El tamano del modelo, en palabras. */
const tamano = computed(() => formatoTamano(bytesTotales.value))

/** El tiempo que falta, en palabras. */
const restante = computed(() =>
  formatoTiempoRestante(estado.value?.segundosRestantes ?? null),
)

/** El porcentaje de la descarga. */
const porcentaje = computed(() => estado.value?.porcentaje ?? 0)

/** Los bytes que ya se descargaron, en palabras. */
const descargado = computed(() =>
  formatoTamano(estado.value?.bytesDescargados ?? 0),
)

/**
 * Mira si el modelo esta en la cache.
 *
 * Se repite cuando cambia el modelo: cada modelo tiene su propia copia en
 * el equipo.
 */
watch(
  () => props.modelo?.clave,
  (clave) => {
    if (clave !== undefined) {
      void descargas.comprobar(clave)
    }
  },
  { immediate: true },
)

watch(
  () => estado.value?.estado,
  (nuevoEstado) => {
    // Una descarga terminada no debe dejar abierto el dialogo de aceptacion:
    // ese dialogo solo tiene contenido para confirmar, progresar o reintentar.
    if (nuevoEstado === 'descargado' && descargandoAhora.value) {
      descargandoAhora.value = false
    }
  },
)

/** Pide la descarga. El dialogo pide la aceptacion. */
function pedirDescarga(): void {
  descargandoAhora.value = true
}

/**
 * Descarga el modelo.
 *
 * Esta funcion la llama el boton del dialogo: es un manejador de evento, y
 * por eso la descarga (y la peticion de almacenamiento persistente) sale de
 * aqui (CA-04).
 */
async function descargar(): Promise<void> {
  if (props.modelo === null) {
    return
  }
  await descargas.descargar(
    props.modelo.clave,
    bytesTotales.value,
    undefined,
    capacidad.espacio?.libreMb,
  )
}

/** Reintenta una descarga que fallo. */
async function reintentar(): Promise<void> {
  await descargar()
}

/** Cierra el dialogo de descarga. */
function cerrarDialogo(): void {
  descargandoAhora.value = false
}

/** Borra el modelo del equipo, previa confirmacion. */
async function borrar(): Promise<void> {
  if (props.modelo === null) {
    return
  }
  await descargas.borrar(props.modelo.clave)
  confirmandoBorrado.value = false
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <AvisoEnLinea
      v-if="!compatible"
      tono="error"
      :mensaje="motivo ?? 'Este equipo no puede ejecutar el analisis en el navegador.'"
    />

    <p
      v-if="!compatible"
      class="text-sm text-texto-2"
    >
      El analisis en el equipo queda bloqueado mientras el navegador no tenga
      WebGPU. Se puede seguir usando la aplicacion, pero no el analisis local.
      <a
        class="text-enlace hover:underline"
        :href="DOCUMENTACION_WEBGPU"
        target="_blank"
        rel="noreferrer"
      >Documentacion de WebGPU</a>
    </p>

    <template v-else-if="modelo !== null && estado !== null && superaLimite">
      <p class="text-sm text-texto-2">
        {{ modelo.nombre }} ({{ tamano }})
      </p>
      <AvisoEnLinea
        tono="error"
        :mensaje="`Este modelo supera el limite de descarga de ${TAMANO_MAXIMO_MODELO_MB} MB. Elija uno mas pequeno.`"
      />
    </template>

    <template v-else-if="modelo !== null && estado !== null">
      <div class="flex items-center justify-between gap-3">
        <p class="text-sm text-texto-2">
          {{ modelo.nombre }} ({{ tamano }})
        </p>

        <InsigniaEstado
          v-if="estado.estado === 'descargado'"
          texto="Listo"
          tono="exito"
        />
        <InsigniaEstado
          v-else-if="estado.estado === 'descargando'"
          texto="Descargando"
          tono="info"
        />
        <InsigniaEstado
          v-else-if="estado.estado === 'error'"
          texto="Error"
          tono="error"
        />
        <InsigniaEstado
          v-else
          texto="No descargado"
          tono="neutro"
        />
      </div>

      <template v-if="estado.estado === 'descargando'">
        <BarraProgreso
          :porcentaje="porcentaje"
          :etiqueta="`Descarga de ${modelo.nombre}`"
        />
        <p class="text-sm text-texto">
          {{ Math.round(porcentaje) }}% ({{ descargado }} de {{ tamano }})
        </p>
        <p class="text-xs text-texto-3">
          Faltan {{ restante }}
        </p>
      </template>

      <p
        v-else-if="estado.estado === 'descargado'"
        class="text-sm text-texto-2"
      >
        El modelo esta guardado en este equipo. No habra que descargarlo otra
        vez, y el analisis funciona sin conexion.
      </p>

      <p
        v-else-if="estado.estado === 'error'"
        class="text-sm text-error-texto"
      >
        {{ estado.error?.mensaje }}
      </p>

      <p
        v-else
        class="text-sm text-texto-2"
      >
        El modelo no esta en este equipo. Descargarlo ocupa {{ tamano }} y se
        descarga una sola vez.
      </p>

      <AvisoEnLinea
        v-if="estado.persistenciaDenegada && estado.estado !== 'descargando'"
        tono="alerta"
        mensaje="El navegador no confirmó el almacenamiento persistente. El modelo se descargó correctamente; si sigue en la caché, podrás usarlo sin descargarlo de nuevo. El navegador podría eliminarlo si necesita espacio o si borras los datos de este sitio."
      />

      <div class="flex items-center gap-2">
        <Boton
          v-if="estado.estado === 'descargado'"
          id="borrar-modelo"
          variante="fantasma"
          @click="confirmandoBorrado = true"
        >
          Borrar el modelo
        </Boton>

        <Boton
          v-else-if="estado.estado !== 'descargando'"
          id="descargar-modelo"
          variante="secundario"
          @click="estado.estado === 'error' ? reintentar() : pedirDescarga()"
        >
          {{ estado.estado === 'error' ? 'Reintentar' : 'Descargar el modelo' }}
        </Boton>
      </div>
    </template>

    <DialogoDescargaModelo
      :abierto="descargandoAhora"
      :nombre-modelo="modelo?.nombre ?? ''"
      :bytes-totales="bytesTotales"
      :descargando="estado?.estado === 'descargando'"
      :progreso="
        estado === null
          ? null
          : {
            porcentaje: estado.porcentaje,
            bytesDescargados: estado.bytesDescargados,
            bytesTotales: estado.bytesTotales,
            segundosRestantes: estado.segundosRestantes,
          }
      "
      :error="estado?.error?.mensaje ?? null"
      @cerrar="cerrarDialogo"
      @descargar="descargar"
      @reintentar="reintentar"
    />

    <Dialogo
      :abierto="confirmandoBorrado"
      titulo="Borrar el modelo de este equipo"
      @cerrar="confirmandoBorrado = false"
    >
      <p class="text-sm text-texto-2">
        Se borran los pesos del modelo de este equipo y se libera el espacio
        que ocupan. La proxima vez que se use el modelo habra que descargarlo
        otra vez.
      </p>

      <template #acciones>
        <Boton
          variante="secundario"
          @click="confirmandoBorrado = false"
        >
          Cancelar
        </Boton>
        <Boton
          id="confirmar-borrar-modelo"
          variante="peligro"
          @click="borrar"
        >
          Borrar el modelo
        </Boton>
      </template>
    </Dialogo>
  </div>
</template>
