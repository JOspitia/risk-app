"""Siembra usuarios de prueba para validar a mano.

Que crea, todos en la organizacion que se indique:

- **Un usuario por cada rol de la matriz** (`admin`, `analista`, `auditor`): con
  perfil y con membresia, cada uno con su rol. Sirve para comprobar que cada rol
  ve lo que puede ver y nada mas.
- **Un usuario anonimo**: entra en Supabase Auth pero **no tiene fila en
  `perfiles`**. Es el caso de SP-07: el backend responde `403` con el codigo
  `perfil_inexistente`, no 401 ni 500.
- **Un usuario inactivo**: tiene perfil, pero `activo = false`. El backend lo
  trata como sin permisos (`security.es_usuario_activo`).

Los usuarios se crean con la **API de administracion** de Supabase
(`service_role`), no con SQL: insertar en `auth.users` a mano es fragil, porque
Supabase espera filas coordinadas en `auth.users` y `auth.identities`, con un
formato interno que cambia entre versiones (`ARQUITECTURA.md` 5.6). Por la misma
razon `supabase/seed.sql` no trae usuarios.

Es **idempotente**: se puede volver a ejecutar y deja a los usuarios en el mismo
estado, con la contrasena que se indique.

Uso:

    python -m scripts.seed_usuarios
    python -m scripts.seed_usuarios --organizacion "Equipo de Validacion"
    python -m scripts.seed_usuarios --contrasena "una-clave-fuerte"

Sin `--contrasena` se genera una y se imprime al final.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

import httpx

from app.config import obtener_config
from scripts.bootstrap_admin import (
    BootstrapError,
    _crear_o_actualizar_usuario,
    _upsert_membresia,
    _upsert_organizacion,
    _upsert_perfil,
    generar_contrasena,
)

ORGANIZACION_POR_DEFECTO = "Validation Team"
DOMINIO = "example.test"
NOMBRES_ROL = {
    "admin": "Administrator",
    "analista": "Analyst",
    "auditor": "Auditor",
}
ALIAS_CORREO_ROL = {
    "admin": "administrator",
    "analista": "analyst",
    "auditor": "auditor",
}

# El correo del usuario sin perfil. Es el "anonimo" de la aplicacion: la
# autenticacion en Supabase funciona, pero el backend no lo reconoce.
CORREO_ANONIMO = f"no-profile@{DOMINIO}"
# El usuario con la cuenta desactivada.
CORREO_INACTIVO = f"inactivo@{DOMINIO}"
# El usuario con la cuenta suspendida en Supabase Auth.
CORREO_BLOQUEADO = f"bloqueado@{DOMINIO}"


@dataclass(frozen=True)
class UsuarioSembrado:
    """Un usuario creado, y lo que se espera al entrar con el."""

    correo: str
    rol: str | None
    que_pasa: str


def _roles_de_la_matriz(
    cliente: httpx.Client,
    url_base: str,
    llave_servicio: str,
) -> list[str]:
    """Los roles que define la matriz de permisos.

    Se leen de la base y no se fijan en el codigo: si mañana la matriz tiene un
    rol mas, el seeder lo siembra sin tocar nada.
    """
    url = f"{url_base}/rest/v1/roles"
    cabeceras = {
        "apikey": llave_servicio,
        "Authorization": f"Bearer {llave_servicio}",
    }
    respuesta = cliente.get(url, headers=cabeceras, params={"select": "clave", "order": "clave"})
    if respuesta.status_code != 200:
        raise BootstrapError(
            f"No se pudieron leer los roles: {respuesta.status_code} {respuesta.text}"
        )
    return [str(fila["clave"]) for fila in respuesta.json()]


def _borrar_perfil(
    cliente: httpx.Client,
    url_base: str,
    llave_servicio: str,
    usuario_id: str,
) -> None:
    """Deja al usuario sin perfil.

    El usuario anonimo se define por lo que **no** tiene: si una corrida
    anterior le dejo perfil, hay que quitarselo, o dejaria de ser anonimo.
    """
    url = f"{url_base}/rest/v1/perfiles?id=eq.{usuario_id}"
    cabeceras = {
        "apikey": llave_servicio,
        "Authorization": f"Bearer {llave_servicio}",
    }
    respuesta = cliente.delete(url, headers=cabeceras)
    if respuesta.status_code not in (200, 204):
        raise BootstrapError(
            f"No se pudo borrar el perfil: {respuesta.status_code} {respuesta.text}"
        )


def _bloquear_usuario(
    cliente: httpx.Client,
    url_base: str,
    llave_servicio: str,
    usuario_id: str,
) -> None:
    """Bloquea la cuenta en Supabase Auth.

    El bloqueo vive en `auth.users`, no en `perfiles`: es el propio Supabase Auth
    el que rechaza el login. Es el caso de SP-06, y es el que se ve en la
    aplicacion cuando alguien intenta entrar con una cuenta suspendida.
    """
    url = f"{url_base}/auth/v1/admin/users/{usuario_id}"
    cabeceras = {
        "apikey": llave_servicio,
        "Authorization": f"Bearer {llave_servicio}",
        "Content-Type": "application/json",
    }
    respuesta = cliente.put(
        url,
        headers=cabeceras,
        json={"ban_duration": "876000h"},
    )
    if respuesta.status_code not in (200, 204):
        raise BootstrapError(
            f"No se pudo bloquear la cuenta: {respuesta.status_code} {respuesta.text}"
        )


def ejecutar(organizacion: str, contrasena: str) -> list[UsuarioSembrado]:
    """Siembra los usuarios y devuelve lo que se creo."""
    config = obtener_config()
    url_base = config.supabase_url.rstrip("/")
    llave_servicio = config.supabase_service_role_key

    sembrados: list[UsuarioSembrado] = []

    with httpx.Client(timeout=30.0) as cliente:
        organizacion_id = _upsert_organizacion(cliente, url_base, llave_servicio, organizacion)

        for rol in _roles_de_la_matriz(cliente, url_base, llave_servicio):
            correo = f"{ALIAS_CORREO_ROL.get(rol, rol)}@{DOMINIO}"
            usuario_id, _ = _crear_o_actualizar_usuario(
                cliente, url_base, llave_servicio, correo, contrasena
            )
            _upsert_perfil(
                cliente,
                url_base,
                llave_servicio,
                usuario_id,
                correo,
                nombres=NOMBRES_ROL.get(rol, rol.replace("_", " ").title()),
                apellido_1="Test",
                apellido_2=None,
                rol=rol,
                activo=True,
                debe_cambiar_contrasena=False,
            )
            _upsert_membresia(
                cliente,
                url_base,
                llave_servicio,
                organizacion_id,
                usuario_id,
                rol=rol,
            )
            sembrados.append(
                UsuarioSembrado(
                    correo=correo,
                    rol=NOMBRES_ROL.get(rol, rol),
                    que_pasa=(
                        "Can sign in and access the features granted to the "
                        f"{NOMBRES_ROL.get(rol, rol)} role."
                    ),
                )
            )

        # El anonimo: entra en Auth, pero no tiene perfil.
        usuario_id, _ = _crear_o_actualizar_usuario(
            cliente, url_base, llave_servicio, CORREO_ANONIMO, contrasena
        )
        _borrar_perfil(cliente, url_base, llave_servicio, usuario_id)
        sembrados.append(
            UsuarioSembrado(
                correo=CORREO_ANONIMO,
                rol=None,
                que_pasa=(
                    "Can sign in, but the API returns 403 `perfil_inexistente` "
                    "because no profile exists (SP-07)."
                ),
            )
        )

        # El inactivo: tiene perfil, pero la cuenta esta desactivada.
        usuario_id, _ = _crear_o_actualizar_usuario(
            cliente, url_base, llave_servicio, CORREO_INACTIVO, contrasena
        )
        _upsert_perfil(
            cliente,
            url_base,
            llave_servicio,
            usuario_id,
            CORREO_INACTIVO,
            nombres="Inactive",
            apellido_1="Test",
            apellido_2=None,
            rol="analista",
            activo=False,
            debe_cambiar_contrasena=False,
        )
        _upsert_membresia(
            cliente,
            url_base,
            llave_servicio,
            organizacion_id,
            usuario_id,
            rol="analista",
        )
        sembrados.append(
            UsuarioSembrado(
                correo=CORREO_INACTIVO,
                rol="Analyst (inactive)",
                que_pasa=(
                    "Can authenticate with Supabase, but the backend denies access "
                    "because the account is inactive."
                ),
            )
        )

        # El bloqueado: la cuenta esta suspendida en Supabase Auth, asi que el
        # propio login se rechaza antes de que el backend vea el token.
        usuario_id, _ = _crear_o_actualizar_usuario(
            cliente, url_base, llave_servicio, CORREO_BLOQUEADO, contrasena
        )
        _upsert_perfil(
            cliente,
            url_base,
            llave_servicio,
            usuario_id,
            CORREO_BLOQUEADO,
            nombres="Blocked",
            apellido_1="Test",
            apellido_2=None,
            rol="analista",
            activo=True,
            debe_cambiar_contrasena=False,
        )
        _upsert_membresia(
            cliente,
            url_base,
            llave_servicio,
            organizacion_id,
            usuario_id,
            rol="analista",
        )
        _bloquear_usuario(cliente, url_base, llave_servicio, usuario_id)
        sembrados.append(
            UsuarioSembrado(
                correo=CORREO_BLOQUEADO,
                rol="Analyst (blocked)",
                que_pasa=(
                    "The account is suspended in Supabase Auth, so sign-in is "
                    "rejected before reaching the API (SP-06)."
                ),
            )
        )

    return sembrados


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed test users.")
    parser.add_argument(
        "--organizacion",
        default=ORGANIZACION_POR_DEFECTO,
        help="Organization that will contain the test users.",
    )
    parser.add_argument(
        "--contrasena",
        default=None,
        help="Password for all users. A random one is generated when omitted.",
    )
    argumentos = parser.parse_args()

    contrasena = argumentos.contrasena or generar_contrasena()
    try:
        sembrados = ejecutar(argumentos.organizacion, contrasena)
    except BootstrapError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print()
    print("Test users")
    print("===================")
    print()
    for usuario in sembrados:
        print(f"  {usuario.correo}")
        print(f"      role: {usuario.rol or 'no profile'}")
        print(f"      {usuario.que_pasa}")
        print()
    print(f"  password (all users): {contrasena}")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
