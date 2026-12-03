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
export type DeviceCapability = {
  /** Whether the browser has WebGPU and a graphics adapter. */
  webgpu: boolean
  /** Estimated GPU memory in megabytes, if available. */
  estimated_vram_mb: number | null
  /** Why capability detection was unavailable. */
  reason: string | null
}

/** Estimated share of system memory available to the GPU. */
const MEMORY_SHARE = 0.5

/** Leave headroom for the context cache and runtime beyond model weights. */
export const DEVICE_MARGIN = 0.75

/** Strict model download limit from HU-05, in megabytes. */
export const MAX_MODEL_SIZE_MB = 3072

type NavigatorWithGpu = {
  gpu?: {
    requestAdapter(): Promise<unknown>
  }
}

type NavigatorWithMemory = {
  deviceMemory?: number
}

/** Detect device capability. Detection failures never prevent use of the screen. */
export async function detectCapability(): Promise<DeviceCapability> {
  const gpu = (navigator as unknown as NavigatorWithGpu).gpu
  if (gpu === undefined) {
    return {
      webgpu: false,
      estimated_vram_mb: null,
      reason:
        'This browser has no WebGPU, which the engine needs to run on this device. Chrome or Edge on a device with a compatible GPU has it.',
    }
  }

  // Detection **never** throws: if the adapter cannot be queried, the
  // result is "could not detect" with the reason.
  const adapter = await gpu.requestAdapter().catch(() => null)
  if (adapter === null || adapter === undefined) {
    return {
      webgpu: false,
      estimated_vram_mb: null,
      reason:
        'The browser found no graphics adapter. Check that hardware acceleration is enabled on this device.',
    }
  }

  const memoryGb = (navigator as unknown as NavigatorWithMemory).deviceMemory
  if (memoryGb === undefined) {
    return {
      webgpu: true,
      estimated_vram_mb: null,
      reason:
        'The browser does not report the device memory, so it is not possible to calculate which model fits. Choose the model by hand.',
    }
  }

  return {
    webgpu: true,
    estimated_vram_mb: Math.round(memoryGb * 1000 * MEMORY_SHARE),
    reason: null,
  }
}

/**
 * Return the largest model that fits with headroom, or `null` when unknown.
 * Prefer models recommended for structured extraction because Qwen's
 * *thinking* mode adds latency without helping with a fixed schema.
 * The suggestion is **not applied automatically** (CA-06).
 */
export function suggestModel(
  models: EngineModel[],
  estimatedVramMb: number | null,
): EngineModel | null {
  const memoryUnknown = estimatedVramMb === null || estimatedVramMb === 0
  const limit = memoryUnknown
    ? Number.POSITIVE_INFINITY
    : estimatedVramMb * DEVICE_MARGIN
  const fittingModels = models.filter(
    (model) =>
      model.estimated_vram_mb <= MAX_MODEL_SIZE_MB &&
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
export function memoryWarning(
  model: EngineModel,
  estimatedVramMb: number | null,
): string | null {
  if (estimatedVramMb === null) {
    return null
  }
  if (model.estimated_vram_mb <= estimatedVramMb) {
    return null
  }
  return (
    `This model needs ${model.estimated_vram_mb} MB of VRAM and the device ` +
    `reports ${estimatedVramMb} MB. It can be tried, but it is likely to fail.`
  )
}
