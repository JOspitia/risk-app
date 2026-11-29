/**
 * La capacidad del equipo.
 *
 * El motor corre **en el navegador** (ADR-06), asi que la pregunta de "que
 * modelo cabe en esta maquina" la responde el navegador, no el servidor: el
 * servidor valida el modelo contra el catalogo (SP-02), y el navegador
 * detecta lo que la maquina puede correr.
 *
 * **La deteccion es aproximada.** WebGPU no expone la VRAM de la tarjeta: lo
 * que hay es un adaptador y, en algunos navegadores, la memoria del sistema
 * (`navigator.deviceMemory`). Por eso la cifra es una **estimacion**, y por
 * eso un modelo que no cabe se guarda con una advertencia en vez de ser un
 * error (SP-03, CA-07).
 *
 * Cuando el navegador no informa de nada, no hay sugerencia que hacer: se
 * ofrece el default y se pide elegir a mano (EC-04).
 */

import type { ModeloMotor } from '@/stores/motor'

/**
 * Lo que el equipo reporta.
 *
 * `vram_estimada_mb` es `null` cuando el navegador no lo dice: no se inventa
 * una cifra (EC-04).
 */
export type CapacidadEquipo = {
  /** El navegador tiene WebGPU y un adaptador. */
  webgpu: boolean
  /** Los megabytes de VRAM estimados, si hay estimacion. */
  vram_estimada_mb: number | null
  /** Por que no se pudo detectar, cuando no se pudo. */
  motivo: string | null
}

/**
 * La porcion de la memoria del sistema que se supone que es VRAM.
 *
 * La tarjeta de grafica no puede usar mas memoria que la que tiene el
 * equipo, y normalmente usa una parte. Es una **estimacion** a proposito:
 * el motor deja margen aparte (ver `MARGEN_DEL_EQUIPO`).
 */
const PORCION_DE_MEMORIA = 0.5

/**
 * El margen que se deja al modelo.
 *
 * El motor necesita memoria ademas de los pesos: la cache de la ventana de
 * contexto y el runtime. Por eso un modelo solo se propone cuando ocupa como
 * maximo este porcentaje de lo que el equipo reporta.
 */
export const MARGEN_DEL_EQUIPO = 0.75

/** Limite estricto de descarga de la HU-05, en megabytes. */
export const TAMANO_MAXIMO_MODELO_MB = 3072

type NavegadorConGpu = {
  gpu?: {
    requestAdapter(): Promise<unknown>
  }
}

type NavegadorConMemoria = {
  deviceMemory?: number
}

/**
 * Detecta lo que el equipo puede hacer.
 *
 * Nunca lanza: si la deteccion falla, el resultado es "no se pudo detectar"
 * con el motivo. Un error de deteccion no puede impedir usar la pantalla.
 */
export async function detectarCapacidad(): Promise<CapacidadEquipo> {
  const gpu = (navigator as unknown as NavegadorConGpu).gpu
  if (gpu === undefined) {
    return {
      webgpu: false,
      vram_estimada_mb: null,
      motivo:
        'Este navegador no tiene WebGPU, que es lo que el motor necesita para correr en el equipo. Chrome o Edge en un equipo con GPU compatible lo tienen.',
    }
  }

  // La deteccion **nunca** lanza: si el adaptador no se puede pedir, el
  // resultado es "no se pudo detectar" con el motivo.
  const adaptador = await gpu.requestAdapter().catch(() => null)
  if (adaptador === null || adaptador === undefined) {
    return {
      webgpu: false,
      vram_estimada_mb: null,
      motivo:
        'El navegador no encontro un adaptador de grafica. Revise que la aceleracion por hardware este activada en el equipo.',
    }
  }

  const memoriaGb = (navigator as unknown as NavegadorConMemoria).deviceMemory
  if (memoriaGb === undefined) {
    return {
      webgpu: true,
      vram_estimada_mb: null,
      motivo:
        'El navegador no informa de la memoria del equipo, asi que no se puede calcular que modelo cabe. Elija el modelo a mano.',
    }
  }

  return {
    webgpu: true,
    vram_estimada_mb: Math.round(memoriaGb * 1000 * PORCION_DE_MEMORIA),
    motivo: null,
  }
}

/**
 * El modelo que el equipo puede correr, o `null` si no se puede saber.
 *
 * Es el **mayor** que cabe con margen. Entre los que caben se prefieren los
 * recomendados para extraccion estructurada: los de la familia Qwen traen
 * modo *thinking* y ralentizan la extraccion sin aportar a un esquema fijo.
 *
 * La sugerencia **no se aplica sola**: la persona decide (CA-06).
 */
export function sugerirModelo(
  modelos: ModeloMotor[],
  vramEstimadaMb: number | null,
): ModeloMotor | null {
  const memoriaDesconocida = vramEstimadaMb === null || vramEstimadaMb === 0
  const limite = memoriaDesconocida
    ? Number.POSITIVE_INFINITY
    : vramEstimadaMb * MARGEN_DEL_EQUIPO
  const queCaben = modelos.filter(
    (modelo) =>
      modelo.vram_estimada_mb <= TAMANO_MAXIMO_MODELO_MB &&
      modelo.vram_estimada_mb <= limite,
  )
  if (queCaben.length === 0) {
    return null
  }

  if (memoriaDesconocida) {
    return queCaben.reduce((menor, modelo) =>
      modelo.vram_estimada_mb < menor.vram_estimada_mb ? modelo : menor,
    )
  }

  const recomendados = queCaben.filter((modelo) => modelo.recomendado_extraccion)
  const candidatos = recomendados.length > 0 ? recomendados : queCaben

  return candidatos.reduce((elMayor, modelo) =>
    modelo.vram_estimada_mb > elMayor.vram_estimada_mb ? modelo : elMayor,
  )
}

/**
 * El texto de la advertencia cuando el modelo no cabe en el equipo.
 *
 * Devuelve `null` cuando el modelo cabe, o cuando el equipo no reporta
 * VRAM: en ese caso no hay nada que advertir (EC-04).
 */
export function advertenciaDeMemoria(
  modelo: ModeloMotor,
  vramEstimadaMb: number | null,
): string | null {
  if (vramEstimadaMb === null) {
    return null
  }
  if (modelo.vram_estimada_mb <= vramEstimadaMb) {
    return null
  }
  return (
    `Este modelo necesita ${modelo.vram_estimada_mb} MB de VRAM y el equipo ` +
    `reporta ${vramEstimadaMb} MB. Se puede intentar, pero es probable que falle.`
  )
}
