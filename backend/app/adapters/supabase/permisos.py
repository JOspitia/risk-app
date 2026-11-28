"""Adaptador de salida de los permisos efectivos del usuario.

La resolucion la hace la base de datos: `public.mis_permisos()` es una funcion
`security definer` con `set row_security = off` que lee la matriz
`rol_permisos` a traves del rol que el usuario tiene en
`organizaciones_miembros`.

**El rol sale siempre de la membresia**, nunca del cuerpo de la peticion ni
de un header (CA-06). El adaptador no decide nada: traduce la respuesta.

La funcion devuelve un conjunto **vacio** en los tres casos en que el usuario
no puede hacer nada: esta desactivado, no pertenece a ninguna organizacion o
su rol no existe en el catalogo. Los tres se responden igual (403).
"""

from __future__ import annotations

from app.adapters.supabase.cliente import ClienteDatos

# La funcion RPC de la base que resuelve el conjunto de permisos.
NOMBE_FUNCION_PERMISOS = "mis_permisos"


class PermisosRepositorySupabase:
    """Implementa el puerto de permisos sobre la funcion RPC de la base."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def efectivos(self) -> frozenset[str]:
        """Los permisos del usuario autenticado en su organizacion activa."""
        respuesta = await self._cliente.llamar_rpc(NOMBE_FUNCION_PERMISOS, {})
        if not isinstance(respuesta, list):
            return frozenset()
        return frozenset(str(permiso) for permiso in respuesta)
