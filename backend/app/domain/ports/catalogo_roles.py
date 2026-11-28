"""Puerto de salida del catalogo de roles y de la matriz de permisos.

Lo define el dominio y lo implementa la infraestructura
(`adapters/supabase`). El catalogo es **dato de referencia**: la matriz vive
en `rol_permisos` y agregar un permiso es un `insert`, no un despliegue
(CA-01, CA-13).

Las escrituras son **operaciones atomicas**: el rol y su matriz se escriben
juntos o no se escriben. Por eso el puerto declara una operacion por metodo
y no una por fila.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.domain.entities.rol import Rol


class CatalogoRolesRepository(Protocol):
    """Lectura y escritura del catalogo de roles."""

    async def listar(self) -> Sequence[Rol]:
        """Todos los roles del catalogo, con los permisos de cada uno."""
        ...

    async def obtener(self, clave: str) -> Rol | None:
        """El rol con esa clave, o `None` si no existe.

        `None` cubre tambien el caso en que el rol existe pero RLS lo
        oculta: para el llamador es lo mismo, y la respuesta es 404.
        """
        ...

    async def crear(self, rol: Rol) -> None:
        """Crea el rol y su matriz de permisos, en una sola operacion.

        Levanta el error de dominio que corresponda si la clave ya existe
        (409) o si la matriz referencia un permiso que no existe (400).
        """
        ...

    async def actualizar(self, rol: Rol) -> None:
        """Reemplaza el rol y su matriz de permisos, en una sola operacion.

        `rol.permisos` es el conjunto **completo** de permisos del rol: la
        operacion reemplaza la matriz, no la fusiona.
        """
        ...

    async def eliminar(self, clave: str) -> None:
        """Elimina el rol y su matriz."""
        ...
