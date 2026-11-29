"""Puertos de lectura y apertura del reanálisis (HU-10, T2).

El reanálisis necesita tres cosas que no estan en los puertos que ya
existen:

1. **El documento con su estado.** La entidad `Documento` no lleva
   `estado` (el estado vive en la tabla, no en el dominio del documento), y
   sin el estado no se puede distinguir "se esta analizando" de "ya
   termino" (SP-03, SP-08). Por eso hay un puerto propio, y no se toca
   `domain/entities/documento.py`.
2. **El analisis vigente y el anterior.** El vigente esta en
   `analisis_documentos` y el anterior en `analisis_historial`; los dos se
   comparan (CA-12).
3. **La apertura del trabajo de reanálisis**, que es una operacion atomica
   que hace la funcion de Postgres `abrir_reanalisis` (migracion 027).

Los objetos viven aqui y no en `domain/entities/` porque son lo que el
puerto entrega: son una proyeccion de la fila, no una entidad con reglas
de negocio propias.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class DocumentoParaReanalisis:
    """El documento, con lo que el reanálisis necesita de el.

    `estado` es el estado de la tabla `documentos`: `en_proceso`,
    `completado` o `error`. `ruta_archivo` es la ruta del objeto en el
    bucket privado: nula significa que el archivo no esta archivado (SP-01).
    """

    id: UUID
    usuario_id: UUID
    organizacion_id: UUID | None
    estado: str
    ruta_archivo: str | None


@dataclass(frozen=True)
class AnalisisVigente:
    """Un analisis, con lo que la comparacion necesita de el.

    Sirve para los dos analisis que se comparan: el vigente
    (`analisis_documentos`) y el anterior (`analisis_historial`). Los dos
    tienen la misma forma, y por eso comparten la proyeccion.
    """

    id: UUID
    documento_id: UUID
    plantilla_id: UUID | None
    plantilla_version: int | None
    riesgos: list[dict[str, Any]]


@dataclass(frozen=True)
class TrabajoReanalisis:
    """El trabajo de reanálisis recien abierto (CA-03).

    `tipo` es `reanalisis`: el trabajo del analisis original no se toca.
    """

    id: UUID
    documento_id: UUID
    tipo: str
    estado: str


class ReanalisisRepository(Protocol):
    """Lo que el reanálisis necesita leer y lo que abre."""

    async def documento(
        self, usuario_id: UUID, documento_id: UUID
    ) -> DocumentoParaReanalisis | None: ...

    async def analisis_vigente(self, documento_id: UUID) -> AnalisisVigente | None: ...

    async def analisis_anterior(self, documento_id: UUID) -> AnalisisVigente | None: ...

    async def abrir_trabajo(
        self, documento_id: UUID, plantilla_id: UUID, plantilla_version: int
    ) -> TrabajoReanalisis: ...


class AnalisisConsulta(Protocol):
    """Solo lectura: los dos analisis que se comparan.

    Es un puerto aparte porque el registro del analisis necesita leer el
    vigente **antes** de guardar el nuevo (el vigente es el "anterior" de
    la comparacion, CA-07) y no necesita abrir nada.
    """

    async def analisis_vigente(self, documento_id: UUID) -> AnalisisVigente | None: ...

    async def analisis_anterior(self, documento_id: UUID) -> AnalisisVigente | None: ...
