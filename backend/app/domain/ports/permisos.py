"""Puerto de salida de los permisos efectivos del usuario.

Lo define el dominio y lo implementa la infraestructura
(`adapters/supabase`). El dominio no sabe que existe Supabase: por eso el
metodo no habla de tablas ni de funciones SQL, sino de permisos.

La identidad del usuario **no es un argumento**: viaja en la credencial de la
peticion. El rol, por lo tanto, sale siempre de `organizaciones_miembros` y
nunca del cuerpo de la peticion ni de un header (CA-06).
"""

from __future__ import annotations

from typing import Protocol


class PermisosRepository(Protocol):
    """Lectura del conjunto de permisos efectivos del usuario autenticado."""

    async def efectivos(self) -> frozenset[str]:
        """Los permisos del usuario en su organizacion activa.

        Devuelve un conjunto **vacio** cuando el usuario esta desactivado,
        cuando no pertenece a ninguna organizacion o cuando su rol no existe
        en el catalogo. Los tres casos se responden igual: 403.
        """
        ...
