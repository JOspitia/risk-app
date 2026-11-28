"""Puerto de salida del perfil de usuario.

Lo define el dominio y lo implementa la infraestructura (`adapters/supabase`).
El dominio no sabe que existe Supabase: por eso el metodo no habla de tablas
ni de tokens, sino de perfiles y de membresias.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from app.domain.entities.perfil import Membresia, Perfil


class PerfilRepository(Protocol):
    """Lectura del perfil del usuario y de su organizacion activa."""

    async def obtener(self, usuario_id: UUID) -> Perfil | None:
        """Devuelve el perfil del usuario, o `None` si no tiene fila.

        `None` cubre los dos casos que el backend no puede distinguir con el
        JWT del usuario: que no exista la fila, o que RLS la oculte (porque el
        usuario esta inactivo o eliminado logicamente).
        """
        ...

    async def membresia_actual(self, usuario_id: UUID) -> Membresia | None:
        """Devuelve la pertenencia vigente del usuario, o `None` si no tiene.

        La organizacion efectiva y el rol efectivo salen de aqui, no de
        `perfiles` (ADR-33).
        """
        ...

    async def confirmar_cambio_de_contrasena(self, usuario_id: UUID) -> None:
        """Confirma el cambio de credencial del usuario.

        Limpia la bandera `debe_cambiar_contrasena` de la fila del usuario.
        **No cambia la credencial**: esa vive en Supabase Auth (ADR-05) y no
        entra al proyecto.

        El metodo no dice a que fila escribe: es la del `usuario_id` que
        recibe, y la base de datos no deja que sea otra.
        """
        ...

    async def listar(self, usuario_ids: Sequence[UUID]) -> Sequence[Perfil]:
        """Los perfiles de esos usuarios.

        La peticion lleva el JWT del actor, asi que RLS decide cuales
        aparecen: los de otra organizacion no.
        """
        ...

    async def registrar(self, perfil: Perfil) -> None:
        """Da de alta el perfil de un usuario recien creado.

        La fila se escribe con la credencial del **actor**, no con la llave de
        servicio: la politica `perfiles_alta` exige `usuarios.gestionar`, y el
        permiso ya se compruebo en el caso de uso.
        """
        ...

    async def cambiar_rol(self, usuario_id: UUID, rol: str) -> None:
        """Cambia el rol que el perfil tiene registrado.

        El rol **efectivo** vive en la membresia (ADR-33); esta es la copia
        que el perfil mantiene.
        """
        ...

    async def cambiar_estado(self, usuario_id: UUID, activo: bool) -> None:
        """Activa o desactiva la cuenta del usuario.

        `activo = false` es lo que hace que el resolutor de permisos le
        devuelva el conjunto vacio, sin consultar `auth.users` en cada
        peticion.
        """
        ...

    async def marcar_debe_cambiar_contrasena(self, usuario_id: UUID) -> None:
        """Vuelve a levantar la bandera de cambio de credencial.

        Es lo que hace el reenvio: la credencial nueva es de un solo uso, y el
        usuario tiene que cambiarla en su primer inicio de sesion (EC-06).
        """
        ...
