import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { espacioDisponible, type EspacioAlmacenamiento } from '@/services/almacenamiento'
import { detectarCapacidad, type CapacidadEquipo } from '@/services/capacidad'

/**
 * La capacidad del equipo (HU-05).
 *
 * La deteccion **ocurre una vez, al entrar a la aplicacion** (suposicion 8 de
 * la HU): la persona tiene que saber si su equipo puede con el trabajo
 * **antes** de comprometerse a un archivo (CA-01). Por eso vive en una tienda
 * y no en la pantalla: la comprueban la pantalla de inicio y la del motor, y
 * las dos ven el mismo resultado.
 *
 * La deteccion no lanza nunca: si falla, el resultado es "no se pudo detectar"
 * con el motivo, y la pantalla lo dice (EC-04).
 */
export const useCapacidadStore = defineStore('capacidad', () => {
  /** Lo que el equipo reporta. `null` mientras no se ha comprobado. */
  const capacidad = ref<CapacidadEquipo | null>(null)
  /** El espacio que el navegador dice que hay. */
  const espacio = ref<EspacioAlmacenamiento | null>(null)
  /** La comprobacion esta en marcha. */
  const detectando = ref(false)
  /** La comprobacion ya se hizo: no se repite. */
  const comprobado = ref(false)

  /**
   * El equipo puede correr el motor.
   *
   * `false` cuando no hay WebGPU (SP-01) o cuando la comprobacion todavia no
   * ha terminado. Un equipo que no puede correr el motor **no puede analizar
   * en su equipo**: en la v1 no hay otro camino (DP-11).
   */
  const compatible = computed(() => capacidad.value?.webgpu === true)

  /**
   * El motivo por el que el equipo no sirve, o `null` si no hay motivo.
   *
   * El motivo **no es lo mismo que la incompatibilidad**: un equipo que si
   * tiene WebGPU tambien puede tener un motivo, y ese motivo es
   * informativo ("el navegador no informa de la memoria, elija el modelo a
   * mano"). La incompatibilidad la dice `compatible`.
   */
  const motivo = computed(() => capacidad.value?.motivo ?? null)

  /** Los megabytes de VRAM estimados, si los hay. */
  const vramEstimadaMb = computed(() => capacidad.value?.vram_estimada_mb ?? null)

  /**
   * Comprueba la capacidad del equipo.
   *
   * **No se repite**: la comprobacion pide un adaptador de grafica al
   * navegador, y volver a pedirlo en cada pantalla es trabajo de mas. Si ya
   * se comprobó, la promesa termina de inmediato.
   */
  async function detectar(): Promise<void> {
    if (comprobado.value || detectando.value) {
      return
    }

    detectando.value = true
    try {
      capacidad.value = await detectarCapacidad()
      espacio.value = await espacioDisponible()
      comprobado.value = true
    } finally {
      detectando.value = false
    }
  }

  function limpiar(): void {
    capacidad.value = null
    espacio.value = null
    detectando.value = false
    comprobado.value = false
  }

  return {
    capacidad,
    espacio,
    detectando,
    comprobado,
    compatible,
    motivo,
    vramEstimadaMb,
    detectar,
    limpiar,
  }
})
