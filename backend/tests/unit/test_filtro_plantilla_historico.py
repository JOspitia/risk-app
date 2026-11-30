"""El filtro por plantilla incluye los analisis vigentes y los historicos."""

from __future__ import annotations

from uuid import UUID

import pytest

from app.adapters.supabase.documentos import DocumentoRepositorySupabase

PLANTILLA_ID = UUID("9f0c0000-0000-0000-0000-000000000000")
DOCUMENTO_ACTUAL = UUID("d1c00000-0000-0000-0000-000000000000")
DOCUMENTO_HISTORICO = UUID("d2c00000-0000-0000-0000-000000000000")


class ClienteDatosFalso:
    """Doble que conserva las filas separadas por tabla."""

    async def seleccionar(
        self,
        tabla: str,
        columnas: str,
        filtros: dict[str, str],
        *,
        limite: int | None = None,
    ) -> list[dict[str, str]]:
        assert columnas == "documento_id"
        assert filtros == {"plantilla_id": f"eq.{PLANTILLA_ID}"}
        assert limite == 1000
        if tabla == "analisis_documentos":
            return [{"documento_id": str(DOCUMENTO_ACTUAL)}]
        if tabla == "analisis_historial":
            return [
                {"documento_id": str(DOCUMENTO_HISTORICO)},
                {"documento_id": str(DOCUMENTO_ACTUAL)},
            ]
        raise AssertionError(f"Tabla inesperada: {tabla}")


@pytest.mark.asyncio
async def test_filtro_incluye_analisis_vigentes_e_historicos_sin_duplicar_documentos() -> None:
    repositorio = DocumentoRepositorySupabase(ClienteDatosFalso())  # type: ignore[arg-type]

    documentos = await repositorio._documentos_de_plantilla(PLANTILLA_ID)

    assert documentos == [DOCUMENTO_ACTUAL, DOCUMENTO_HISTORICO]
