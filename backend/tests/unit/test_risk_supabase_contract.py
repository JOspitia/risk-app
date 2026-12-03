import httpx
import pytest

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.risks import RISK_COLUMNS, RiskRepositorySupabase


@pytest.mark.asyncio
async def test_risk_adapter_uses_english_postgrest_projection_and_maps_domain_fields() -> None:
    row = {
        "id": "00000000-0000-0000-0000-000000000001",
        "document_id": "00000000-0000-0000-0000-000000000002",
        "analysis_id": "00000000-0000-0000-0000-000000000003",
        "key": "risk-1",
        "title": "Finding",
        "data": {"code": "C.1"},
        "status": "open",
        "documents": {
            "file_name": "report.pdf",
            "service": "Billing",
            "service_version": "2.1",
        },
    }
    requests: list[httpx.Request] = []

    def response(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=[row], headers={"content-range": "0-0/1"})

    http = httpx.AsyncClient(
        base_url="https://example.supabase.co/rest/v1/",
        headers={"apikey": "public"},
        transport=httpx.MockTransport(response),
    )
    repository = RiskRepositorySupabase(DataClient(http=http, token="user-jwt"))

    rows, total = await repository.list_risks({"status": "eq.open"}, 1, 20)

    query = dict(requests[0].url.params)
    assert requests[0].url.path.endswith("/risks")
    assert query["status"] == "eq.open"
    assert query["select"] == RISK_COLUMNS
    assert "analysis_id" in RISK_COLUMNS and "analisis_id" not in RISK_COLUMNS
    assert "documents!inner(file_name,service,service_version" in RISK_COLUMNS
    assert query["order"] == "updated_at.desc"
    assert total == 1
    assert rows[0]["analysis_id"] == "00000000-0000-0000-0000-000000000003"
    assert rows[0]["status"] == "open"
    assert rows[0]["documents"]["service"] == "Billing"
