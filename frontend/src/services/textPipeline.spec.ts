import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it } from 'vitest'

import { cleanPageText, createTextBlocks, removeRepeatedHeadersAndFooters } from './textPipeline'

type CasoDorado = {
  nombre: string
  total_paginas: number
  paginas_por_bloque: number
  solapamiento: number
  rangos: number[][]
}

const casos = JSON.parse(
  readFileSync(resolve(process.cwd(), '../shared/chunking-casos.json'), 'utf8'),
) as CasoDorado[]

describe('textPipeline', () => {
  it.each(casos)('coincide con el caso dorado: $nombre', (caso) => {
    const paginas = Array.from({ length: caso.total_paginas }, (_, indice) => `Texto pagina ${indice + 1}`)
    const blocks = createTextBlocks(paginas, caso.paginas_por_bloque, caso.solapamiento)
    expect(blocks.map(({ paginaInicio, paginaFin }) => [paginaInicio, paginaFin])).toEqual(
      caso.rangos,
    )
  })

  it('removes hyphenation, control characters, and repeated whitespace', () => {
    expect(cleanPageText('Ries-\n go\u0000   detectado')).toBe('Riesgo detectado')
  })

  it('detects the outline when text contains no line breaks', () => {
    // PDF.js does not always include the line break.
    expect(cleanPageText('Ries- go detectado')).toBe('Riesgo detectado')
  })

  it('removes repeated headers and footers', () => {
    const paginas = [
      'CONFIDENCIAL\nTexto del capitulo uno\nPagina 1 de 10',
      'CONFIDENCIAL\nTexto del capitulo dos\nPagina 2 de 10',
      'CONFIDENCIAL\nTexto del capitulo tres\nPagina 3 de 10',
    ]

    const cleanedPages = removeRepeatedHeadersAndFooters(paginas)

    expect(cleanedPages).toEqual([
      'Texto del capitulo uno',
      'Texto del capitulo dos',
      'Texto del capitulo tres',
    ])
  })

  it('keeps a line that appears only once', () => {
    const paginas = ['CONFIDENCIAL\nTexto del capitulo uno', 'CONFIDENCIAL\nTexto del capitulo dos']

    expect(removeRepeatedHeadersAndFooters(paginas)[0]).toBe('Texto del capitulo uno')
  })

  it('fails when every page has no text', () => {
    expect(() => createTextBlocks(['  ', '\u0000'], 3, 1)).toThrow(/has no selectable text/)
  })

  it('rejects an overlap that would prevent progress', () => {
    expect(() => createTextBlocks(['a', 'b'], 1, 1)).toThrow(/overlap/)
  })
})
