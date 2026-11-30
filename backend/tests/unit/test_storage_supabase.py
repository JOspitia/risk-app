"""El adaptador de Storage: cada fallo conserva su semantica (D4).

Storage responde **400** a casi todo y deja el estado real en el cuerpo, en
`statusCode`. Sin leer esa cabecera, un objeto que no existe (404) y un token
que no alcanza (403) llegan los dos como 400, y el adaptador no puede
distinguirlos: lo que sale de ahi es un 503 que disimula los dos.

| Fallo | Error de dominio | Status |
|---|---|---|
| el objeto no existe | `NoEncontradoError` | 404 |
| el token no alcanza (401 o 403) | `ProhibidoError` | 403 |
| 5xx o fallo de red | `ServicioNoDisponibleError` | 503 |
"""

from __future__ import annotations

import httpx
import pytest

from app.adapters.storage.supabase import ArchivoPrivadoSupabase
from app.domain.errors import (
    NoEncontradoError,
    ProhibidoError,
    ServicioNoDisponibleError,
)

pytestmark = pytest.mark.unit

URL = "https://ejemplo.supabase.co"
RUTA = "c41a0000-0000-4000-8000-000000000001/3ad2a179-04be-4023-86ff-9bfb0660adf7/x.pdf"


def _adaptador(respuesta: httpx.Response | Exception) -> ArchivoPrivadoSupabase:
    """El adaptador con el transporte interceptado: no hay red."""
    if isinstance(respuesta, Exception):

        def _falla(peticion: httpx.Request) -> httpx.Response:
            raise respuesta

    else:

        def _falla(peticion: httpx.Request) -> httpx.Response:
            return respuesta

    return ArchivoPrivadoSupabase(
        supabase_url=URL,
        anon_key="pub",
        token="el-jwt",
        transporte=httpx.MockTransport(_falla),
    )


def _de_storage(estado: int, mensaje: str = "fallo") -> httpx.Response:
    """La respuesta que da Storage: HTTP 400 y el estado real en el cuerpo."""
    return httpx.Response(
        400,
        json={"statusCode": str(estado), "error": "x", "message": mensaje},
    )


class TestMetadatos:
    """Los metadatos reales del objeto."""

    async def test_devuelve_el_tamano_y_el_tipo(self) -> None:
        adaptador = _adaptador(
            httpx.Response(200, json={"size": 256, "content_type": "application/pdf"}),
        )
        assert await adaptador.metadatos(RUTA) == (256, "application/pdf")

    async def test_un_objeto_inexistente_es_404(self) -> None:
        """El objeto puede no existir: la subida fallo (SP-04)."""
        adaptador = _adaptador(_de_storage(404, "Object not found"))
        with pytest.raises(NoEncontradoError) as excepcion:
            await adaptador.metadatos(RUTA)
        assert excepcion.value.status_http == 404

    async def test_un_token_que_no_alcanza_es_403(self) -> None:
        adaptador = _adaptador(_de_storage(403, "Unauthorized"))
        with pytest.raises(ProhibidoError) as excepcion:
            await adaptador.metadatos(RUTA)
        assert excepcion.value.status_http == 403

    async def test_un_error_del_servidor_es_503(self) -> None:
        adaptador = _adaptador(httpx.Response(500, text="boom"))
        with pytest.raises(ServicioNoDisponibleError) as excepcion:
            await adaptador.metadatos(RUTA)
        assert excepcion.value.status_http == 503

    async def test_un_fallo_de_red_es_503(self) -> None:
        adaptador = _adaptador(httpx.ConnectError("no hay red"))
        with pytest.raises(ServicioNoDisponibleError):
            await adaptador.metadatos(RUTA)


class TestUrlDeDescarga:
    """La URL firmada de descarga."""

    async def test_devuelve_la_url_con_el_parametro_de_descarga(self) -> None:
        adaptador = _adaptador(
            httpx.Response(200, json={"signedURL": "/object/sign/documentos/x.pdf?token=abc"}),
        )
        url = await adaptador.url_descarga(RUTA, 3600)
        assert url.startswith(f"{URL}/storage/v1/object/sign/documentos/x.pdf")
        assert "download" in url

    async def test_la_url_firmada_usa_la_direccion_publica(self) -> None:
        """La URL se la lleva el navegador: tiene que ser la publica.

        Dentro de un contenedor, `host.docker.internal` no resuelve en el
        navegador: la peticion falla con "Failed to fetch".
        """
        adaptador = ArchivoPrivadoSupabase(
            supabase_url="http://host.docker.internal:54321",
            anon_key="pub",
            token="el-jwt",
            url_public="http://127.0.0.1:54321",
            transporte=httpx.MockTransport(
                lambda _peticion: httpx.Response(
                    200,
                    json={"signedURL": "/object/sign/documentos/x.pdf?token=abc"},
                )
            ),
        )
        url = await adaptador.url_descarga(RUTA, 3600)
        assert url.startswith(
            "http://127.0.0.1:54321/storage/v1/object/sign/documentos/x.pdf"
        )
        assert "host.docker.internal" not in url

    async def test_un_objeto_inexistente_es_404_con_el_mensaje_de_sp08(self) -> None:
        """SP-08: el documento no tiene archivo archivado."""
        adaptador = _adaptador(_de_storage(404, "Object not found"))
        with pytest.raises(NoEncontradoError) as excepcion:
            await adaptador.url_descarga(RUTA, 3600)
        assert excepcion.value.status_http == 404
        assert excepcion.value.mensaje == "Este documento no tiene archivo archivado"

    async def test_un_token_que_no_alcanza_es_403(self) -> None:
        adaptador = _adaptador(_de_storage(401, "Invalid Compact JWS"))
        with pytest.raises(ProhibidoError) as excepcion:
            await adaptador.url_descarga(RUTA, 3600)
        assert excepcion.value.status_http == 403

    async def test_un_error_del_servidor_es_503(self) -> None:
        adaptador = _adaptador(httpx.Response(502, text="bad gateway"))
        with pytest.raises(ServicioNoDisponibleError):
            await adaptador.url_descarga(RUTA, 3600)

    async def test_un_fallo_de_red_es_503(self) -> None:
        adaptador = _adaptador(httpx.ReadTimeout("tarde demais"))
        with pytest.raises(ServicioNoDisponibleError):
            await adaptador.url_descarga(RUTA, 3600)


class TestEliminar:
    """El borrado va por el endpoint de objetos con el JWT del actor."""

    async def test_envia_la_ruta_en_prefixes_y_conserva_el_jwt(self) -> None:
        peticiones: list[httpx.Request] = []

        def _capturar(peticion: httpx.Request) -> httpx.Response:
            peticiones.append(peticion)
            return httpx.Response(200, json={"message": "Successfully deleted"})

        adaptador = ArchivoPrivadoSupabase(
            supabase_url=URL,
            anon_key="pub",
            token="el-jwt",
            transporte=httpx.MockTransport(_capturar),
        )

        await adaptador.eliminar(RUTA)

        assert peticiones[0].method == "DELETE"
        assert str(peticiones[0].url).endswith("/storage/v1/object/documentos")
        assert peticiones[0].headers["authorization"] == "Bearer el-jwt"
        assert peticiones[0].headers["apikey"] == "pub"
        assert peticiones[0].read() == f'{{"prefixes":["{RUTA}"]}}'.encode()

    async def test_objeto_ausente_se_mapea_a_404(self) -> None:
        adaptador = _adaptador(_de_storage(404, "Object not found"))

        with pytest.raises(NoEncontradoError):
            await adaptador.eliminar(RUTA)


class TestPeticion:
    """La peticion a Storage lleva el JWT del usuario."""

    async def test_la_credencial_es_el_token_del_usuario(self) -> None:
        peticiones: list[httpx.Request] = []

        def _capturar(peticion: httpx.Request) -> httpx.Response:
            peticiones.append(peticion)
            return httpx.Response(200, json={"size": 1, "content_type": "application/pdf"})

        adaptador = ArchivoPrivadoSupabase(
            supabase_url=URL,
            anon_key="pub",
            token="el-jwt",
            transporte=httpx.MockTransport(_capturar),
        )
        await adaptador.metadatos(RUTA)

        assert peticiones[0].headers["authorization"] == "Bearer el-jwt"
        assert peticiones[0].headers["apikey"] == "pub"
