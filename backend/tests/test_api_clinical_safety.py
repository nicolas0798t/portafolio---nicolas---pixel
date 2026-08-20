"""Safety tests: no evidence -> no claim, and no diagnosis is ever confirmed."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import UserRole
from tests.conftest import auth_headers, create_user

CRITICAL_QUERY = "fever headache rash"


async def _headers(client: AsyncClient, session: AsyncSession) -> dict[str, str]:
    await create_user(session, email="clinician@medvanta.dev", role=UserRole.PHYSICIAN)
    return await auth_headers(client, "clinician@medvanta.dev")


def _assert_safety(payload: dict[str, object]) -> None:
    safety = payload["safety"]
    assert safety["response_type"] == "CLINICAL_DECISION_SUPPORT"
    assert safety["diagnosis_confirmed"] is False
    assert safety["requires_physician_assessment"] is True
    assert "Research / Development Environment" in safety["environment"]


async def test_analyze_returns_grounded_evidence_with_citations(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _headers(client, session)
    response = await client.post(
        "/api/v1/clinical/analyze", json={"query": CRITICAL_QUERY}, headers=headers
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    _assert_safety(data)
    assert data["findings"] == ["fever", "headache", "rash"]
    assert data["citations"]
    for citation in data["citations"]:
        assert citation["source_name"]
        assert citation["identifier"]
        assert citation["excerpt"]
    assert "diagnosis" not in data


async def test_analyze_without_evidence_returns_insufficient_evidence(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _headers(client, session)
    response = await client.post(
        "/api/v1/clinical/analyze",
        json={"query": "qwertypathy zzzyxosis", "sources": ["pubmed"]},
        headers=headers,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INSUFFICIENT_EVIDENCE"


async def test_differential_uses_evidence_match_score_not_probability(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _headers(client, session)
    # The evidence must be ingested before a differential can be built.
    await client.get(
        "/api/v1/evidence/search", params={"query": CRITICAL_QUERY}, headers=headers
    )
    response = await client.post(
        "/api/v1/clinical/differential",
        json={"findings": ["fever", "headache", "rash"]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    _assert_safety(data)
    assert data["differential"]
    for item in data["differential"]:
        assert "diagnosis_probability" not in item
        assert 0.0 <= item["evidence_match_score"] <= 1.0
        assert item["evidence_strength"]
        assert item["matching_findings"]
        assert item["citations"]
    assert any("professional" in warning.lower() for warning in data["warnings"])


async def test_comparison_reports_evidence_per_finding(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _headers(client, session)
    await client.get(
        "/api/v1/evidence/search", params={"query": CRITICAL_QUERY}, headers=headers
    )
    differential = await client.post(
        "/api/v1/clinical/differential",
        json={"findings": ["fever", "headache", "rash"]},
        headers=headers,
    )
    conditions = [
        item["condition"] for item in differential.json()["data"]["differential"][:2]
    ]
    if len(conditions) < 2:
        return
    response = await client.post(
        "/api/v1/clinical/compare",
        json={"conditions": conditions, "findings": ["fever", "rash"]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    _assert_safety(data)
    assert data["findings"]
    for row in data["findings"]:
        assert set(row["conditions"]) == set(conditions)


async def test_invalid_query_is_rejected(
    client: AsyncClient, session: AsyncSession
) -> None:
    headers = await _headers(client, session)
    response = await client.post(
        "/api/v1/clinical/analyze", json={"query": "  "}, headers=headers
    )
    assert response.status_code in (400, 422)
    assert response.json()["error"]["code"] == "INVALID_QUERY"
