"""Presign a direct upload with the user's RLS identity."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from app.adapters.storage.supabase_s3 import StorageS3Presigner


def test_presigns_put_with_ttl_and_users_session_token() -> None:
    token = "test-jwt"
    presigner = StorageS3Presigner(
        endpoint_url="http://127.0.0.1:54321/storage/v1/s3",
        region="local",
        access_key_id="stub",
        secret_access_key="test-public-access-key",
        session_token=token,
    )

    url = presigner.create_upload_url(
        bucket="documents",
        route="org/user/document.pdf",
        expires_in=900,
    )

    query = parse_qs(urlparse(url).query)
    assert urlparse(url).path.endswith("/documents/org/user/document.pdf")
    assert query["X-Amz-Expires"] == ["900"]
    assert query["X-Amz-Security-Token"] == [token]
    assert "content-type" in query["X-Amz-SignedHeaders"][0]


def test_rejects_ttl_greater_than_fifteen_minutes() -> None:
    presigner = StorageS3Presigner(
        endpoint_url="http://127.0.0.1:54321/storage/v1/s3",
        region="local",
        access_key_id="stub",
        secret_access_key="test-public-access-key",
        session_token="test-jwt",
    )

    try:
        presigner.create_upload_url(
            bucket="documents",
            route="org/user/document.pdf",
            expires_in=901,
        )
    except ValueError as error:
        assert "900" in str(error)
    else:
        raise AssertionError("Presigning must reject a TTL greater than 900 seconds")
