const CLAVE_COLA = 'riskapp.cola-analisis'

/** La cola local guarda identificadores; nunca archivos ni texto extraído. */
export function documentosEnCola(): string[] {
  try {
    const valor: unknown = JSON.parse(localStorage.getItem(CLAVE_COLA) ?? '[]')
    if (!Array.isArray(valor) || !valor.every((id) => typeof id === 'string')) return []
    return valor
  } catch {
    return []
  }
}

/** Añade al final y conserva el orden de llegada, sin duplicar documentos. */
export function encolarDocumento(documentoId: string): string[] {
  const cola = documentosEnCola()
  if (!cola.includes(documentoId)) cola.push(documentoId)
  localStorage.setItem(CLAVE_COLA, JSON.stringify(cola))
  return cola
}

/** Quita únicamente la cabeza completada y devuelve el siguiente documento. */
export function completarDocumentoEnCola(documentoId: string): string | null {
  const cola = documentosEnCola()
  if (cola[0] !== documentoId) return cola[0] ?? null
  cola.shift()
  localStorage.setItem(CLAVE_COLA, JSON.stringify(cola))
  return cola[0] ?? null
}

export function siguienteDocumentoEnCola(): string | null {
  return documentosEnCola()[0] ?? null
}
