"""Adaptador de salida del catalogo de roles y de la matriz de permisos.

La lectura son dos consultas: los roles y la matriz. El catalogo es de
tamano pequeno (decenas de filas) y asi el adaptador no depende de que
PostgREST resuelva el recurso anidado.

La escritura son **funciones RPC**, no tres peticiones: el rol y su matriz se
escriben juntos o no se escriben. Son `security definer` con
`set row_security = off`, y por eso **comprueban el permiso en su propio
cuerpo**: la funcion corre con los privilegios de quien la creo, y RLS no le
aplica.

Las tablas `roles` y `rol_permisos` **no tienen politica de escritura**: la
unica via de escritura es la funcion, que ademas protege los roles del
sistema (CA-09).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.adapters.supabase.cliente import ClienteDatos
from app.adapters.supabase.columnas import (
    COLUMNAS_ROL,
    COLUMNAS_ROL_PERMISOS,
)
from app.domain.entities.rol import Rol

TABLA_ROLES = "roles"
TABLA_ROL_PERMISOS = "rol_permisos"

# Las funciones RPC de la base que escriben el catalogo.
NOMBE_FUNCION_CREAR_ROL = "crear_rol"
NOMBE_FUNCION_ACTUALIZAR_ROL = "actualizar_rol"
NOMBE_FUNCION_ELIMINAR_ROL = "eliminar_rol"


class CatalogoRolesRepositorySupabase:
    """Implementa el puerto del catalogo de roles sobre PostgREST."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def listar(self) -> Sequence[Rol]:
        """Todos los roles, con los permisos de cada uno."""
        roles = await self._cliente.seleccionar(
            TABLA_ROLES,
            COLUMNAS_ROL,
            {},
            orden="clave.asc",
        )
        matriz = await self._cliente.seleccionar(
            TABLA_ROL_PERMISOS,
            COLUMNAS_ROL_PERMISOS,
            {},
            orden="rol.asc,permiso.asc",
        )
        return [_a_rol(fila, matriz) for fila in roles]

    async def obtener(self, clave: str) -> Rol | None:
        """El rol con esa clave, o `None` si no aparece."""
        filas = await self._cliente.seleccionar(
            TABLA_ROLES,
            COLUMNAS_ROL,
            {"clave": f"eq.{clave}"},
            limite=1,
        )
        if not filas:
            return None

        matriz = await self._cliente.seleccionar(
            TABLA_ROL_PERMISOS,
            COLUMNAS_ROL_PERMISOS,
            {"rol": f"eq.{clave}"},
            orden="permiso.asc",
        )
        return _a_rol(filas[0], matriz)

    async def crear(self, rol: Rol) -> None:
        """Crea el rol y su matriz, en una sola operacion."""
        await self._cliente.llamar_rpc(
            NOMBE_FUNCION_CREAR_ROL,
            {
                "p_clave": rol.clave,
                "p_nombre": rol.nombre,
                "p_descripcion": rol.descripcion,
                "p_permisos": list(rol.permisos),
            },
        )

    async def actualizar(self, rol: Rol) -> None:
        """Reemplaza el rol y su matriz, en una sola operacion."""
        await self._cliente.llamar_rpc(
            NOMBE_FUNCION_ACTUALIZAR_ROL,
            {
                "p_clave": rol.clave,
                "p_nombre": rol.nombre,
                "p_descripcion": rol.descripcion,
                "p_permisos": list(rol.permisos),
            },
        )

    async def eliminar(self, clave: str) -> None:
        """Elimina el rol y su matriz."""
        await self._cliente.llamar_rpc(
            NOMBE_FUNCION_ELIMINAR_ROL,
            {"p_clave": clave},
        )


def _a_rol(fila: dict[str, Any], matriz: list[dict[str, Any]]) -> Rol:
    """La fila de `roles` y su parte de la matriz, a la entidad de dominio."""
    clave = str(fila["clave"])
    return Rol(
        clave=clave,
        nombre=str(fila["nombre"]),
        descripcion=_texto_opcional(fila.get("descripcion")),
        is_system=bool(fila["is_system"]),
        permisos=tuple(
            str(permiso["permiso"])
            for permiso in matriz
            if str(permiso["rol"]) == clave
        ),
    )


def _texto_opcional(valor: Any) -> str | None:
    if valor is None:
        return None
    texto = str(valor)
    return texto or None
