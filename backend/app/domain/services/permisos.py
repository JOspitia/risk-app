"""Permisos efectivos de un usuario: el conjunto, no un si/no.

La matriz vive en datos (`rol_permisos`). Este servicio no decide nada: solo
pregunta si una clave esta en el conjunto que ya se resolvio, y **deniega por
defecto**: un permiso que no esta en el conjunto no esta concedido.

La comprobacion produce `ProhibidoError`, que es un error de dominio con
semantica HTTP propia (403). El orden de las comprobaciones es fijo
(ADR-30): el permiso se comprueba **antes** de consultar la fila, y por eso
la respuesta es 403 sin haber consultedo nada.

Este modulo no importa nada del exterior: es la capa mas interna del nucleo.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.domain.errors import ProhibidoError


class Permisos:
    """El conjunto de permisos efectivos de un usuario en su organizacion.

    Es inmutable y se resuelve **una vez por peticion**. Los permisos son
    aditivos (suposicion 5 de la HU-02): tenerlos por un rol y por otro
    acumula. No hay permisos que resten.
    """

    __slots__ = ("_concedidos",)

    def __init__(self, concedidos: Iterable[str] = ()) -> None:
        self._concedidos: frozenset[str] = frozenset(concedidos)

    @classmethod
    def vacios(cls) -> Permisos:
        """El conjunto vacio: no se concede nada.

        Es el estado de un usuario desactivado, de un usuario sin
        organizacion y de un usuario cuyo rol no existe en el catalogo. Los
        tres se responden igual: 403.
        """
        return cls()

    @property
    def concedidos(self) -> frozenset[str]:
        """Las claves concedidas."""
        return self._concedidos

    def exige(self, permiso: str) -> None:
        """Levanta `ProhibidoError` si el permiso no esta concedido.

        **Deny by default**: la ausencia es una denegacion, no un permiso
        condicional. No hay ninguna rama que conceda por ausencia (CA-02).
        """
        if permiso not in self._concedidos:
            raise ProhibidoError(f"Falta el permiso '{permiso}'")

    def exige_alguno(self, *permisos: str) -> None:
        """Levanta `ProhibidoError` si **ninguno** de los permisos esta concedido.

        Para cuando la operacion la pueden hacer dos roles distintos y no
        ninguno tiene todos los permisos: leer el catalogo de roles lo necesita
        quien administra la organizacion (para ver la matriz) y quien administra
        usuarios (para asignar un rol).

        Sigue siendo deny by default: se concede con **alguno**, no con la
        ausencia.
        """
        if not any(permiso in self._concedidos for permiso in permisos):
            raise ProhibidoError(
                "Falta alguno de los permisos: " + ", ".join(f"'{p}'" for p in permisos)
            )

    def permite(self, permiso: str) -> bool:
        """True si el permiso esta concedido."""
        return permiso in self._concedidos

    def __repr__(self) -> str:
        return f"Permisos({sorted(self._concedidos)!r})"
