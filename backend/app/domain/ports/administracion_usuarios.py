"""Puerto de salida del aprovisionamiento de cuentas.

Lo define el dominio y lo implementa la infraestructura
(`adapters/supabase/admin.py`). Es la excepcion **estrecha y delimitada** que
`SKILL.md` 9.2 describe: la llave de servicio solo se usa para aprovisionar
cuentas en Supabase Auth, nunca para leer ni escribir datos de negocio.

El puerto habla de **cuentas**, no de tablas ni de tokens: quien lo implementa
decide como se crea la cuenta; el caso de uso decide cuando.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID


class AdministradorUsuarios(Protocol):
    """Aprovisionamiento de cuentas en el proveedor de identidad."""

    async def crear(self, correo: str, contrasena_temporal: str) -> UUID:
        """Crea la cuenta con la credencial de un solo uso.

        La cuenta queda **confirmada**: la credencial del correo tiene que
        servir para entrar, y con la cuenta sin confirmar Supabase responde
        "Email not confirmed" (supuesto 4 de la HU-03).

        Levanta `CorreoDuplicadoError` si el correo ya esta en uso.
        """
        ...

    async def existe(self, usuario_id: UUID) -> bool:
        """Si la cuenta existe en el proveedor de identidad.

        Lo usa el caso de uso para distinguir "no existe" de "pertenece a otra
        organizacion": el aislamiento de los datos de negocio lo decide RLS,
        que esconde la fila, y la respuesta tiene que distinguir los dos
        casos (SP-11 de la HU-03).
        """
        ...

    async def enlace_de_confirmacion(self, correo: str) -> str:
        """El enlace con el que el usuario confirma su clave.

        Es un enlace de tipo *recovery*: el usuario **confirma la clave**, no
        se da de alta. Los enlaces de alta o de acceso magico autentican al
        usuario en un paso, y entonces la credencial temporal sobra
        (supuesto 4 de la HU-03).
        """
        ...

    async def establecer_contrasena(self, usuario_id: UUID, contrasena: str) -> None:
        """Reemplaza la credencial de la cuenta.

        Es lo que hace el reenvio: la credencial anterior deja de servir.
        """
        ...

    async def desactivar(self, usuario_id: UUID) -> None:
        """Impide que la cuenta inicie sesion."""
        ...

    async def reactivar(self, usuario_id: UUID) -> None:
        """Devuelve la cuenta a un estado en el que puede iniciar sesion."""
        ...

    async def eliminar(self, usuario_id: UUID) -> None:
        """Borra la cuenta.

        Solo se usa para compensar un alta que no pudo completarse: la cuenta
        se creo, pero su perfil no, y una cuenta sin perfil no puede hacer
        nada (SP-07 de la HU-01).
        """
        ...
