import { describe, expect, it } from 'vitest'

import {
  classifyEngineError,
  parseDownloadProgress,
} from '@/services/browserAnalysisEngine'

describe('helpers del model del navegador', () => {
  it('parses bytes and remaining time from a WebLLM report', () => {
    expect(
      parseDownloadProgress(
        {
          progress: 43,
          timeElapsed: 120,
          text: '950 MB fetched',
        },
        2200 * 1024 * 1024,
      ),
    ).toEqual({porcentaje: 43,
      bytesDescargados: 950 * 1024 * 1024,
      bytesTotales: 2200 * 1024 * 1024,
      segundosRestantes: 159,
    })
  })

  it('classifies quota errors with required and available storage', () => {
    const error = classifyEngineError(new Error('Quota exceeded'), false, 2200 * 1024 * 1024, 512)

    expect(error.code).toBe('insufficient_storage')
    expect(error.message).toContain('2.2 GB are needed')
    expect(error.message).toContain('512 MB available')
  })

  it('recognizes a load failure for a model already in the cache', () => {
    expect(classifyEngineError(new Error('worker failed'), true, 10).code).toBe(
      'corrupt_cache',
    )
  })
})
