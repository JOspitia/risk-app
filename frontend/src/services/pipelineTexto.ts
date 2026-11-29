/** Operaciones puras del ETL para que Python y TypeScript compartan casos dorados. */

export type BloqueTexto = {
  indice: number
  paginaInicio: number
  paginaFin: number
  texto: string
}

/**
 * Cuantas lineas de cada pagina se consideran cabecera o pie.
 *
 * Solo se miran las dos primeras y las dos ultimas: una linea repetida en
 * medio del cuerpo es contenido, no un encabezado.
 */
const LINEAS_DE_CABECERA_Y_PIE = 2

/**
 * Normaliza controles y espacios sin conservar texto en logs o telemetria.
 *
 * El guion de silueta se quita **con o sin salto de linea**: "Ries-\ngo" y
 * "Ries- go" son la misma palabra partida, y el texto que entrega `pdf.js`
 * no siempre trae el salto (D7).
 */
export function limpiarTextoPagina(texto: string): string {
  return texto
    // eslint-disable-next-line no-control-regex -- se eliminan controles propios de texto extraido.
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, ' ')
    .replace(/-\s*(?=\p{Ll})/gu, '')
    .replace(/[\t\f\v ]+/g, ' ')
    .replace(/\s*\n\s*/g, ' ')
    .trim()
}

/**
 * La clave con la que se comparan dos lineas para saber si son la misma.
 *
 * Los numeros se vuelven `#`: "Pagina 12 de 100" y "Pagina 13 de 100" son
 * la misma linea de pie con otro numero.
 */
function claveDeLinea(linea: string): string {
  return linea.replace(/\d+/g, '#')
}

/**
 * Quita las cabeceras y los pies que se repiten.
 *
 * "CONFIDENCIAL" y "Pagina 12 de 100" no son contenido: son la marca del
 * papel. Si se dejan en el texto, el modelo los lee como si fueran parte del
 * documento (HU-07, 7.1 paso 3).
 *
 * Solo se quitan las lineas de la cabecera y del pie (las dos primeras y las
 * dos ultimas de cada pagina) y solo si se repiten en la mayoria de las
 * paginas: un texto que aparece dos veces en un documento corto es contenido,
 * no un encabezado.
 */
export function quitarCabecerasYPies(paginas: readonly string[]): string[] {
  const lineasPorPagina = paginas.map((pagina) =>
    pagina
      .split('\n')
      .map((linea) => linea.trim())
      .filter((linea) => linea !== ''),
  )

  const conteo = new Map<string, number>()
  for (const lineas of lineasPorPagina) {
    const candidatas = new Set<string>([
      ...lineas.slice(0, LINEAS_DE_CABECERA_Y_PIE),
      ...lineas.slice(-LINEAS_DE_CABECERA_Y_PIE),
    ])
    for (const linea of candidatas) {
      const clave = claveDeLinea(linea)
      conteo.set(clave, (conteo.get(clave) ?? 0) + 1)
    }
  }

  // Con una sola pagina no hay repeticion posible: nada se quita.
  const minimo = Math.max(2, Math.ceil(lineasPorPagina.length / 2))
  const repetidas = new Set(
    [...conteo.entries()]
      .filter(([, veces]) => veces >= minimo)
      .map(([clave]) => clave),
  )
  if (repetidas.size === 0) {
    return [...paginas]
  }

  return lineasPorPagina.map((lineas) =>
    lineas.filter((linea) => !repetidas.has(claveDeLinea(linea))).join('\n'),
  )
}

/** Genera rangos inclusivos 1-based; overlap no puede crear un bucle. */
export function crearBloques(
  paginas: readonly string[],
  paginasPorBloque: number,
  solapamiento: number,
): BloqueTexto[] {
  if (paginas.length < 1) throw new Error('El documento debe tener al menos una pagina.')
  if (!Number.isInteger(paginasPorBloque) || paginasPorBloque < 1) {
    throw new Error('El tamano del bloque debe ser positivo.')
  }
  if (!Number.isInteger(solapamiento) || solapamiento < 0 || solapamiento >= paginasPorBloque) {
    throw new Error('El solapamiento debe ser menor que el tamano del bloque.')
  }

  const limpias = paginas.map(limpiarTextoPagina)
  if (!limpias.some((pagina) => pagina.length > 0)) {
    throw new Error('Este documento no tiene texto seleccionable. Necesita un OCR que todavia no esta disponible.')
  }

  const bloques: BloqueTexto[] = []
  let inicio = 0
  while (inicio < limpias.length) {
    const fin = Math.min(inicio + paginasPorBloque, limpias.length)
    bloques.push({
      indice: bloques.length,
      paginaInicio: inicio + 1,
      paginaFin: fin,
      texto: limpias.slice(inicio, fin).filter(Boolean).join('\n'),
    })
    if (fin === limpias.length) break
    inicio = fin - solapamiento
  }
  return bloques
}
