import { describe, expect, it, vi } from 'vitest'

/**
 * La extraccion del texto del PDF (HU-07).
 *
 * Aqui se comprueba lo que decide el ETL: que un PDF sin capa de texto se
 * detenga con el mensaje del OCR (SP-01, CA-01), que una pagina vacia no
 * detenga el documento (EC-03), y que las cabeceras y los pies repetidos no
 * se cuelen en el texto (D7).
 *
 * `pdf.js` va de mentira: lo que se prueba es la decision de la pantalla, no
 * el lector de PDF.
 */
vi.mock('pdfjs-dist', () => ({
  getDocument: vi.fn(),
  GlobalWorkerOptions: { workerSrc: '' },
}))
vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/pdf.worker.js' }))

import { getDocument } from 'pdfjs-dist'

import { extraerPaginasPdf } from './pipelinePdf'

/** Un PDF con las paginas que se le pasan, cada una con su texto. */
function pdfCon(paginas: string[][]): void {
  vi.mocked(getDocument).mockReturnValue({
    promise: Promise.resolve({
      numPages: paginas.length,
      getPage: async (numero: number) => ({
        getTextContent: async () => ({
          items: paginas[numero - 1]?.map((str) => ({
            str,
            // Cada item es una linea: `pdf.js` marca el fin de linea con `hasEOL`.
            hasEOL: true,
          })) ?? [],
        }),
      }),
    }),
    destroy: vi.fn(),
  } as unknown as ReturnType<typeof getDocument>)
}

const ARCHIVO = new File([new Uint8Array([1])], 'informe.pdf', { type: 'application/pdf' })

describe('extraerPaginasPdf', () => {
  it('un PDF sin capa de texto se detiene con el mensaje del OCR', async () => {
    pdfCon([[]])

    await expect(extraerPaginasPdf(ARCHIVO)).rejects.toThrow(
      'Este documento no tiene texto seleccionable. Necesita un OCR que todavia no esta disponible.',
    )
  })

  it('una pagina vacia no detiene el documento', async () => {
    // EC-03: una pagina puede ser una imagen; el resto del documento sigue.
    pdfCon([['Texto de la primera pagina'], []])

    const paginas = await extraerPaginasPdf(ARCHIVO)

    expect(paginas).toHaveLength(2)
    expect(paginas[0]).toContain('Texto de la primera pagina')
  })

  it('las cabeceras y los pies repetidos no se cuelan en el texto', async () => {
    pdfCon([
      ['CONFIDENCIAL', 'Texto del capitulo uno', 'Pagina 1 de 3'],
      ['CONFIDENCIAL', 'Texto del capitulo dos', 'Pagina 2 de 3'],
      ['CONFIDENCIAL', 'Texto del capitulo tres', 'Pagina 3 de 3'],
    ])

    const paginas = await extraerPaginasPdf(ARCHIVO)

    expect(paginas[0]).not.toContain('CONFIDENCIAL')
    expect(paginas[0]).not.toContain('Pagina 1 de 3')
    expect(paginas[0]).toContain('Texto del capitulo uno')
  })

  it('la palabra partida por la silueta conserva el salto de linea', async () => {
    pdfCon([['Ries-', 'go detectado']])

    const paginas = await extraerPaginasPdf(ARCHIVO)

    expect(paginas[0]).toContain('\n')
  })
})
