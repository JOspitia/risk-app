import { describe, expect, it } from 'vitest'

import {
  clasificarError,
  interpretarProgreso,
} from '@/services/motorNavegador'

describe('helpers del motor del navegador', () => {
  it('interpreta bytes y tiempo restante del reporte de WebLLM', () => {
    expect(
      interpretarProgreso(
        {
          progress: 43,
          timeElapsed: 120,
          text: '950 MB fetched',
        },
        2200 * 1024 * 1024,
      ),
    ).toEqual({
      porcentaje: 43,
      bytesDescargados: 950 * 1024 * 1024,
      bytesTotales: 2200 * 1024 * 1024,
      segundosRestantes: 159,
    })
  })

  it('clasifica errores de cuota con los espacios requeridos y disponibles', () => {
    const error = clasificarError(new Error('Quota exceeded'), false, 2200 * 1024 * 1024, 512)

    expect(error.codigo).toBe('sin_espacio')
    expect(error.message).toContain('hacen falta 2.2 GB')
    expect(error.message).toContain('512 MB disponibles')
  })

  it('reconoce un fallo de carga de un modelo que ya estaba en cache', () => {
    expect(clasificarError(new Error('worker failed'), true, 10).codigo).toBe(
      'cache_invalida',
    )
  })
})
