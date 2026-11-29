import { describe, expect, it } from 'vitest'

import {
  MOTIVOS_REANALISIS,
  evaluarReanalisis,
  leerComparacion,
  textoDelMotivo,
} from '@/services/reanalisis'

/**
 * El reanálisis del documento (HU-10).
 *
 * Aquí se comprueba lo que decide el frontend: el texto de cada motivo y la
 * lectura de la comparación que devuelve la API. La comparación la calcula el
 * servidor (ADR-49); el frontend no la inventa ni la reescribe.
 */
describe('reanalisis', () => {
  it('traduce cada motivo de la API al texto que se muestra en pantalla', () => {
    expect(textoDelMotivo('documento_no_archivado')).toBe(
      'Este documento no está archivado: hay que volver a subir el archivo para reanalizarlo.',
    )
    expect(textoDelMotivo('documento_en_proceso')).toBe(
      'El documento se está analizando ahora mismo: espera a que termine.',
    )
    expect(textoDelMotivo('sin_plantilla_activa')).toBe(
      'La organización no tiene una plantilla activa: no hay contra qué reanalizar.',
    )
    expect(textoDelMotivo('documento_sin_analisis')).toBe(
      'Este documento no tiene un análisis anterior que reanalizar.',
    )
    expect(textoDelMotivo('plantilla_sin_cambio')).toBe(
      'La plantilla no cambió desde el análisis anterior: no hay nada que actualizar.',
    )
  })

  it('un motivo sin texto no inventa uno y un código desconocido no se muestra crudo', () => {
    expect(textoDelMotivo(null)).toBeNull()
    expect(textoDelMotivo('   ')).toBeNull()
    expect(textoDelMotivo('motivo_inventado')).toBe(
      'No se puede reanalizar este documento ahora mismo.',
    )
    // Un motivo que llega como texto se muestra tal cual.
    expect(textoDelMotivo('El documento está ocupado.')).toBe('El documento está ocupado.')
  })

  it('decide que se puede reanálisis cuando la API lo dice', () => {
    const estado = evaluarReanalisis({ se_puede_reanalizar: true, motivo: null })
    expect(estado.sePuede).toBe(true)
    expect(estado.mensaje).toBeNull()
  })

  it('decide que no se puede y entrega el motivo en español', () => {
    const estado = evaluarReanalisis({
      se_puede_reanalizar: false,
      motivo: 'plantilla_sin_cambio',
    })
    expect(estado.sePuede).toBe(false)
    expect(estado.mensaje).toBe(MOTIVOS_REANALISIS['plantilla_sin_cambio'])
  })

  it('sin motivo no se reanálisis y se dice con un texto generico', () => {
    const estado = evaluarReanalisis({ se_puede_reanalizar: false, motivo: null })
    expect(estado.sePuede).toBe(false)
    expect(estado.mensaje).toBe('No se puede reanalizar este documento ahora mismo.')
  })

  it('lee la comparación con el análisis anterior tal como la devuelve la API', () => {
    const comparacion = leerComparacion({
      documento_id: 'd0c00000-0000-0000-0000-000000000000',
      comparacion: {
        campos_detectados_anterior: 5,
        campos_detectados_actual: 3,
        campos_perdidos: 2,
        persisten: [{ clave: 'r-a', titulo: 'Riesgo A', datos_cambiaron: false }],
        nuevos: [{ clave: 'r-c', titulo: 'Riesgo C', datos_cambiaron: false }],
        desaparecidos: [{ clave: 'r-d', titulo: 'Riesgo D', datos_cambiaron: false }],
        aviso: 'El reanálisis detectó 2 campos menos que el análisis anterior.',
        advertencia_plantilla: 'Las plantillas son distintas.',
      },
    })

    expect(comparacion).toEqual({
      campos_detectados_anterior: 5,
      campos_detectados_actual: 3,
      campos_perdidos: 2,
      persisten: [{ clave: 'r-a', titulo: 'Riesgo A', datos_cambiaron: false }],
      nuevos: [{ clave: 'r-c', titulo: 'Riesgo C', datos_cambiaron: false }],
      desaparecidos: [{ clave: 'r-d', titulo: 'Riesgo D', datos_cambiaron: false }],
      aviso: 'El reanálisis detectó 2 campos menos que el análisis anterior.',
      advertencia_plantilla: 'Las plantillas son distintas.',
    })
  })

  it('sin comparación no se muestra nada', () => {
    expect(leerComparacion({ documento_id: 'd0c00000-0000-0000-0000-000000000000' })).toBeNull()
    expect(leerComparacion({ comparacion: null })).toBeNull()
    expect(leerComparacion(null)).toBeNull()
  })

  it('una comparación incompleta se lee con los valores que faltan en cero', () => {
    const comparacion = leerComparacion({ comparacion: { campos_detectados_actual: 3 } })
    expect(comparacion).toEqual({
      campos_detectados_anterior: 0,
      campos_detectados_actual: 3,
      campos_perdidos: 0,
      persisten: [],
      nuevos: [],
      desaparecidos: [],
      aviso: null,
      advertencia_plantilla: null,
    })
  })
})
