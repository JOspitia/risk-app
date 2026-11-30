import { descargarArchivo, errorDeLaRespuesta } from '@/api/cliente'

export type TipoInformeRiesgos = 'general' | 'detallado'
export type FormatoInformeRiesgos = 'xlsx' | 'json' | 'csv'

export async function descargarInformeRiesgos(
  tipo: TipoInformeRiesgos,
  formato: FormatoInformeRiesgos,
): Promise<void> {
  const ruta = `/api/v1/riesgos/reportes?tipo=${tipo}&formato=${formato}`
  const respuesta = await descargarArchivo(ruta)
  if (!respuesta.ok) {
    let cuerpo: unknown
    try {
      cuerpo = await respuesta.json()
    } catch {
      cuerpo = null
    }
    throw errorDeLaRespuesta(cuerpo, respuesta.status)
  }
  const archivo = await respuesta.blob()
  const url = URL.createObjectURL(archivo)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = `vulnerability-report-${tipo}.${formato}`
  enlace.click()
  URL.revokeObjectURL(url)
}
