"""Entidad de dominio del rol y su matriz de permisos.

Un rol es una fila de `roles` y su matriz son las filas de `rol_permisos`.
La entidad lleva los permisos **concedidos** al rol porque la pantalla de
administracion los muestra juntos: el catalogo se lee entero, no rol por rol.

`is_system` marca los roles que vienen con el sistema: no se pueden eliminar
ni modificar sus permisos desde la aplicacion (CA-09). Se cambian con una
migracion, no con un click.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rol:
    """Un rol del catalogo, con los permisos que tiene concedidos."""

    clave: str
    nombre: str
    descripcion: str | None
    is_system: bool
    permisos: tuple[str, ...] = ()

    @property
    def es_de_sistema(self) -> bool:
        """True cuando el rol viene con el sistema y es intocable."""
        return self.is_system
