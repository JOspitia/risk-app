/**
 * Device capability detection.
 *
 * The model runs **in the browser** (ADR-06), so the browser—not the server—
 * determines which model may fit on the device. The server validates the model
 * against the catalog (SP-02), while the browser detects device capability.
 *
 * **Detection is approximate.** WebGPU does not expose GPU memory. It provides
 * an adapter and, in some browsers, system memory (`navigator.deviceMemory`).
 * The reported value is therefore an **estimate**, so a possibly-too-large
 * model is saved with a warning rather than rejected (SP-03, CA-07).
 *
 * When the browser reports no capability, the system offers the default and
 * asks the user to choose manually (EC-04).
 */

import type { EngineModel } from '@/stores/model'

/** Device capability reported by the browser. */
export type CapacidadEquipo = {
  /** Whether the browser has WebGPU and a graphics adapter. */
  webgpu: boolean
  /** Estimated GPU memory in megabytes, if available. */
  vram_estimada_mb: number | null
  /** Why capability detection was unavailable. */
  motivo: string | null
}

/** Estimated share of system memory available to the GPU. */
const PORCION_DE_MEMORIA = 0.5

/** Leave headroom for the context cache and runtime beyond model weights. */
export const MARGEN_DEL_EQUIPO = 0.75

/** Strict model download limit from HU-05, in megabytes. */
export const TAMANO_MAXIMO_MODELO_MB = 3072

type NavegadorConGpu = {
  gpu?: {
    requestAdapter(): Promise<unknown>
  }
}

type NavegadorConMemoria = {
  deviceMemory?: number
}

/** Detect device capability. Detection failures never prevent use of the screen. */
export async function detectarCapacidad(): Promise<CapacidadEquipo> {
  const gpu = (navigator as unknown as NavegadorConGpu).gpu
  if (gpu === undefined) {
    return {
      webgpu: false,
      vram_estimada_mb: null,
      motivo:
        'This browser has no WebGPU, which the engine needs to run on this device. Chrome or Edge on a device with a compatible GPU has it.',
    }
  }

  // Detection **never** throws: if the adapter cannot be queried, the
  // result is "could not detect" with the reason.
  const adaptador = await gpu.requestAdapter().catch(() => null)
  if (adaptador === null || adaptador === undefined) {
    return {
      webgpu: false,
      vram_estimada_mb: null,
      motivo:
        'The browser found no graphics adapter. Check that hardware acceleration is enabled on this device.',
    }
  }

  const memoriaGb = (navigator as unknown as NavegadorConMemoria).deviceMemory
  if (memoriaGb === undefined) {
    return {
      webgpu: true,
      vram_estimada_mb: null,
      motivo:
        'The browser does not report the device memory, so it is not possible to calculate which model fits. Choose the model by hand.',
    }
  }

  return {
    webgpu: true,
    vram_estimada_mb: Math.round(memoriaGb * 1000 * PORCION_DE_MEMORIA),
    motivo: null,
  }
}

/**
 * Return the largest model that fits with headroom, or `null` when unknown.
 * Prefer models recommended for structured extraction because Qwen's
 * *thinking* mode adds latency without helping with a fixed schema.
 * The suggestion is **not applied automatically** (CA-06).
 */
export function sugerirModelo(
  modelos: EngineModel[],
  vramEstimadaMb: number | null,
): EngineModel | null {
  const memoryUnknown = vramEstimadaMb === null || vramEstimadaMb === 0
  const limit = memoryUnknown
    ? Number.POSITIVE_INFINITY
    : vramEstimadaMb * MARGEN_DEL_EQUIPO
  const fittingModels = modelos.filter(
    (model) =>
      model.estimated_vram_mb <= TAMANO_MAXIMO_MODELO_MB &&
      model.estimated_vram_mb <= limit,
  )
  if (fittingModels.length === 0) {
    return null
  }

  if (memoryUnknown) {
    return fittingModels.reduce((smaller, model) =>
      model.estimated_vram_mb < smaller.estimated_vram_mb ? model : smaller,
    )
  }

  const recommendedModels = fittingModels.filter((model) => model.recommended_for_extraction)
  const candidates = recommendedModels.length > 0 ? recommendedModels : fittingModels

  return candidates.reduce((largest, model) =>
    model.estimated_vram_mb > largest.estimated_vram_mb ? model : largest,
  )
}

/** Return a warning when the model may not fit, or `null` when capability is unknown. */
export function advertenciaDeMemoria(
  modelo: EngineModel,
  vramEstimadaMb: number | null,
): string | null {
  if (vramEstimadaMb === null) {
    return null
  }
  if (modelo.estimated_vram_mb <= vramEstimadaMb) {
    return null
  }
  return (
    `This model needs ${modelo.estimated_vram_mb} MB of VRAM and the device ` +
    `reports ${vramEstimadaMb} MB. It can be tried, but it is likely to fail.`
  )
}
