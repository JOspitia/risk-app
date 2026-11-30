const ETIQUETAS_CONFIANZA: Record<string, string> = {
  alta: 'High',
  high: 'High',
  media: 'Medium',
  medium: 'Medium',
  baja: 'Low',
  low: 'Low',
}

/** Traduce el valor del contrato a la etiqueta visible en inglés. */
export function etiquetaConfianza(confianza: string): string {
  return ETIQUETAS_CONFIANZA[confianza.toLocaleLowerCase()] ?? confianza
}
