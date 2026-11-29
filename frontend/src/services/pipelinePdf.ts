import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

import { quitarCabecerasYPies } from './pipelineTexto'

GlobalWorkerOptions.workerSrc = pdfWorker

/**
 * El texto de una pagina, con los saltos de linea que trae.
 *
 * `pdf.js` entrega los items de texto de una linea y marca con `hasEOL`
 * donde acaba esa linea. Sin ese salto, la palabra partida por la silueta
 * ("Ries-" + "go") queda pegada con un espacio y la limpieza no la puede
 * resolver (D7).
 */
function textoDeLaPagina(contenido: { items: readonly unknown[] }): string {
  let texto = ''
  for (const elemento of contenido.items) {
    if (typeof elemento !== 'object' || elemento === null) continue
    const item = elemento as { str?: unknown; hasEOL?: unknown }
    const parte = typeof item.str === 'string' ? item.str : ''
    if (parte !== '') {
      texto += texto === '' ? parte : ` ${parte}`
    }
    if (item.hasEOL === true) {
      texto += '\n'
    }
  }
  return texto
}

/** Extrae texto página a página en el navegador; nunca envía los bytes a la API. */
export async function extraerPaginasPdf(archivo: File): Promise<string[]> {
  const tarea = getDocument({ data: new Uint8Array(await archivo.arrayBuffer()) })
  const documento = await tarea.promise
  try {
    const paginas: string[] = []
    for (let numero = 1; numero <= documento.numPages; numero += 1) {
      const pagina = await documento.getPage(numero)
      const contenido = await pagina.getTextContent()
      paginas.push(textoDeLaPagina(contenido))
    }
    if (!paginas.some((pagina) => pagina.trim())) {
      throw new Error('Este documento no tiene texto seleccionable. Necesita un OCR que todavia no esta disponible.')
    }
    // Las cabeceras y los pies repetidos no son contenido del documento.
    return quitarCabecerasYPies(paginas)
  } finally {
    await tarea.destroy()
  }
}
