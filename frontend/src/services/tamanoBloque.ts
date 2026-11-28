/**
 * El tamano de bloque derivado.
 *
 * **El tamano de bloque no se escribe: se calcula.** Sale de la ventana de
 * contexto del modelo, segun la formula de `SKILL.md` 10.2.3:
 *
 * ```
 * paginas_por_bloque = floor((ventana_contexto - tokens_reservados) / tokens_por_pagina)
 * ```
 *
 * La formula vive en el backend (`domain/services/configuracion_motor.py`), que
 * es quien **calcula y guarda** el valor (CA-02). Aqui esta la misma formula
 * para que la pantalla muestre el resultado **en el momento** de cambiar el
 * modelo, sin esperar a guardar (HU-04, 7.2). Las dos copias tienen que
 * seguir con los mismos numeros: si divergen, la pantalla muestra una cosa y
 * la base guarda otra.
 */

/** Los tokens que se reservan para la instruccion, el esquema y la salida. */
export const TOKENS_RESERVADOS = 1200

/** Los tokens que se estiman por pagina. */
export const TOKENS_POR_PAGINA = 900

/**
 * Las paginas por bloque que caben en una ventana de contexto.
 *
 * Con 4096 de ventana: **3 paginas por bloque**.
 */
export function paginasPorBloque(ventanaContexto: number): number {
  const utiles = ventanaContexto - TOKENS_RESERVADOS
  if (utiles <= 0) {
    return 1
  }
  return Math.max(1, Math.floor(utiles / TOKENS_POR_PAGINA))
}

/**
 * El motivo por el que el bloque sale como sale.
 *
 * La persona no ve solo el numero: ve de donde sale. Un bloque de 10 paginas
 * en un modelo de 4K no cabe, y el sintoma de eso no es "el bloque es
 * grande": es que el modelo devuelve basura (HU-04, seccion 1).
 */
export function motivoDelTamano(ventanaContexto: number): string {
  const utiles = ventanaContexto - TOKENS_RESERVADOS
  return (
    `${ventanaContexto} tokens de ventana menos ${TOKENS_RESERVADOS} reservados ` +
    `son ${utiles} tokens utiles, y a ${TOKENS_POR_PAGINA} por pagina salen ` +
    `${paginasPorBloque(ventanaContexto)} paginas por bloque.`
  )
}
