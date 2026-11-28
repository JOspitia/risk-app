"""Normalizacion de los datos de un usuario.

Vive en el dominio porque es una regla pura y porque no depende de como
llegue el dato: la aplica el caso de uso, no el transporte.
"""

from __future__ import annotations


def normalizar_correo(correo: str) -> str:
    """El correo en su forma canonica: sin espacios y en minusculas.

    `Ana@X.com` y `ana@x.com` son la misma persona (EC-01 y EC-02 de la
    HU-03), asi que el correo se compara y se guarda siempre igual.
    """
    return correo.strip().lower()


def componer_nombre_completo(
    nombres: str,
    apellido_1: str,
    apellido_2: str | None,
) -> str:
    """El nombre completo, con las partes que hay.

    El orden es el del ejemplo de la HU-03: "Luis Ramirez Osorio".
    """
    partes = [nombres, apellido_1]
    if apellido_2:
        partes.append(apellido_2)
    return " ".join(parte for parte in partes if parte)
