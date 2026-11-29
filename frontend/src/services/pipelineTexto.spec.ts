import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it } from 'vitest'

import { crearBloques, limpiarTextoPagina, quitarCabecerasYPies } from './pipelineTexto'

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

describe('pipelineTexto', () => {
  it.each(casos)('coincide con el caso dorado: $nombre', (caso) => {
    const paginas = Array.from({ length: caso.total_paginas }, (_, indice) => `Texto pagina ${indice + 1}`)
    const bloques = crearBloques(paginas, caso.paginas_por_bloque, caso.solapamiento)
    expect(bloques.map(({ paginaInicio, paginaFin }) => [paginaInicio, paginaFin])).toEqual(
      caso.rangos,
    )
  })

  it('limpia guiones de silabeo, controles y espacios repetidos', () => {
    expect(limpiarTextoPagina('Ries-\n go\u0000   detectado')).toBe('Riesgo detectado')
  })

  it('resuelve la silueta aunque el texto no traiga saltos de linea', () => {
    // El texto de pdf.js no siempre trae el salto de linea.
    expect(limpiarTextoPagina('Ries- go detectado')).toBe('Riesgo detectado')
  })

  it('quita las cabeceras y los pies que se repiten', () => {
    const paginas = [
      'CONFIDENCIAL\nTexto del capitulo uno\nPagina 1 de 10',
      'CONFIDENCIAL\nTexto del capitulo dos\nPagina 2 de 10',
      'CONFIDENCIAL\nTexto del capitulo tres\nPagina 3 de 10',
    ]

    const limpias = quitarCabecerasYPies(paginas)

    expect(limpias).toEqual([
      'Texto del capitulo uno',
      'Texto del capitulo dos',
      'Texto del capitulo tres',
    ])
  })

  it('no quita una linea que solo aparece una vez', () => {
    const paginas = ['CONFIDENCIAL\nTexto del capitulo uno', 'CONFIDENCIAL\nTexto del capitulo dos']

    expect(quitarCabecerasYPies(paginas)[0]).toBe('Texto del capitulo uno')
  })

  it('falla si todas las paginas carecen de texto', () => {
    expect(() => crearBloques(['  ', '\u0000'], 3, 1)).toThrow(/no tiene texto seleccionable/)
  })

  it('rechaza un solapamiento que impediria avanzar', () => {
    expect(() => crearBloques(['a', 'b'], 1, 1)).toThrow(/solapamiento/)
  })
})
