/**
 * The ETL worker (Gate 7 of `CHECKLIST.md`).
 *
 * **The extraction of the document runs here, not in the interface thread.**
 * Reading a PDF page by page is the first long task of an analysis, and the
 * person is looking at the screen while it happens: the interface stays
 * usable because the work is not on its thread.
 *
 * The worker receives the file and answers with the pages of text. The
 * bytes never leave the device: the file is cloned into this worker and the
 * text is cloned back (CA-10).
 *
 * The protocol is a request with an identifier and an answer with the same
 * identifier, so several requests can be in flight without mixing their
 * answers.
 */

import { extractPagesFromDocument } from '@/services/pdfPipelineText'

/** What the interface thread sends to this worker. */
export type EtlRequest = {
  /** Identifier of the request. */
  id: number
  /** The document to read. */
  file: File
}

/** What this worker answers. */
export type EtlResponse = {
  /** Identifier of the request that is answered. */
  id: number
  /** The pages of text, when the extraction succeeded. */
  pages?: string[]
  /** The reason of the failure, when it did not succeed. */
  error?: string
}

/**
 * Reads the document and answers with its pages.
 *
 * The failure is **not** thrown: it travels in the answer, so the interface
 * thread receives the same message the extraction would have raised.
 */
export async function runExtraction(request: EtlRequest): Promise<EtlResponse> {
  try {
    return { id: request.id, pages: await extractPagesFromDocument(request.file) }
  } catch (failure) {
    return {
      id: request.id,
      error:
        failure instanceof Error
          ? failure.message
          : 'The document could not be read in this browser.',
    }
  }
}

self.onmessage = (event: MessageEvent<EtlRequest>) => {
  void runExtraction(event.data).then((response) => {
    self.postMessage(response)
  })
}
