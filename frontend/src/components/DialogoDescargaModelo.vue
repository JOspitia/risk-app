<script setup lang="ts">
/**
 * El dialogo de descarga del modelo (HU-05).
 *
 * **La descarga de gigabytes se pide antes de empezar** (CA-03): el boton de
 * la pantalla abre este dialogo, y aqui es donde la persona decide. El
 * boton de "Descargar el modelo" es el que dispara la descarga, y el que pide
 * al navegador el almacenamiento persistente (CA-04).
 *
 * El dialogo explica tres cosas, porque el usuario es personal administrativo
 * y no va a saber lo que es un modelo:
 *
 * 1. **Cuanto** se descarga.
 * 2. **Que es una sola vez** y que queda guardado en este equipo.
 * 3. **Que el documento no sale del equipo**.
 *
 * Los textos no usan "tu": se dirigen a la persona de forma neutra (seccion
 * 14 de `docs/ARQUITECTURA-FRONTEND.md`).
 */
import { computed } from 'vue'

import BarraProgreso from '@/components/BarraProgreso.vue'
import Boton from '@/components/Boton.vue'
import Dialogo from '@/components/Dialogo.vue'
import {
  formatoTamano,
  formatoTiempoRestante,
  segundosEstimados,
  VELOCIDAD_ESTIMADA_MB_S,
  type ProgresoDescarga,
} from '@/services/motorNavegador'

const props = withDefaults(
  defineProps<{
    /** El dialogo esta abierto. */
    abierto?: boolean
    /** El nombre del modelo que se va a descargar. */
    nombreModelo: string
    /** Los bytes que se esperan en total. */
    bytesTotales: number
    /** La descarga esta en marcha. */
    descargando?: boolean
    /** El avance de la descarga, si lo hay. */
    progreso?: ProgresoDescarga | null
    /** El mensaje de la ultima falla, si la hubo. */
    error?: string | null
  }>(),
  {
    abierto: false,
    descargando: false,
    progreso: null,
    error: null,
  },
)

const emit = defineEmits<{
  cerrar: []
  descargar: []
  reintentar: []
}>()

/** El tamano de la descarga, en palabras. */
const tamano = computed(() => formatoTamano(props.bytesTotales))

/** Los minutos que se esperan, a la velocidad supuesta. */
const minutosEstimados = computed(() => Math.max(1, Math.round(segundosEstimados(props.bytesTotales) / 60)))

/** El porcentaje de la descarga en curso. */
const porcentaje = computed(() => props.progreso?.porcentaje ?? 0)

/** Los bytes que ya se descargaron, en palabras. */
const descargado = computed(() => formatoTamano(props.progreso?.bytesDescargados ?? 0))

/** El tiempo que falta, en palabras. */
const restante = computed(() => formatoTiempoRestante(props.progreso?.segundosRestantes ?? null))
</script>

<template>
  <Dialogo
    :abierto="abierto"
    titulo="Descargar el modelo"
    @cerrar="emit('cerrar')"
  >
    <template v-if="error !== null">
      <p class="text-sm text-error-texto">
        {{ error }}
      </p>
    </template>

    <template v-else-if="descargando">
      <p class="text-sm text-texto-2">
        Descargando {{ nombreModelo }}...
      </p>

      <div class="mt-3">
        <BarraProgreso
          :porcentaje="porcentaje"
          :etiqueta="`Descarga de ${nombreModelo}`"
        />
      </div>

      <p class="mt-2 text-sm text-texto">
        {{ Math.round(porcentaje) }}% ({{ descargado }} de {{ tamano }})
      </p>
      <p class="text-xs text-texto-3">
        Faltan {{ restante }}
      </p>
    </template>

    <template v-else>
      <p class="text-sm text-texto-2">
        Para analizar en este equipo, el navegador necesita descargar el modelo
        {{ nombreModelo }} ({{ tamano }}).
      </p>
      <p class="mt-2 text-sm text-texto-2">
        Se descarga una sola vez y queda guardado en este equipo. El documento
        nunca sale de este equipo.
      </p>
      <p class="mt-2 text-xs text-texto-3">
        A una velocidad de {{ VELOCIDAD_ESTIMADA_MB_S }} MB/s, tardara unos
        {{ minutosEstimados }} minutos.
      </p>
    </template>

    <template #acciones>
      <Boton
        variante="secundario"
        @click="emit('cerrar')"
      >
        {{ descargando ? 'Cerrar' : 'Cancelar' }}
      </Boton>

      <Boton
        v-if="error !== null"
        id="reintentar-descarga"
        variante="primario"
        @click="emit('reintentar')"
      >
        Reintentar
      </Boton>

      <Boton
        v-else-if="!descargando"
        id="confirmar-descarga"
        variante="primario"
        @click="emit('descargar')"
      >
        Descargar el modelo
      </Boton>
    </template>
  </Dialogo>
</template>
