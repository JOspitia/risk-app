import { describe, expect, it, vi } from 'vitest'

import {
  analizarPaginas,
  calcularTokensDisponiblesEntradaMap,
  calcularTokensDisponiblesSalidaMap,
  contarBloquesDeInferencia,
  ErrorTiempoAgotado,
  TIMEOUT_TOTAL_MS,
  type MotorAnalisis,
  type PlantillaAnalisis,
} from './pipelineAnalisis'

const plantilla: PlantillaAnalisis = {
  plantillaId: 'plantilla-1',
  version: 1,
  instruccion: 'Extrae los riesgos sin inventar datos.',
  esquema: { type: 'object', properties: { categoria: { type: ['string', 'null'] } } },
}

function respuestaMap(titulo = 'Riesgo', pagina = 1) {
  return {
    resumen: 'Resumen del bloque.',
    riesgos: [{
      clave: 'r-1', titulo, descripcion: 'Hallazgo verificable.',
      datos: { categoria: 'operativo' },
      evidencia: { paginas: [pagina], cita: 'Texto de evidencia.' },
      confianza: 'alta',
    }],
  }
}

function opciones(motor: MotorAnalisis) {
  return {
    plantilla,
    paginasPorBloque: 2,
    solapamiento: 1,
    temperatura: 0.1,
    tokensDisponiblesEntrada: 1000,
    ventanaContexto: 4096,
    motor,
  }
}

describe('presupuesto de salida y tope de riesgos', () => {
  it('el schema limita los riesgos por bloque', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn().mockResolvedValue(respuestaMap()),
    }
    await analizarPaginas(['pagina uno'], { ...opciones(motor) })
    const esquema = vi.mocked(motor.generarJson).mock.calls[0]?.[1] as {
      properties: { riesgos: { maxItems?: number } }
    }
    expect(esquema.properties.riesgos.maxItems).toBe(5)
  })

  it('el prompt pide como maximo cinco riesgos por bloque', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn().mockResolvedValue(respuestaMap()),
    }
    await analizarPaginas(['pagina uno'], { ...opciones(motor) })
    const mensajes = vi.mocked(motor.generarJson).mock.calls[0]?.[0] ?? []
    const contenido = mensajes.map((mensaje) => mensaje.content).join('\n')
    expect(contenido).toContain('como maximo 5 riesgos')
  })

  it('un bloque pequeno deja mas tokens de salida que uno largo', () => {
    const pequeno = calcularTokensDisponiblesSalidaMap(4096, plantilla, 'texto corto')
    const largo = calcularTokensDisponiblesSalidaMap(
      4096,
      plantilla,
      'palabra '.repeat(400),
    )
    expect(pequeno).toBeGreaterThan(largo)
    expect(largo).toBeGreaterThanOrEqual(600)
  })

  it('el presupuesto de salida no hace caber mas de lo que entra en la ventana', () => {
    const ventana = 4096
    const texto = 'palabra '.repeat(300)
    const salida = calcularTokensDisponiblesSalidaMap(ventana, plantilla, texto)
    const tokensBloque = Math.ceil(texto.length / 3.5)
    expect(tokensBloque + salida).toBeLessThan(ventana)
  })
})

describe('analizarPaginas', () => {
  it('reserva espacio para prompt y salida estructurada del Map', () => {
    const presupuesto = calcularTokensDisponiblesEntradaMap(4096, plantilla)

    expect(presupuesto).toBeGreaterThan(0)
    expect(presupuesto).toBeLessThan(4096 - 1536 - 128)
    expect(presupuesto).toBeGreaterThan(1000)
  })

  it('no multiplica inferencias por una reserva de salida que deje casi cero entrada', () => {
    const presupuesto = calcularTokensDisponiblesEntradaMap(4096, plantilla)

    expect(contarBloquesDeInferencia(['texto de pagina '.repeat(50)], 3, 1, presupuesto)).toBe(1)
  })

  it('rechaza una plantilla cuyo prompt no deja presupuesto de entrada en la ventana', () => {
    const plantillaGrande = {
      ...plantilla,
      esquema: { type: 'object', description: 'x'.repeat(15_000) },
    }

    expect(() => calcularTokensDisponiblesEntradaMap(4096, plantillaGrande))
      .toThrow('no caben en la ventana del modelo')
  })

  it('analiza bloques en orden, reduce y reporta progreso', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockResolvedValueOnce(respuestaMap('Riesgo A'))
        .mockResolvedValueOnce(respuestaMap('Riesgo B', 2))
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }
    const alProgresar = vi.fn()

    const resultado = await analizarPaginas(['pagina uno', 'pagina dos', 'pagina tres'], {
      ...opciones(motor), alProgresar,
    })

    expect(resultado.plantillaId).toBe('plantilla-1')
    expect(resultado.resumenEjecutivo).toBe('Resumen ejecutivo.')
    expect(resultado.bloques.map(({ paginaInicio, paginaFin }) => [paginaInicio, paginaFin]))
      .toEqual([[1, 2], [2, 3]])
    expect(alProgresar).toHaveBeenCalledWith(expect.objectContaining({ etapa: 'bloque', completados: 2, total: 2 }))
    expect(vi.mocked(motor.generarJson).mock.calls[0]?.[3]).toBeGreaterThan(1536)
  })

  it('subdivide bloques demasiado largos por pagina antes de inferir', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockResolvedValueOnce(respuestaMap('Hallazgo pagina uno', 1))
        .mockResolvedValueOnce(respuestaMap('Hallazgo pagina dos', 2))
        .mockResolvedValueOnce(respuestaMap('Hallazgo pagina tres', 3))
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }
    const alProgresar = vi.fn()
    const paginas = ['a'.repeat(60), 'b'.repeat(60), 'c'.repeat(60)]

    const resultado = await analizarPaginas(paginas, {
      ...opciones(motor),
      paginasPorBloque: 3,
      solapamiento: 1,
      tokensDisponiblesEntrada: 20,
      alProgresar,
    })

    // Tres inferencias internas, pero la forma persistida conserva el unico
    // bloque configurado por la HU y sus paginas originales.
    expect(motor.generarJson).toHaveBeenCalledTimes(4)
    expect(resultado.bloques).toHaveLength(1)
    expect(resultado.bloques[0]).toMatchObject({ paginaInicio: 1, paginaFin: 3 })
    expect(resultado.bloques[0]?.riesgos).toHaveLength(1)
    expect(resultado.bloques[0]?.riesgos[0]?.evidencia.paginas).toEqual([1, 2, 3])
    expect(alProgresar).toHaveBeenCalledWith(expect.objectContaining({ etapa: 'bloque', total: 3 }))
  })

  it('tambien subdivide una pagina individual que excede el presupuesto de entrada', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockResolvedValueOnce(respuestaMap('Parte uno', 1))
        .mockResolvedValueOnce(respuestaMap('Parte dos', 1))
        .mockResolvedValueOnce(respuestaMap('Parte tres', 1))
        .mockResolvedValueOnce(respuestaMap('Parte cuatro', 1))
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }
    const pagina = 'palabra '.repeat(30)

    await analizarPaginas([pagina], {
      ...opciones(motor),
      tokensDisponiblesEntrada: 20,
    })

    const llamadasMap = vi.mocked(motor.generarJson).mock.calls.slice(0, 4)
    expect(llamadasMap).toHaveLength(4)
    expect(llamadasMap.every(([mensajes]) => mensajes[1]?.content.includes('paginas entre 1 y 1')))
      .toBe(true)
    expect(llamadasMap.every(([mensajes]) => {
      const texto = mensajes[1]?.content.match(/<documento>\n([\s\S]*?)\n<\/documento>/)?.[1] ?? ''
      return texto.length <= 70
    })).toBe(true)
  })

  it('subdivide y reintenta un bloque cuando la respuesta JSON se trunca por el limite de salida', async () => {
    const izquierdo = respuestaMap('Hallazgo izquierdo', 1)
    izquierdo.riesgos[0]!.clave = 'riesgo-izquierdo'
    const derecho = respuestaMap('Hallazgo derecho', 1)
    derecho.riesgos[0]!.clave = 'riesgo-derecho'
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockRejectedValueOnce(new Error(
          'JSON invalido (finish_reason=length; tokens_salida=3380/3584; caracteres=19092).',
        ))
        .mockResolvedValueOnce(izquierdo)
        .mockResolvedValueOnce(derecho)
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }
    const texto = 'fragmento '.repeat(30)

    const resultado = await analizarPaginas([texto], {
      ...opciones(motor),
      tokensDisponiblesEntrada: 1000,
    })

    expect(motor.generarJson).toHaveBeenCalledTimes(4)
    expect(resultado.bloques[0]?.riesgos).toHaveLength(2)
    const entradasMap = vi.mocked(motor.generarJson).mock.calls.slice(0, 3)
      .map(([mensajes]) => mensajes[1]?.content.match(/<documento>\n([\s\S]*?)\n<\/documento>/)?.[1] ?? '')
    expect(entradasMap[1]?.length).toBeLessThan(entradasMap[0]?.length ?? 0)
    expect(entradasMap[2]?.length).toBeLessThan(entradasMap[0]?.length ?? 0)
  })

  it('reintenta una salida map invalida hasta dos veces y conserva el error en el prompt', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockResolvedValueOnce({ salida: 'invalida' })
        .mockResolvedValueOnce(respuestaMap())
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }

    await expect(analizarPaginas(['pagina uno'], opciones(motor))).resolves.toMatchObject({
      resumenEjecutivo: 'Resumen ejecutivo.',
    })
    expect(motor.generarJson).toHaveBeenCalledTimes(3)
    expect(vi.mocked(motor.generarJson).mock.calls[1]?.[0][1]?.content)
      .toContain('Corrige estos errores de validacion')
  })

  it('falla de forma acotada si el modelo no produce una salida valida', async () => {
    const motor: MotorAnalisis = { generarJson: vi.fn().mockResolvedValue({ salida: 'invalida' }) }

    await expect(analizarPaginas(['pagina uno'], opciones(motor)))
      .rejects.toThrow('no produjo una respuesta valida tras 2 reintentos')
    expect(motor.generarJson).toHaveBeenCalledTimes(3)
  })

  it('describe rechazos no estandar sin revelar su mensaje o contenido', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn().mockRejectedValue({ message: 'texto privado del documento', code: 'ENGINE_ERROR' }),
    }

    const resultado = await analizarPaginas(['pagina uno'], opciones(motor)).catch((error: unknown) => error)

    expect(resultado).toBeInstanceOf(Error)
    expect((resultado as Error).message).toContain('Rechazo no estandar')
    expect((resultado as Error).message).toContain('campos: code, message')
    expect((resultado as Error).message).not.toContain('texto privado del documento')
  })

  it('clasifica un rechazo WebLLM por exceso de ventana usando solo contadores', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn().mockRejectedValue(
        'ContextWindowSizeExceededError: Prompt tokens exceed context window size: number of prompt tokens: 4200; context window size: 4096',
      ),
    }

    const resultado = await analizarPaginas(['pagina uno'], opciones(motor)).catch((error: unknown) => error)

    expect((resultado as Error).message).toContain('Ventana de contexto excedida')
    expect((resultado as Error).message).toContain('4200')
    expect((resultado as Error).message).toContain('4096')
    expect((resultado as Error).message).not.toContain('Prompt tokens exceed')
  })

  it('clasifica una cadena de WebLLM sin exponer el mensaje original', async () => {
    const motor: MotorAnalisis = {
      generarJson: vi.fn().mockRejectedValue(
        'Error: Failed to initialize grammar matcher for private document payload',
      ),
    }

    const resultado = await analizarPaginas(['pagina uno'], opciones(motor)).catch((error: unknown) => error)

    expect((resultado as Error).message).toContain('clase: Error')
    expect((resultado as Error).message).toContain('categoria: salida estructurada')
    expect((resultado as Error).message).not.toContain('private document payload')
  })

  it('fusiona un riesgo repetido en bloques y une sus paginas de evidencia', async () => {
    const repetido = (pagina: number) => ({
      ...respuestaMap(),
      riesgos: [{ ...respuestaMap().riesgos[0], evidencia: { paginas: [pagina], cita: 'Cita.' } }],
    })
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockResolvedValueOnce(repetido(1))
        .mockResolvedValueOnce(repetido(2))
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }

    const resultado = await analizarPaginas(['pagina uno', 'pagina dos', 'pagina tres'], opciones(motor))

    expect(resultado.riesgos).toHaveLength(1)
    expect(resultado.riesgos[0]?.evidencia.paginas).toEqual([1, 2])
  })

  it('funde por clave los riesgos repetidos aunque cambien de titulo', async () => {
    // D1: la identidad es la clave, no el titulo. Con dos titulos distintos
    // y la misma clave, quedan dos riesgos con la misma clave y el backend
    // rechaza el analisis entero.
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockResolvedValueOnce(respuestaMap('Credenciales en texto plano', 1))
        .mockResolvedValueOnce(respuestaMap('Credenciales sin cifrar', 2))
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }

    const resultado = await analizarPaginas(['pagina uno', 'pagina dos', 'pagina tres'], opciones(motor))

    expect(resultado.riesgos).toHaveLength(1)
    expect(resultado.riesgos[0]?.titulo).toBe('Credenciales en texto plano')
    expect(resultado.riesgos[0]?.evidencia.paginas).toEqual([1, 2])
  })

  it('el reduce de dos niveles reporta un progreso que nunca retrocede', async () => {
    // Los resumenes del primer nivel no caben en la ventana, y los del
    // segundo tampoco: el reduce tiene que bajar dos niveles.
    let llamada = 0
    const motor: MotorAnalisis = {
      generarJson: vi.fn(async () => {
        llamada += 1
        if (llamada <= 3) return { resumen: 'x'.repeat(3000), riesgos: [] }
        if (llamada <= 5) return { resumen: 'x'.repeat(5000) }
        if (llamada <= 7) return { resumen: 'corto' }
        return { resumen: 'Resumen ejecutivo.' }
      }),
    }
    const alProgresar = vi.fn()

    await analizarPaginas(['a', 'b', 'c', 'd'], {
      ...opciones(motor),
      paginasPorBloque: 2,
      solapamiento: 1,
      alProgresar,
    })

    const eventos = alProgresar.mock.calls
      .map(([evento]) => evento as { etapa: string; completados: number; total: number })
      .filter((evento) => evento.etapa === 'reduce')
    expect(eventos.length).toBeGreaterThan(0)
    // El total no cambia entre niveles: por eso el progreso no retrocede.
    expect(new Set(eventos.map((evento) => evento.total)).size).toBe(1)
    let anterior = 0
    for (const evento of eventos) {
      expect(evento.completados).toBeGreaterThanOrEqual(anterior)
      expect(evento.completados).toBeLessThanOrEqual(evento.total)
      anterior = evento.completados
    }
  })

  it('un motor que se queda sin tiempo no se reintenta y el error lo dice', async () => {
    // SP-04: el motor ya esta cerrado, reintentar contra el no puede funcionar.
    const motor: MotorAnalisis = {
      generarJson: vi.fn().mockRejectedValue(
        new ErrorTiempoAgotado('El bloque supero el limite de 2 minutos y se cancelo.'),
      ),
    }

    await expect(analizarPaginas(['pagina uno'], opciones(motor))).rejects.toThrow(/limite de 2 minutos/)
    expect(motor.generarJson).toHaveBeenCalledTimes(1)
  })

  it('los datos que no cumplen la plantilla hacen fallar el bloque y se reintentan', async () => {
    // D10: si los datos no se validan aqui, el backend rechaza el analisis
    // entero al final.
    const plantillaEstricta: PlantillaAnalisis = {
      ...plantilla,
      esquema: {
        type: 'object',
        properties: { categoria: { type: 'string' } },
        required: ['categoria'],
      },
    }
    const riesgo = respuestaMap().riesgos[0]
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockResolvedValueOnce({ resumen: 'x', riesgos: [{ ...riesgo, datos: { categoria: 42 } }] })
        .mockResolvedValueOnce(respuestaMap())
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }

    const resultado = await analizarPaginas(['pagina uno'], {
      ...opciones(motor),
      plantilla: plantillaEstricta,
    })

    expect(motor.generarJson).toHaveBeenCalledTimes(3)
    expect(vi.mocked(motor.generarJson).mock.calls[1]?.[0][1]?.content).toContain('no cumple el esquema')
    expect(resultado.riesgos).toHaveLength(1)
  })

  it('una cita fuera del bloque hace fallar el bloque y se reintenta', async () => {
    // D11: la cita fuera del rango no es un hallazgo, es una salida mala.
    const motor: MotorAnalisis = {
      generarJson: vi.fn()
        .mockResolvedValueOnce(respuestaMap('Riesgo', 9))
        .mockResolvedValueOnce(respuestaMap('Riesgo', 1))
        .mockResolvedValueOnce({ resumen: 'Resumen ejecutivo.' }),
    }

    await analizarPaginas(['pagina uno', 'pagina dos'], opciones(motor))

    expect(motor.generarJson).toHaveBeenCalledTimes(3)
  })

  it('dos riesgos con la misma clave en un bloque se detectan antes de enviar', async () => {
    // SP-11: el error final lleva el detalle de la validacion.
    const riesgo = respuestaMap().riesgos[0]
    const motor: MotorAnalisis = {
      generarJson: vi.fn().mockResolvedValue({ resumen: 'x', riesgos: [riesgo, { ...riesgo }] }),
    }

    await expect(analizarPaginas(['pagina uno'], opciones(motor))).rejects.toThrow(
      /claves de riesgo deben ser unicas/,
    )
  })

  it('el tiempo total se agota y el error lo dice', async () => {
    vi.useFakeTimers()
    try {
      const motor: MotorAnalisis = { generarJson: vi.fn(() => new Promise(() => {})) }
      const promesa = analizarPaginas(['pagina uno'], opciones(motor))
      // La espera se engancha antes de que corran los relojes: si no, la
      // promesa rechazada queda sin manejar un instante.
      const espera = expect(promesa).rejects.toThrow(/tiempo total/)

      await vi.advanceTimersByTimeAsync(TIMEOUT_TOTAL_MS + 1000)

      await espera
    } finally {
      vi.useRealTimers()
    }
  })
})
