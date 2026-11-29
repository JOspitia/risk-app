# Plan de accion — el analisis falla con "JSON invalido (finish_reason=length)"

> **Estado: implementado** en la rama `fix/json-truncado` (2026-11-29). Los tres cambios de la
> seccion 3 estan aplicados y con pruebas. Este documento queda como el por que.
>
> Revision del 2026-11-29, sobre la rama `feat/hu-08-seguimiento-trabajo` (con trabajo de HU-08
> sin commitear). **No se modifico codigo en esa rama**: el arreglo se hizo en un worktree aparte
> desde `main`, para no mezclarlo con HU-08.
>
> Contexto: HU-07 esta mergeada (PR #39). La pantalla `/documentos/:id/analisis` funciona hasta
> el momento de pedirle al modelo el JSON, y ahi falla.

---

## 1. El sintoma

```
JSON invalido (finish_reason=length; tokens_salida=1536/1536; caracteres=4308).

[12:34:30] Analisis iniciado en este equipo.
[12:34:30] PDF descargado en este equipo.
[12:34:30] Texto extraido localmente: 1 paginas.
[12:34:30] Solicitudes de inferencia previstas: 1.
[12:34:32] Motor local listo.
[12:36:36] Analisis detenido.
```

Error anterior, con el cap mas alto: `tokens_salida=3584/3584; caracteres=13268`.

---

## 2. Diagnostico

### 2.1 Lo que NO es el problema

| Sospecha | Veredicto |
|---|---|
| El navegador no sabe leer el PDF | **No.** "Texto extraido localmente: 1 paginas": la extraccion funciona (`frontend/src/services/pipelinePdf.ts`) |
| El chunking esta partiendo mal el documento | **No.** Con **una** pagina no hay nada que trocear. El troceado por paginas (`pipelineTexto.ts`) y la subdivision por tokens (`pipelineAnalisis.ts:387`) funcionan |
| El modelo es malo | **No.** Escribe JSON valido hasta que se le acaba el espacio |

### 2.2 Lo que SI es el problema

**Se le pide al modelo una cantidad de salida sin techo y despues no se le deja sitio.**

1. **El array de riesgos no tiene tope.** `esquemaMap()` en `frontend/src/services/pipelineAnalisis.ts`
   arma el schema que se le pasa al modelo con la generacion restringida por gramatica:

   ```ts
   riesgos: {
     type: 'array',
     items: { /* clave, titulo, descripcion, datos, evidencia, confianza */ },
     // <- falta maxItems
   }
   ```

   Cada riesgo cuesta del orden de 150 a 250 tokens (titulo + descripcion + **una cita textual**
   + los datos de la plantilla). El modelo escribe tantos riesgos como encuentra y el JSON crece
   sin limite.

2. **El prompt no le pide un tope.** `pipelineAnalisis.ts:693`:

   ```
   Instruccion: {instruccion de la plantilla}
   Esquema de datos: {esquema}
   Extrae riesgos y cita paginas entre {inicio} y {fin}.
   ```

   No dice cuantos riesgos, ni cuanto texto, ni que priorice.

3. **El cap de salida es un numero fijo.** `pipelineAnalisis.ts:81`:

   ```ts
   const MAX_TOKENS_SALIDA_MAP = 1536
   ```

   Se usa en la llamada del Map (`pipelineAnalisis.ts:701`). Bajarlo de 3584 a 1536 **no** arreglo
   nada: la salida no tiene tope, asi que se corta antes. El primer error (3584 tokens,
   13.268 caracteres) es la misma causa con mas sitio.

4. **El reintento repite el desbordamiento.** `generarConReintento` vuelve a pedir lo mismo con el
   mismo cap: el modelo vuelve a escribir de más y vuelve a cortarse. El unico camino de salida
   es que el output quepa.

5. **Lo que esta bien hecho (no tocar).** El lado de la **entrada** si esta bien resuelto:
   `pipelineAnalisis.ts:474-482` deriva el presupuesto real

   ```ts
   const disponibles = ventanaContexto - MAX_TOKENS_SALIDA_MAP - tokensPromptEstimados - RESERVA_SEGURIDAD_PROMPT_TOKENS
   ```

   y `subdividirBloquesPorTokens` (`:387`) parte las paginas para que el bloque entre. Lo que
   falta es el espejo en el lado de la salida.

### 2.3 La trampa que viene despues (mas grave que el error actual)

La subdivision que se aplica cuando la respuesta se corta **cambia la cantidad de bloques**, y el
backend lo valida de forma estricta:

```python
# backend/app/domain/services/validacion_analisis.py:186-189
rangos_esperados = rangos_de_paginas(total_paginas, paginas_por_bloque, solapamiento)
if len(bloques) != len(rangos_esperados):
    raise BloquesAnalisisInvalidosError(
        f"$bloques: se esperaban {len(rangos_esperados)} bloques y llegaron {len(bloques)}"
    )
# :194-198  ademas exige que el rango de cada bloque sea el esperado
```

El backend calcula los bloques con el troceado **por paginas** (`chunking.py:rangos_de_paginas`) y
el navegador los manda **subdivididos por tokens**. En cuanto la subdivision se activa, llegan
mas bloques de los esperados -> **422 al final**: se pierden todos los minutos de inferencia.
Con el PDF de 1 pagina no se nota (no hay nada que subdividir); con el de 182 paginas, seguro.

---

## 3. Los tres cambios

### Cambio 1 — Tope de riesgos por bloque (el que arregla el error actual)

**Donde:** `frontend/src/services/pipelineAnalisis.ts`, en `esquemaMap()`.

```ts
riesgos: {
  type: 'array',
  maxItems: MAX_RIESGOS_POR_BLOQUE,   // const = 5
  items: { ... },
}
```

**Y en el prompt** (`pipelineAnalisis.ts:693`): una linea mas, del mismo estilo que las que ya
hay:

```
Devuelve como maximo {MAX_RIESGOS_POR_BLOQUE} riesgos por bloque: los mas importantes.
```

**Por que funciona en los dos caminos:** el schema va en el prompt (`Esquema de salida: ...`), asi
que el modelo lo ve como texto; y si la gramatica de WebLLM soporta `maxItems`, lo impone. Con
5 riesgos el bloque entra de sobra en el cap.

**Verificacion:** un PDF de 1 pagina con muchos hallazgos -> el bloque termina con `riesgos.length
<= 5` y el JSON parsea.

### Cambio 2 — Derivar el cap de salida de la ventana (como ya se hace con la entrada)

**Donde:** `frontend/src/services/pipelineAnalisis.ts` (`MAX_TOKENS_SALIDA_MAP` y la llamada del
Map en `:701`) y `frontend/src/views/DocumentoAnalisisView.vue` (que ya sabe la
`ventana_contexto` de la configuracion del motor).

La idea es que entrada y salida compiten por la misma ventana y el reparto se calcula, no se fija:

```ts
// en el pipeline, con los tokens del bloque ya estimados
const capSalida = Math.max(
  CAP_MINIMO_SALIDA,                       // p. ej. 600
  ventanaContexto - tokensBloque - tokensPrompt - RESERVA_SEGURIDAD_PROMPT_TOKENS,
)
```

Con un bloque de 1 pagina quedan ~2.400 tokens de salida; con uno de 3 paginas densas, menos.
**El cap constante no puede ser correcto**: mientras la entrada se derive y la salida sea fija,
el reparto depende de cuantos tokens ocupa el bloque.

**Verificacion:** con un bloque de 1 pagina, el `maxTokens` que llega al motor es mayor que 1536;
con un bloque de 3 paginas, menor. Y en los dos casos `tokensBloque + tokensPrompt + cap <= ventana`.

### Cambio 3 — Que el backend tolere los bloques subdivididos

**Donde:** `backend/app/domain/services/validacion_analisis.py:186-198`.

En vez de exigir el mismo numero de bloques que el troceado por paginas, validar que los rangos
recibidos **cubran lo mismo**:

- cada bloque recibido cae dentro del rango de algun bloque esperado (es una subdivision, no otra
  cosa);
- la union de los rangos recibidos cubre las mismas paginas que los esperados (sin huecos ni
  paginas de mas);
- `indice` correlativo desde 0.

```python
# idea, no codigo final
esperados = rangos_de_paginas(total_paginas, paginas_por_bloque, solapamiento)
for bloque in bloques:
    if not any(bloque["inicio"] >= e.inicio and bloque["fin"] <= e.fin for e in esperados):
        raise BloquesAnalisisInvalidosError(...)   # el bloque no pertenece a ningun esperado
# y que la union de los recibidos cubra las paginas de los esperados
```

**Por que es necesario:** sin esto, los cambios 1 y 2 se gastan en vano cuando la subdivision se
active (documentos largos, tablas densas).

**Verificacion:** un resultado con 5 sub-bloques dentro de un bloque esperado de 3 paginas ->
**201**, no 422. Y un bloque con paginas fuera del documento -> 422 (sigue valiendo).

---

## 4. Orden

1. **Cambio 1** (arregla el error que estas viendo, es el mas barato).
2. **Cambio 3** (desbloquea los documentos largos; sin esto, un PDF de 182 paginas pierde el
   analisis al final).
3. **Cambio 2** (el fino: reparte bien la ventana).

Los tres son independientes y se pueden hacer en commits separados.

---

## 5. Lo que hay que mirar despues de cada cambio

| Mirar | Como |
|---|---|
| Que el bloque termine sin truncarse | La consola del analisis: no debe aparecer `finish_reason=length` |
| Que el JSON sea valido | `JSON invalido (...)` no debe aparecer |
| Que los riesgos respeten el tope | `riesgos.length <= 5` por bloque |
| Que el backend acepte el resultado | `POST /api/v1/documentos/{id}/analisis` -> **201**, no 422 |
| Que se persista | `analisis_documentos` y `bloques` con filas; `documentos.estado = 'completado'` |
| Que no se rompa nada | `npm run test`, `npm run typecheck`, `npm run lint`, `uv run pytest` |

**Y el manual**, con el PDF de 1 pagina primero (para iterar rapido) y despues el de 182 paginas
(para el caso real: 60-80 bloques, minutos).

---

## 6. Lo que NO hay que tocar

- `frontend/src/services/pipelineTexto.ts` y `backend/app/domain/services/chunking.py`: la paridad
  entre los dos lados esta **verificada** (1188 combinaciones de `total` x `paginas_por_bloque` x
  `solapamiento`, cero diferencias). No se tocan.
- El lado de la **entrada** del presupuesto (`pipelineAnalisis.ts:474-482`): esta bien.
- La plantilla sembrada por la migracion 021: su esquema (`campo_1`, `campo_2`) es acotado y su
  instruccion no es el problema.

---

## 7. Nota sobre el estado del repo

- HU-07 esta **mergeada** (PR #39, commit `7fc3e6f`).
- La rama actual es `feat/hu-08-seguimiento-trabajo`, con trabajo de HU-08 **sin commitear**
  (`backend/app/adapters/http/routers/trabajos.py`, `schemas/trabajos.py`,
  `adapters/supabase/trabajos.py`, `application/use_cases/trabajos.py`,
  `domain/ports/trabajos.py` y sus pruebas). Los tres cambios de este plan **no son de HU-08**:
  conviene un commit propio, o una rama aparte desde `main` (con el trabajo de HU-08 aparte).
- Dos correcciones de esta sesion quedaron fuera de este plan, ya aplicadas y sin commit:
  la **URL firmada con la direccion publica** (`SUPABASE_URL_PUBLIC`) y el **login local** (los
  usuarios se habían perdido por un `supabase db reset`).
