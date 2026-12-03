import { describe, expect, it, vi } from 'vitest'

/**
 * PDF text extraction (HU-07).
 *
 * Verify ETL decisions: a PDF without a text layer stops with the OCR message
 * (SP-01, CA-01); an empty page does not stop the document (EC-03); and
 * repeated headers and footers are removed (D7).
 *
 * `pdf.js` is mocked: this tests application behavior, not the PDF reader.
 */
vi.mock('pdfjs-dist', () => ({
  getDocument: vi.fn(),
  GlobalWorkerOptions: { workerSrc: '' },
}))
vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/pdf.worker.js' }))

import { getDocument } from 'pdfjs-dist'

import { extractPdfPages } from './pdfPipeline'

/** A PDF built from the supplied pages and their text. */
function pdfCon(paginas: string[][]): void {
  vi.mocked(getDocument).mockReturnValue({
    promise: Promise.resolve({
      numPages: paginas.length,
      getPage: async (numero: number) => ({
        getTextContent: async () => ({
          items: paginas[numero - 1]?.map((str) => ({
            str,
            // Each item is a line: `pdf.js` marks line endings with `hasEOL`.
            hasEOL: true,
          })) ?? [],
        }),
      }),
    }),
    destroy: vi.fn(),
  } as unknown as ReturnType<typeof getDocument>)
}

const ARCHIVO = new File([new Uint8Array([1])], 'informe.pdf', { type: 'application/pdf' })

describe('extractPdfPages', () => {
  it('stops on a PDF without a text layer and reports the OCR message', async () => {
    pdfCon([[]])

    await expect(extractPdfPages(ARCHIVO)).rejects.toThrow(
      'This document has no selectable text. It needs an OCR that is not available yet.',
    )
  })

  it('does not stop processing for an empty page', async () => {
    // EC-03: one page may be an image; the rest of the document continues.
    pdfCon([['Text from the first page'], []])

    const paginas = await extractPdfPages(ARCHIVO)

    expect(paginas).toHaveLength(2)
    expect(paginas[0]).toContain('Text from the first page')
  })

  it('removes repeated headers and footers from extracted text', async () => {
    pdfCon([
      ['CONFIDENTIAL', 'Chapter one text', 'Page 1 of 3'],
      ['CONFIDENTIAL', 'Chapter two text', 'Page 2 of 3'],
      ['CONFIDENTIAL', 'Chapter three text', 'Page 3 of 3'],
    ])

    const paginas = await extractPdfPages(ARCHIVO)

    expect(paginas[0]).not.toContain('CONFIDENTIAL')
    expect(paginas[0]).not.toContain('Page 1 of 3')
    expect(paginas[0]).toContain('Chapter one text')
  })

  it('joins words split by line wrapping', async () => {
    pdfCon([['Ris-', 'k detected']])

    const paginas = await extractPdfPages(ARCHIVO)

    expect(paginas[0]).toContain('\n')
  })
})
