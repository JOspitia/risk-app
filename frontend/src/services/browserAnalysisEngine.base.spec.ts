import { describe, expect, it } from 'vitest'

import {
  classifyEngineError,
  parseDownloadProgress,
} from '@/services/browserAnalysisEngine'

describe('browser model helpers', () => {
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
    ).toEqual({percentage: 43,
      downloadedBytes: 950 * 1024 * 1024,
      totalBytes: 2200 * 1024 * 1024,
      remainingSeconds: 159,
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
