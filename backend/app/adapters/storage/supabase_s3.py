"""Presign direct uploads to Supabase Storage using its S3 protocol.

The user's JWT is the S3 session token, so Storage applies RLS.
Service S3 credentials are not used because they have global access and bypass RLS.
"""

from __future__ import annotations

from botocore.config import Config as BotocoreConfig  # type: ignore[import-untyped]
from botocore.session import get_session  # type: ignore[import-untyped]


class StorageS3Presigner:
    """Generate temporary PUT URLs constrained by the JWT session and RLS."""

    def __init__(
        self,
        endpoint_url: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        token_sesion: str,
    ) -> None:
        self._endpoint_url = endpoint_url
        self._region = region
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key
        self._token_sesion = token_sesion

    def crear_url_subida(
        self,
        bucket: str,
        ruta: str,
        expira_en: int,
    ) -> str:
        """Presign a PDF PUT; Storage validates the JWT and RLS when the URL is used."""
        if not 1 <= expira_en <= 900:
            raise ValueError("The upload URL cannot exceed 900 seconds")
        if not self._token_sesion:
            raise ValueError("The user JWT is required as the session token")

        cliente = get_session().create_client(
            "s3",
            endpoint_url=self._endpoint_url,
            region_name=self._region,
            aws_access_key_id=self._access_key_id,
            aws_secret_access_key=self._secret_access_key,
            aws_session_token=self._token_sesion,
            config=BotocoreConfig(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
            ),
        )
        return str(
            cliente.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": bucket,
                    "Key": ruta,
                    "ContentType": "application/pdf",
                },
                ExpiresIn=expira_en,
                HttpMethod="PUT",
            )
        )
