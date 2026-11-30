"""Puerto de salida del correo.

Lo define el dominio y lo implementa la infraestructura
(`adapters/correo`). Enviar correo es una capacidad de **salida**, como el
LLM o la base de datos: el caso de uso nunca llama a un proveedor de correo
(`SKILL.md` 9.3).

El puerto expone **una** operacion, con los tres datos que el mensaje
necesita: a quien se le escribe, cual es la credencial de un solo uso y donde
confirmar la clave. Cambiar el flujo (por ejemplo, a un enlace de un solo uso
en vez de una contrasena autogenerada) no cambia este puerto: cambia el
adaptador, que es el archivo que compone el mensaje.
"""

from __future__ import annotations

from typing import Protocol


class NotificadorCorreo(Protocol):
    """Puerto de salida. Enviar correo, no decidir que se escribe."""

    async def enviar_credencial_temporal(
        self,
        correo: str,
        contrasena_temporal: str,
        enlace_confirmacion: str,
    ) -> None:
        """Envia la credencial de un solo uso al usuario recien creado.

        Levanta la excepcion que corresponda si el proveedor falla: el caso de
        uso decide que hacer con ese fallo (SP-08 de la HU-03), no el
        adaptador.
        """
        ...

    async def enviar_mensaje(self, destinatarios: list[str], asunto: str, cuerpo: str) -> None: ...
