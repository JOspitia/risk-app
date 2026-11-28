"""Adaptador de administracion de usuarios de Supabase.

**Este es el unico lugar del backend donde aparece la llave de servicio**
(`SKILL.md` 9.2, CA-08 de la HU-03). Junto con `scripts/bootstrap_admin.py`,
que es el equivalente por consola.

La excepcion es **estrecha y delimitada**:

- Solo habla con la API de administracion de Supabase Auth: crear cuentas,
  establecer credenciales, bloquear y desbloquear. **Nunca** lee ni escribe
  datos de negocio.
- Los datos de negocio (`perfiles`, `organizaciones_miembros`) se escriben
  con el **JWT del actor**, para que RLS filtre y la politica sea la que
  autoriza (`SKILL.md` 5.2).
- Ningun router de peticiones de usuario final lo alcanza sin el permiso
  `usuarios.gestionar`, y toda operacion queda en la bitacora.

**Por que la API de administracion y no un `insert` en `auth.users`.** Supabase
espera filas coordinadas en `auth.users` y `auth.identities`, con el formato
interno de GoTrue, y ese formato cambia entre versiones. La API de
administracion es la via soportada. Es lo mismo que hace
`scripts/bootstrap_admin.py`.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx

from app.config import Config
from app.domain.errors import CorreoDuplicadoError, ErrorInesperado

# La API de administracion de Supabase Auth.
RUTA_USUARIOS = "auth/v1/admin/users"
RUTA_ENLACES = "auth/v1/admin/generate_link"

# El codigo con el que la API de administracion responde que el correo ya
# esta registrado. Es el unico dato que se traduce a un error de dominio.
CODIGO_CORREO_EXISTENTE = "email_exists"

# La duracion del bloqueo de una cuenta. GoTrue no tiene un "desactivado":
# el bloqueo es lo que impide iniciar sesion, y `perfiles.activo` es lo que
# le quita los permisos a la sesion que ya estaba abierta.
DURACION_BLOQUEO = "876000h"

# El valor que levanta el bloqueo.
SIN_BLOQUEO = "none"


class AdministradorUsuariosSupabase:
    """Aprovisiona cuentas en Supabase Auth. Solo operaciones de aprovisionamiento."""

    def __init__(self, http: httpx.AsyncClient, config: Config) -> None:
        """El cliente HTTP del proceso y la configuracion del proyecto.

        La llave de servicio se lee **aqui**, no en el gestor de
        dependencias: este modulo es el unico que la nombra, y por eso se
        puede comprobar con el mismo rigor que el resto del codigo (CA-08).
        """
        self._http = http
        self._url = config.supabase_url.rstrip("/")
        self._llave = config.supabase_service_role_key

    async def crear(self, correo: str, contrasena_temporal: str) -> UUID:
        """Crea la cuenta con la credencial de un solo uso.

        La cuenta queda **confirmada**: la credencial del correo tiene que
        servir para entrar. Con la cuenta sin confirmar, Supabase responde
        "Email not confirmed" y la clave del correo no sirve de nada
        (supuesto 4 de la HU-03).
        """
        respuesta = await self._http.post(
            f"{self._url}/{RUTA_USUARIOS}",
            headers=self._cabeceras(),
            json={
                "email": correo,
                "password": contrasena_temporal,
                "email_confirm": True,
            },
        )
        if respuesta.status_code == 422 and _codigo_de(respuesta) == CODIGO_CORREO_EXISTENTE:
            raise CorreoDuplicadoError()
        if respuesta.status_code not in (200, 201):
            raise ErrorInesperado(
                detalle=f"No se pudo crear la cuenta: {respuesta.status_code}",
            )
        return UUID(str(respuesta.json()["id"]))

    async def existe(self, usuario_id: UUID) -> bool:
        """Si la cuenta existe en el proveedor de identidad."""
        respuesta = await self._http.get(
            f"{self._url}/{RUTA_USUARIOS}/{usuario_id}",
            headers=self._cabeceras(),
        )
        if respuesta.status_code == 200:
            return True
        if respuesta.status_code == 404:
            return False
        raise ErrorInesperado(
            detalle=f"No se pudo consultar la cuenta: {respuesta.status_code}",
        )

    async def enlace_de_confirmacion(self, correo: str) -> str:
        """El enlace con el que el usuario confirma su clave.

        Es un enlace de tipo *recovery*: el usuario confirma la clave, no se
        da de alta. Los enlaces de alta o de acceso magico autentican al
        usuario en un paso, y entonces la credencial temporal sobra (supuesto
        4 de la HU-03).
        """
        respuesta = await self._http.post(
            f"{self._url}/{RUTA_ENLACES}",
            headers=self._cabeceras(),
            json={"type": "recovery", "email": correo},
        )
        if respuesta.status_code != 200:
            raise ErrorInesperado(
                detalle=f"No se pudo generar el enlace de confirmacion: {respuesta.status_code}",
            )
        enlace = respuesta.json().get("action_link")
        if not isinstance(enlace, str) or not enlace:
            raise ErrorInesperado(detalle="El enlace de confirmacion vino vacio")
        return enlace

    async def establecer_contrasena(self, usuario_id: UUID, contrasena: str) -> None:
        """Reemplaza la credencial de la cuenta."""
        respuesta = await self._http.put(
            f"{self._url}/{RUTA_USUARIOS}/{usuario_id}",
            headers=self._cabeceras(),
            json={"password": contrasena, "email_confirm": True},
        )
        if respuesta.status_code not in (200, 204):
            raise ErrorInesperado(
                detalle=f"No se pudo establecer la credencial: {respuesta.status_code}",
            )

    async def desactivar(self, usuario_id: UUID) -> None:
        """Impide que la cuenta inicie sesion."""
        await self._bloquear(usuario_id, DURACION_BLOQUEO)

    async def reactivar(self, usuario_id: UUID) -> None:
        """Devuelve la cuenta a un estado en el que puede iniciar sesion."""
        await self._bloquear(usuario_id, SIN_BLOQUEO)

    async def eliminar(self, usuario_id: UUID) -> None:
        """Borra la cuenta. Solo se usa para compensar un alta incompleta."""
        respuesta = await self._http.delete(
            f"{self._url}/{RUTA_USUARIOS}/{usuario_id}",
            headers=self._cabeceras(),
        )
        if respuesta.status_code not in (200, 204, 404):
            raise ErrorInesperado(
                detalle=f"No se pudo borrar la cuenta: {respuesta.status_code}",
            )

    async def _bloquear(self, usuario_id: UUID, duracion: str) -> None:
        respuesta = await self._http.put(
            f"{self._url}/{RUTA_USUARIOS}/{usuario_id}",
            headers=self._cabeceras(),
            json={"ban_duration": duracion},
        )
        if respuesta.status_code not in (200, 204):
            raise ErrorInesperado(
                detalle=f"No se pudo cambiar el estado de la cuenta: {respuesta.status_code}",
            )

    def _cabeceras(self) -> dict[str, str]:
        """Las cabeceras de la peticion: la llave de servicio vive aqui.

        La peticion va **al dominio de Auth**, no a `rest/v1`: por eso la URL
        es absoluta y no la resuelve el `base_url` del cliente de datos.
        """
        return {
            "apikey": self._llave,
            "Authorization": f"Bearer {self._llave}",
            "Content-Type": "application/json",
        }


def _codigo_de(respuesta: httpx.Response) -> str:
    """El codigo de error de la API de administracion, si lo hay."""
    try:
        cuerpo: Any = respuesta.json()
    except ValueError:
        return ""
    if not isinstance(cuerpo, dict):
        return ""
    return str(cuerpo.get("error_code", ""))
