"""Adaptador de salida de la configuracion del motor IA.

La lectura son dos consultas (una por ambito) sobre PostgREST, con el **JWT
del usuario**: la politica de RLS decide que filas son visibles, y no el
codigo.

La escritura va por **RPC**: el alta y la actualizacion de la misma fila
tienen que ser **una sola operacion atomica**, porque el indice unico
parcial por ambito es lo que garantiza que nadie tenga dos configuraciones
personales (`SKILL.md` 6.1). Con dos peticiones (una que busca y otra que
escribe) dos guardados simultaneos podrian dejar dos filas.

El repositorio mapea filas, no politicas: el permiso se comprueba en el caso
de uso (`SKILL.md` 9.1).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.cliente import ClienteDatos
from app.adapters.supabase.columnas import COLUMNAS_CONFIGURACION_MOTOR
from app.domain.entities.configuracion_motor import (
    AmbitoConfiguracion,
    ConfiguracionMotor,
    ModoEjecucion,
)

TABLA_CONFIGURACION_MOTOR = "configuracion_motor"

# Las funciones RPC de la base que escriben la configuracion.
NOMBRE_FUNCION_GUARDAR = "guardar_configuracion_motor"
NOMBRE_FUNCION_ELIMINAR = "eliminar_configuracion_motor"


class ConfiguracionMotorRepositorySupabase:
    """Implementa el puerto de la configuracion del motor sobre PostgREST."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def obtener_por_usuario(
        self, usuario_id: UUID
    ) -> ConfiguracionMotor | None:
        """La configuracion personal del actor, o `None` si no tiene."""
        filas = await self._cliente.seleccionar(
            TABLA_CONFIGURACION_MOTOR,
            COLUMNAS_CONFIGURACION_MOTOR,
            {
                "usuario_id": f"eq.{usuario_id}",
                "ambito": f"eq.{AmbitoConfiguracion.USUARIO.value}",
                "eliminado_en": "is.null",
            },
            limite=1,
        )
        if not filas:
            return None
        return _a_configuracion(filas[0])

    async def obtener_por_organizacion(
        self, organizacion_id: UUID
    ) -> ConfiguracionMotor | None:
        """La configuracion de la organizacion, o `None` si no tiene."""
        filas = await self._cliente.seleccionar(
            TABLA_CONFIGURACION_MOTOR,
            COLUMNAS_CONFIGURACION_MOTOR,
            {
                "organizacion_id": f"eq.{organizacion_id}",
                "ambito": f"eq.{AmbitoConfiguracion.ORGANIZACION.value}",
                "eliminado_en": "is.null",
            },
            limite=1,
        )
        if not filas:
            return None
        return _a_configuracion(filas[0])

    async def guardar(self, configuracion: ConfiguracionMotor) -> None:
        """Guarda la configuracion de un ambito, en una sola operacion."""
        await self._cliente.llamar_rpc(
            NOMBRE_FUNCION_GUARDAR,
            {
                "p_usuario_id": _uuid_texto(configuracion.usuario_id),
                "p_organizacion_id": _uuid_texto(configuracion.organizacion_id),
                "p_ambito": configuracion.ambito.value,
                "p_modelo": configuracion.modelo,
                "p_modo_ejecucion": configuracion.modo_ejecucion.value,
                "p_tamano_chunk_paginas": configuracion.tamano_chunk_paginas,
                "p_overlap_paginas": configuracion.overlap_paginas,
                "p_ventana_contexto": configuracion.ventana_contexto,
                "p_temperatura": configuracion.temperatura,
            },
        )

    async def eliminar_la_personal(self) -> None:
        """Borra la configuracion personal del actor.

        El borrado es **explicito**: al borrar, vuelve a aplicar la de la
        organizacion (EC-06). No es un fallback silencioso.
        """
        await self._cliente.llamar_rpc(NOMBRE_FUNCION_ELIMINAR, {})


def _a_configuracion(fila: dict[str, Any]) -> ConfiguracionMotor:
    """La fila de `configuracion_motor` a la entidad de dominio."""
    return ConfiguracionMotor(
        usuario_id=_uuid_de_texto(fila.get("usuario_id")),
        organizacion_id=_uuid_de_texto(fila.get("organizacion_id")),
        ambito=AmbitoConfiguracion(str(fila["ambito"])),
        modelo=str(fila["modelo"]),
        modo_ejecucion=ModoEjecucion(str(fila["modo_ejecucion"])),
        tamano_chunk_paginas=int(fila["tamano_chunk_paginas"]),
        overlap_paginas=int(fila["overlap_paginas"]),
        ventana_contexto=int(fila["ventana_contexto"]),
        # `numeric` puede viajar como texto segun la version de PostgREST:
        # el numero es el que vale, no su forma.
        temperatura=float(fila["temperatura"]),
    )


def _uuid_texto(valor: UUID | None) -> str | None:
    return str(valor) if valor is not None else None


def _uuid_de_texto(valor: Any) -> UUID | None:
    if valor is None:
        return None
    return UUID(str(valor))
