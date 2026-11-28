"""Puerto de salida de la configuracion del motor IA.

La configuracion vive en `configuracion_motor`, con una fila por persona y
una por organizacion. El puerto expone **una operacion por metodo**: el
repositorio mapea filas, no decide politicas.

La escritura va por RPC (`SKILL.md` 6.1): el alta y la actualizacion de la
misma fila tienen que ser **una sola operacion atomica**, porque el indice
unico parcial por ambito es lo que garantiza que nadie tenga dos
configuraciones personales.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.domain.entities.configuracion_motor import ConfiguracionMotor


class ConfiguracionMotorRepository(Protocol):
    """La configuracion del motor, por usuario y por organizacion."""

    async def obtener_por_usuario(
        self, usuario_id: UUID
    ) -> ConfiguracionMotor | None: ...

    async def obtener_por_organizacion(
        self, organizacion_id: UUID
    ) -> ConfiguracionMotor | None: ...

    async def guardar(self, configuracion: ConfiguracionMotor) -> None:
        """Guarda la configuracion de un ambito.

        Si ya habia una fila de ese ambito, la **actualiza**: nadie puede
        tener dos configuraciones personales (HU-04, seccion 6).
        """
        ...

    async def eliminar_la_personal(self) -> None:
        """Borra la configuracion personal del actor.

        El borrado es explicito, no un fallback silencioso: al borrar, vuelve
        a aplicar la de la organizacion (EC-06).
        """
        ...
