"""Generacion de la credencial temporal de un alta.

Vive en el dominio porque es una regla pura: una contrasena de un solo uso se
genera con un **generador criptografico**, nunca con `random`.

La razon es de seguridad, no de estilo: una credencial predecible para un
usuario recien creado es una puerta abierta. La contrasena se cambia en el
primer inicio de sesion (`perfiles.debe_cambiar_contrasena`), y esa es la
**segunda** barrera, no la unica.
"""

from __future__ import annotations

import secrets

# Longitud de la credencial de un solo uso.
LONGITUD_CONTRASENA_TEMPORAL = 20

# Alfabeto sin caracteres ambiguos: una contrasena que se dicta por telefono no
# puede tener `0`/`O` ni `1`/`l`.
ALFABETO = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generar_contrasena_temporal(longitud: int = LONGITUD_CONTRASENA_TEMPORAL) -> str:
    """Credencial de un solo uso para el alta de usuarios.

    Se genera con `secrets`, no con `random`: una contrasena que se puede
    predecir no es una contrasena.
    """
    return "".join(secrets.choice(ALFABETO) for _ in range(longitud))
