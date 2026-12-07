/**
 * The ETL of the analysis, from the point of view of the interface thread.
 *
 * **The extraction runs in a Web Worker** (Gate 7 of `CHECKLIST.md`): the
 * file is cloned to `workers/etl.worker.ts`, which reads the pages and
 * answers with their text. The interface thread only waits for the answer,
 * so the screen keeps responding while the document is read.
 *
 * The public behavior does not change: `extractPdfPages()` returns the pages
 * of the document and fails with the same message it always failed with
 * (SP-01, CA-01).
 *
 * When the browser does not support Web Workers, the extraction runs here.
 * That path exists for the test environment and for old browsers; it is not
 * the one the product uses.
 */

import type { EtlRequest, EtlResponse } from '@/workers/etl.worker'

/** The message when the worker cannot be used at all. */
const WORKER_UNAVAILABLE =
  'The document could not be read in this browser.'

/**
 * Reads the pages of the document in the ETL worker.
 *
 * The worker is created for one document and terminated afterwards: a
 * worker that stays alive holds the memory of the document for nothing.
 */
async function extractInWorker(file: File): Promise<string[]> {
  const worker = new Worker(new URL('../workers/etl.worker.ts', import.meta.url), {
    type: 'module',
  })
  try {
    return await new Promise<string[]>((resolve, reject) => {
      worker.onmessage = (event: MessageEvent<EtlResponse>) => {
        const response = event.data
        if (response.error !== undefined) {
          reject(new Error(response.error))
          return
        }
        resolve(response.pages ?? [])
      }
      worker.onerror = () => {
        reject(new Error(WORKER_UNAVAILABLE))
      }
      const request: EtlRequest = { id: 1, file }
      worker.postMessage(request)
    })
  } finally {
    worker.terminate()
  }
}

/** Extracts text page by page in the browser; PDF bytes are never sent to the API. */
export async function extractPdfPages(file: File): Promise<string[]> {
  if (typeof Worker === 'undefined') {
    // The browser does not support workers: the extraction runs here.
    const { extractPagesFromDocument } = await import('./pdfPipelineText')
    return extractPagesFromDocument(file)
  }
  return extractInWorker(file)
}
