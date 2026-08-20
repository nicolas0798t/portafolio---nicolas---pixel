"""Evidence search, provenance and ingestion behaviour (mock providers only)."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import UserRole
from tests.conftest import auth_headers, create_user


async def _researcher_headers(
    client: AsyncClient, session: AsyncSession
) -> dict[str, str]:
    await create_user(session, email="research@medvanta.dev", role=UserRole.RESEARCHER)
    return await auth_headers(client, "research@medvanta.dev")


async def test_search_returns_documents_with_full_provenance(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _researcher_headers(client, session)
    response = await client.get(
        "/api/v1/evidence/search",
        params={"query": "fever headache rash"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    results = body["data"]["results"]
    assert results
    for result in results:
        assert result["source"]
        assert result["identifier"]
        # A URL is only present when the provider supplied one; it is never built.
        assert result["url"] is None or result["url"].startswith("http")
        assert result["evidence_strength"]
    assert body["meta"]["total"] >= len(results)
    assert body["data"]["normalized_query"]["clinical_findings"]


async def test_search_requires_authentication(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/evidence/search", params={"query": "fever headache rash"}
    )
    assert response.status_code == 401


async def test_document_detail_and_sources_expose_the_evidence_chain(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _researcher_headers(client, session)
    search = await client.get(
        "/api/v1/evidence/search",
        params={"query": "fever headache rash"},
        headers=headers,
    )
    document_id = search.json()["data"]["results"][0]["id"]

    detail = await client.get(f"/api/v1/evidence/{document_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    document = detail.json()["data"]
    assert document["content_hash"]
    assert document["retrieved_at"]
    assert document["license"] is not None

    sources = await client.get(f"/api/v1/evidence/{document_id}/sources", headers=headers)
    assert sources.status_code == 200
    provenance = sources.json()["data"]
    assert provenance
    for entry in provenance:
        assert entry["source"]
        assert entry["source_id"]
        assert entry["excerpt"]
        assert entry["retrieved_at"]


async def test_unknown_document_returns_document_not_found(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _researcher_headers(client, session)
    response = await client.get(
        "/api/v1/evidence/00000000-0000-0000-0000-000000000000", headers=headers
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


async def test_repeated_search_does_not_duplicate_documents(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _researcher_headers(client, session)
    params = {"query": "fever headache rash"}
    first = await client.get("/api/v1/evidence/search", params=params, headers=headers)
    second = await client.get("/api/v1/evidence/search", params=params, headers=headers)
    first_ids = {result["id"] for result in first.json()["data"]["results"]}
    second_ids = {result["id"] for result in second.json()["data"]["results"]}
    assert first_ids == second_ids
