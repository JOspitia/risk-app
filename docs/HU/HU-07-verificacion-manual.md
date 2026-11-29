# HU-07 — Verificacion manual

> Como recorrer el analisis de un documento a mano y que mirar en cada paso. Es la
> counterpart de `docs/HU/HU-07-analisis-documento.md`: la HU dice que tiene que pasar; esto
> dice como se comprueba.

---

## 1. Antes de empezar

| Requisito | Como se comprueba |
|---|---|
| La API esta arriba | `http://localhost:8000/health` responde `{"success":true,...}` |
| La base local esta arriba | `supabase status` muestra los servicios |
| **El modelo esta descargado en el equipo** | En `/motor` se ve el modelo con el estado "descargado". Es el unico prerrequisito: sin el, el analisis no arranca |
| La plantilla activa existe | `GET /api/v1/plantillas/activa` responde 200. Es la que trae la instruccion y el esquema del prompt |

> El modelo pesa varios gigas. La primera vez, la descarga tarda: eso es de HU-05, no de
> esta HU.

---

## 2. El recorrido

1. **`/documentos/nuevo`** -> elegir un PDF -> "Archivar PDF". La pantalla valida la firma
   del PDF, calcula el SHA-256 y cuenta las paginas en el navegador. Aparece la ficha con
   nombre, tamano y paginas.
2. Tras archivar, aparece **"Analizar documento"** -> `/documentos/:id/analisis`.
   (La otra entrada es el boton del detalle, en `/documentos/:id`.)
3. La pantalla **prepara**: pide la plantilla activa y comprueba el modelo.
4. "Analizar" -> **extraccion** (el texto de cada pagina sale del PDF en el navegador) ->
   **bloque N de M** (cada bloque se analiza con el modelo) -> **reduce** (los resumenes
   parciales se consolidan) -> **guardando** (se envia el resultado).
5. Al final: el **resumen ejecutivo** y la lista de **riesgos**, cada uno con su titulo, su
   descripcion, su confianza y las **paginas de evidencia**.

Un documento de 182 paginas son del orden de 60-80 bloques: **tarda minutos**. La pantalla
lo avisa antes de empezar. Que tarde no es un cuelgue.

---

## 3. Que mirar en cada etapa

| Etapa | En la pantalla | Que significa si no avanza |
|---|---|---|
| Preparando | Pide la plantilla y comprueba el modelo | Sin plantilla activa: 422 de la API. Sin modelo: la pantalla lo dice y no deja empezar |
| Extraccion | "Extrayendo el texto" | Si el PDF es escaneado, avisa que no tiene texto seleccionable y **no se persiste nada** (SP-01) |
| Bloque N de M | El bloque actual y el total | Si se traba, el error lo dice; el analisis se detiene y no se guarda un analisis a medias |
| Reduce | "Consolidando los resumenes" | Es la parte mas corta: agrupa los resumenes parciales y produce el ejecutivo |
| Guardando | "Enviando el resultado" | Un fallo aqui deja el resultado **en el navegador**: hay un boton para reenviar sin volver a analizar (SP-09) |

---

## 4. Como se distinguen los fallos

| Lo que dice la pantalla | Que paso | Que hacer |
|---|---|---|
| "Este documento no tiene texto seleccionable. Necesita un OCR que todavia no esta disponible." | El PDF es escaneado (sin capa de texto) | Es el comportamiento correcto (SP-01). No hay OCR en la v1 |
| "El modelo no produjo una respuesta valida tras 2 reintentos. Ultimo error: ..." | El modelo devolvio algo que no cumple el esquema | El mensaje final lleva el detalle de la validacion (SP-02). Si es repetido, la plantilla y el modelo no se entienden |
| "Ventana de contexto excedida (prompt: N tokens; ventana: M tokens)" | El prompt real supera la ventana del modelo | El Map ya desconto salida y esquema; una pagina demasiado extensa se procesa sola y puede superar el limite. No compartir el texto del PDF |
| "Rechazo no estandar (tipo: String; caracteres: N)" | WebLLM serializo un error del worker como cadena y no coincide con una causa conocida | Compartir solo ese mensaje sanitizado; no copiar el texto original del rechazo ni del documento |
| `GrammarMatcherInitError` | WebLLM no pudo inicializar el formato restringido; el adaptador prueba JSON libre y luego texto con validacion local | Reintentar con la version actualizada; si persiste, compartir el error visible sin adjuntar PDF ni contenido |
| `JSON invalido (finish_reason=length; tokens_salida=N/MAX; caracteres=N)` | La generación terminó por un límite antes de completar el JSON | `tokens_salida` compara lo generado con `max_tokens`; no compartir el JSON ni el texto del PDF |
| `JSON invalido (finish_reason=length; tokens_salida=1536/1536; caracteres=4052)` con Llama 3.2 1B | Fallo manual confirmado el 2026-11-29, incluso tras reducir la reserva de salida y dejar una sola solicitud para una página | Limitación pendiente para un fix posterior; el PR de HU-07 no afirma que este caso real esté resuelto. No adjuntar PDF ni texto |
| "El analisis supero el tiempo total de una hora y se detuvo..." | El documento no entra en el tiempo | Los bloques ya analizados no se pierden (SP-05) |
| "El almacenamiento rechazo la carga..." / "No se pudo subir el PDF..." | El navegador no pudo escribir en Storage | Permisos o RLS (SP-06) |
| 422 al guardar | El backend revalido y rechazo | El mensaje dice que fallo: claves repetidas, pagina de evidencia fuera de rango, numero de bloques que no coincide, o un `datos` que no cumple la plantilla |

---

## 5. En la pestaña de red del navegador

Esto es lo que demuestra que **el documento no sale del equipo** (CA-10):

| Peticion | Que lleva | Que tiene que verse |
|---|---|---|
| `GET /api/v1/plantillas/activa` | La plantilla | Normal, sin contenido del documento |
| `GET /api/v1/documentos/{id}/descarga` | Nada | Devuelve una **URL firmada** de una hora |
| `GET` a esa URL (a Storage) | El PDF | Va **directo a Supabase Storage**, no a la API. Es la unica vez que los bytes del PDF se mueven |
| `POST /api/v1/documentos/{id}/analisis` | **El resultado ya procesado** (resumen ejecutivo, riesgos, resumenes por bloque) | Un solo POST con contenido, y es el resultado, no el PDF |

**No tiene que haber** ningun POST con los bytes del PDF, ni ninguna peticion que mande el texto extraido.

---

## 6. En Supabase Studio

| Donde | Que mirar |
|---|---|
| Storage -> bucket `documentos` | El objeto `{organizacion_id}/{usuario_id}/{documento_id}.pdf`. Al descargarlo desde el Studio puede decir que no se puede visualizar: es correcto, el bucket es privado y la URL firmada se emite **como adjunto** (no se abre inline) |
| Editor de tablas -> `analisis_documentos` | Una fila por documento, con `resumen_ejecutivo`, `riesgos` y `total_bloques` |
| Editor de tablas -> `bloques` | Una fila por bloque, con `indice`, `pagina_inicio`, `pagina_fin` y su `resumen` |
| Editor de tablas -> `documentos` | `estado = 'completado'` |
| Editor de tablas -> `auditoria` | El evento `documento.analizado` |

---

## 7. Lo que todavia no esta (y por que no es un fallo)

| Cosa | Donde va |
|---|---|
| El **listado** de documentos y el detalle con los resultados | **HU-09**. Por eso no hay forma de llegar a un documento desde el listado: la entrada es el boton que aparece al archivar |
| El **trabajo** persistido, la cola, el panel con polling y el reintento de un trabajo interrumpido | **HU-08**. Aqui el analisis se reporta en la pantalla, no en el servidor |
| Los **campos de riesgo concretos** | **PP-13**: la plantilla sembrada es la generica. El envoltorio (`clave`, `titulo`, `descripcion`, `datos`, `evidencia`, `confianza`) ya es el definitivo |
| La **subdivision por tokens** de un bloque (SKILL 10.2.2) | Se resuelve con el tamano de bloque derivado de la ventana del modelo; el caso limite es una pagina con una tabla densa |
| La **cola offline** (SP-09) | El resultado queda pendiente de envio en el navegador y hay un boton para reenviar; la cola encolada es de HU-08 |
