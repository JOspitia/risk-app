import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'

/**
 * The ETL in a Web Worker (Gate 7 of `CHECKLIST.md`).
 *
 * Three facts are verified here:
 *
 * 1. The document is read **in the worker**: the interface thread never
 *    touches the PDF reader.
 * 2. The interface thread is **not blocked** while the extraction runs: it
 *    keeps answering other work.
 * 3. The worker itself produces the pages and the same failures the
 *    extraction always produced.
 *
 * The PDF reader is mocked: this verifies the decisions of the application,
 * not the reader.
 */
vi.mock('pdfjs-dist', () => ({
  getDocument: vi.fn(),
  GlobalWorkerOptions: { workerSrc: '' },
}))
vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/pdf.worker.js' }))

import { getDocument } from 'pdfjs-dist'

import { extractPdfPages } from './pdfPipeline'
import { runExtraction } from '@/workers/etl.worker'

const FILE = new File([new Uint8Array([1])], 'report.pdf', { type: 'application/pdf' })

/**
 * A worker that answers as the real one does, after a few turns of the
 * event loop.
 */
class FakeWorker {
  static instances: FakeWorker[] = []
  /** The answer the worker sends back. */
  static answer: { id: number; pages?: string[]; error?: string } = { id: 1, pages: ['Page one'] }
  /** Messages the worker sends before the answer, one per turn of the event loop. */
  static prelude: unknown[] = []
  /** How many turns of the event loop the worker waits before answering. */
  static turns = 2

  onmessage: ((event: MessageEvent) => void) | null = null
  onerror: ((event: unknown) => void) | null = null
  /** What the interface thread sent to the worker. */
  posted: unknown[] = []
  /** Whether the worker was terminated. */
  terminated = false

  constructor(
    readonly url: string,
    readonly options?: WorkerOptions,
  ) {
    FakeWorker.instances.push(this)
  }

  postMessage(message: unknown): void {
    this.posted.push(message)
    let remaining = FakeWorker.turns
    const answer = (): void => {
      const prelude = FakeWorker.prelude.shift()
      if (prelude !== undefined) {
        this.onmessage?.({ data: prelude } as MessageEvent)
        setTimeout(answer, 0)
        return
      }
      remaining -= 1
      if (remaining > 0) {
        setTimeout(answer, 0)
        return
      }
      this.onmessage?.({ data: FakeWorker.answer } as MessageEvent)
    }
    setTimeout(answer, 0)
  }

  terminate(): void {
    this.terminated = true
  }
}

/** A PDF built from the supplied pages and their text. */
function pdfWith(pages: string[][]): void {
  vi.mocked(getDocument).mockReturnValue({
    promise: Promise.resolve({
      numPages: pages.length,
      getPage: async (number: number) => ({
        getTextContent: async () => ({
          items: pages[number - 1]?.map((str) => ({
            str,
            hasEOL: true,
          })) ?? [],
        }),
      }),
    }),
    destroy: vi.fn(),
  } as unknown as ReturnType<typeof getDocument>)
}

describe('the ETL in a Web Worker', () => {
  beforeEach(() => {
    FakeWorker.instances = []
    FakeWorker.answer = { id: 1, pages: ['Page one'] }
    FakeWorker.prelude = []
    FakeWorker.turns = 2
    vi.stubGlobal('Worker', FakeWorker)
    vi.mocked(getDocument).mockReset()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('reads the document in the worker and not in the interface thread', async () => {
    const pages = await extractPdfPages(FILE)

    expect(pages).toEqual(['Page one'])
    // The interface thread never opens the PDF: the worker does.
    expect(getDocument).not.toHaveBeenCalled()
    expect(FakeWorker.instances).toHaveLength(1)
    // The document is cloned to the worker, and it is the same document.
    const request = FakeWorker.instances[0]?.posted[0] as { id: number; file: File }
    expect(request.id).toBe(1)
    expect(request.file).toBe(FILE)
    // The worker does not stay alive holding the document.
    expect(FakeWorker.instances[0]?.terminated).toBe(true)
  })

  it('keeps the interface thread free while the document is read', async () => {
    let ticks = 0
    const timer = setInterval(() => {
      ticks += 1
    }, 0)

    await extractPdfPages(FILE)

    clearInterval(timer)
    // The extraction was pending and the interface thread kept working.
    expect(ticks).toBeGreaterThan(0)
  })

  it('ignores the messages that are not the answer of the request', async () => {
    // The dev server sends its own handshake to a module worker, and another
    // request may be in flight: neither is the answer of this extraction.
    FakeWorker.prelude = [
      { sourceName: 'worker', targetName: 'main', action: 'ready', data: {} },
      { id: 99, pages: ['The answer of another request'] },
      null,
    ]

    const pages = await extractPdfPages(FILE)

    expect(pages).toEqual(['Page one'])
  })

  it('fails when the worker answers without pages and without a reason', async () => {
    // Resolving with no pages would look like an empty document.
    FakeWorker.answer = { id: 1 }

    await expect(extractPdfPages(FILE)).rejects.toThrow(
      'The document could not be read in this browser.',
    )
  })

  it('answers with the pages the worker read', async () => {
    pdfWith([['Text from the first page'], []])

    const response = await runExtraction({ id: 7, file: FILE })

    expect(response.id).toBe(7)
    expect(response.pages?.[0]).toContain('Text from the first page')
    expect(response.pages).toHaveLength(2)
    expect(response.error).toBeUndefined()
  })

  it('answers with the same failure the extraction always reported', async () => {
    pdfWith([[]])

    const response = await runExtraction({ id: 3, file: FILE })

    expect(response.error).toBe(
      'This document has no selectable text. It needs an OCR that is not available yet.',
    )
  })

  it('reads the document in the interface thread when the browser has no workers', async () => {
    vi.stubGlobal('Worker', undefined)
    pdfWith([['Text from the first page']])

    const pages = await extractPdfPages(FILE)

    expect(pages[0]).toContain('Text from the first page')
    expect(getDocument).toHaveBeenCalledOnce()
  })
})
