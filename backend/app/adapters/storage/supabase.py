"""Adaptador de Storage para metadatos y descargas firmadas."""

from __future__ import annotations

from typing import Any

import httpx

from app.domain.errors import (
    ErrorDominio,
    NoEncontradoError,
    ProhibidoError,
    ServicioNoDisponibleError,
)

BUCKET_DOCUMENTOS = "documentos"


class ArchivoPrivadoSupabase:
    """Usa la sesion del usuario y conserva RLS en cada operacion de Storage."""

    def __init__(
        self,
        supabase_url: str,
        anon_key: str,
        token: str,
        url_public: str | None = None,
        transporte: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._storage_url = f"{supabase_url.rstrip('/')}/storage/v1/"
        # La URL firmada se la lleva el navegador, asi que tiene que ser la
        # **publica**: dentro de un contenedor, `host.docker.internal` no
        # resuelve en el navegador y la peticion falla con "Failed to fetch".
        self._storage_url_publica = f"{(url_public or supabase_url).rstrip('/')}/storage/v1/"
        self._cabeceras = {
            "apikey": anon_key,
            "Authorization": f"Bearer {token}",
        }
        # El transporte se puede inyectar (como el cliente HTTP de la API):
        # asi las pruebas pueden interceptar Storage sin abrir un socket.
        self._transporte = transporte

    async def metadatos(self, ruta: str) -> tuple[int, str]:
        """Los metadatos reales del objeto: tamano y tipo.

        El objeto puede no existir todavia: la subida fallo y el documento
        quedo registrado sin archivo (SP-04). Eso es 404, no un fallo del
        servicio.
        """
        cuerpo = await self._pedir(
            "GET",
            f"object/info/{BUCKET_DOCUMENTOS}/{ruta}",
            sin_archivo="El archivo aun no existe en Storage",
        )
        tipo = cuerpo.get("content_type", cuerpo.get("contentType"))
        tamano = cuerpo.get("size")
        if not isinstance(tamano, int) or not isinstance(tipo, str):
            raise ServicioNoDisponibleError("Storage devolvio metadatos incompletos")
        return tamano, tipo

    async def url_descarga(self, ruta: str, expira_en: int) -> str:
        """La URL firmada de descarga, con TTL en segundos.

        Si el objeto no esta en Storage, la respuesta es 404 con el mensaje
        de SP-08: el documento no tiene archivo archivado.
        """
        cuerpo = await self._pedir(
            "POST",
            f"object/sign/{BUCKET_DOCUMENTOS}/{ruta}",
            cuerpo={"expiresIn": expira_en},
            sin_archivo="Este documento no tiene archivo archivado",
        )
        signed_url = cuerpo.get("signedURL")
        if not isinstance(signed_url, str):
            raise ServicioNoDisponibleError("Storage no devolvio una URL firmada")
        url = httpx.URL(f"{self._storage_url_publica.rstrip('/')}{signed_url}")
        return str(url.copy_add_param("download", ""))

    async def eliminar(self, ruta: str) -> None:
        """Elimina un objeto con el JWT del actor y RLS de Storage."""
        await self._pedir(
            "DELETE",
            f"object/{BUCKET_DOCUMENTOS}",
            cuerpo={"prefixes": [ruta]},
        )

    async def _pedir(
        self,
        metodo: str,
        ruta: str,
        cuerpo: dict[str, Any] | None = None,
        sin_archivo: str = "El archivo no existe en Storage",
    ) -> dict[str, Any]:
        """Una peticion a Storage, con la traduccion de sus errores.

        Storage responde **400** a casi todo y deja el estado real en el
        cuerpo, en `statusCode`: un objeto que no existe (404) y un token
        que no alcanza (403) llegan los dos como 400. Sin leer esa
        cabecera, los dos se responderian 503 y el 404 de SP-08 se
        perderia.

        Cada fallo conserva su semantica: 404 es `NoEncontradoError`, 401 y
        403 son `ProhibidoError`, y un 5xx o un fallo de red es
        `ServicioNoDisponibleError`. Un error de dominio nunca se
        reenvuelve en uno generico (`SKILL.md` 12.6).
        """
        try:
            async with httpx.AsyncClient(
                base_url=self._storage_url,
                timeout=15.0,
                transport=self._transporte,
            ) as cliente:
                respuesta = await cliente.request(
                    metodo,
                    ruta,
                    json=cuerpo,
                    headers=self._cabeceras,
                )
        except httpx.HTTPError as error:
            raise ServicioNoDisponibleError("El almacenamiento no respondio") from error
        if respuesta.status_code >= 400:
            raise _error_de_storage(respuesta, sin_archivo)
        return _cuerpo(respuesta)


def _cuerpo(respuesta: httpx.Response) -> dict[str, Any]:
    """El cuerpo de la respuesta de Storage, si es un JSON."""
    try:
        cuerpo = respuesta.json()
    except ValueError:
        return {}
    return cuerpo if isinstance(cuerpo, dict) else {}


def _estado_de_storage(respuesta: httpx.Response) -> int:
    """El estado que Storage quiere decir.

    El HTTP es 400 para casi todo; el estado real viaja en el cuerpo, en
    `statusCode`.
    """
    cuerpo = _cuerpo(respuesta)
    try:
        return int(cuerpo["statusCode"])
    except KeyError, TypeError, ValueError:
        return respuesta.status_code


def _error_de_storage(respuesta: httpx.Response, sin_archivo: str) -> ErrorDominio:
    """El error de dominio que corresponde al fallo de Storage."""
    estado = _estado_de_storage(respuesta)
    if estado == 404:
        return NoEncontradoError(sin_archivo)
    if estado in (401, 403):
        return ProhibidoError("El token del usuario no alcanza el archivo privado")
    return ServicioNoDisponibleError("El almacenamiento no esta disponible")
