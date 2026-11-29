"""Presign de una subida directa, con la identidad RLS del usuario."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from app.adapters.storage.supabase_s3 import StorageS3Presigner


def test_presigna_put_con_ttl_y_token_de_sesion_del_usuario() -> None:
    token = "jwt-de-prueba"
    firmador = StorageS3Presigner(
        endpoint_url="http://127.0.0.1:54321/storage/v1/s3",
        region="local",
        access_key_id="stub",
        secret_access_key="clave-publica-de-prueba",
        token_sesion=token,
    )

    url = firmador.crear_url_subida(
        bucket="documentos",
        ruta="org/usuario/documento.pdf",
        expira_en=900,
    )

    consulta = parse_qs(urlparse(url).query)
    assert urlparse(url).path.endswith("/documentos/org/usuario/documento.pdf")
    assert consulta["X-Amz-Expires"] == ["900"]
    assert consulta["X-Amz-Security-Token"] == [token]
    assert "content-type" in consulta["X-Amz-SignedHeaders"][0]


def test_no_permite_ttl_mayor_a_quince_minutos() -> None:
    firmador = StorageS3Presigner(
        endpoint_url="http://127.0.0.1:54321/storage/v1/s3",
        region="local",
        access_key_id="stub",
        secret_access_key="clave-publica-de-prueba",
        token_sesion="jwt-de-prueba",
    )

    try:
        firmador.crear_url_subida(
            bucket="documentos",
            ruta="org/usuario/documento.pdf",
            expira_en=901,
        )
    except ValueError as error:
        assert "900" in str(error)
    else:
        raise AssertionError("El presign debe rechazar TTL mayor a 900 s")
