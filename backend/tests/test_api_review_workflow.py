"""Physician validation workflow, claim provenance, conflicts and reports."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import UserRole
from tests.conftest import auth_headers, create_user


async def _seed_evidence(client: AsyncClient, headers: dict[str, str]) -> None:
    await client.get(
        "/api/v1/evidence/search",
        params={"query": "fever headache rash"},
        headers=headers,
    )


async def _first_claim_id(client: AsyncClient, headers: dict[str, str]) -> str:
    response = await client.get("/api/v1/claims", headers=headers)
    assert response.status_code == 200, response.text
    claims = response.json()["data"]
    assert claims
    return claims[0]["id"]


async def test_every_claim_keeps_traceable_evidence(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(session, email="reader@medvanta.dev", role=UserRole.RESEARCHER)
    headers = await auth_headers(client, "reader@medvanta.dev")
    await _seed_evidence(client, headers)

    claim_id = await _first_claim_id(client, headers)
    detail = await client.get(f"/api/v1/claims/{claim_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    data = detail.json()["data"]
    assert data["evidence"], "a claim must never exist without evidence"
    assert data["citations"]
    for citation in data["citations"]:
        assert citation["source_name"]
        assert citation["identifier"]
        assert citation["excerpt"]
    assert data["score_explanation"]


async def test_unverified_physician_cannot_validate_a_claim(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(
        session,
        email="pending@medvanta.dev",
        role=UserRole.PHYSICIAN,
        verified_physician=False,
    )
    headers = await auth_headers(client, "pending@medvanta.dev")
    await _seed_evidence(client, headers)
    claim_id = await _first_claim_id(client, headers)

    response = await client.post(
        f"/api/v1/claims/{claim_id}/review",
        json={"decision": "APPROVE", "comment": "Looks fine"},
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PHYSICIAN_VERIFICATION_REQUIRED"


async def test_non_physician_user_cannot_validate_a_claim(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(session, email="analyst@medvanta.dev", role=UserRole.RESEARCHER)
    headers = await auth_headers(client, "analyst@medvanta.dev")
    await _seed_evidence(client, headers)
    claim_id = await _first_claim_id(client, headers)

    response = await client.post(
        f"/api/v1/claims/{claim_id}/review",
        json={"decision": "APPROVE"},
        headers=headers,
    )
    assert response.status_code in (403,)
    assert response.json()["error"]["code"] in {
        "PHYSICIAN_VERIFICATION_REQUIRED",
        "FORBIDDEN",
    }


async def test_verified_physician_validates_and_history_is_immutable(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(
        session,
        email="verified@medvanta.dev",
        role=UserRole.PHYSICIAN,
        verified_physician=True,
    )
    headers = await auth_headers(client, "verified@medvanta.dev")
    await _seed_evidence(client, headers)
    claim_id = await _first_claim_id(client, headers)

    response = await client.post(
        f"/api/v1/claims/{claim_id}/review",
        json={"decision": "APPROVE", "comment": "Evidence reviewed"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    event = response.json()["data"]
    assert event["new_status"] == "VALIDATED"
    assert event["previous_status"] != "VALIDATED"

    detail = await client.get(f"/api/v1/claims/{claim_id}", headers=headers)
    assert detail.json()["data"]["status"] == "VALIDATED"

    history = await client.get(f"/api/v1/claims/{claim_id}/history", headers=headers)
    assert len(history.json()["data"]) == 1

    # A validated claim is no longer reviewable; the history is never rewritten.
    repeat = await client.post(
        f"/api/v1/claims/{claim_id}/review",
        json={"decision": "REJECT"},
        headers=headers,
    )
    assert repeat.status_code == 403
    assert repeat.json()["error"]["code"] == "VALIDATION_NOT_ALLOWED"


async def test_review_queue_is_available_to_reviewers(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(
        session,
        email="queue@medvanta.dev",
        role=UserRole.REVIEWER,
        verified_physician=True,
    )
    headers = await auth_headers(client, "queue@medvanta.dev")
    await _seed_evidence(client, headers)
    response = await client.get("/api/v1/reviews/queue", headers=headers)
    assert response.status_code == 200
    assert "total" in response.json()["meta"]


async def test_report_stores_an_immutable_evidence_snapshot(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(session, email="author@medvanta.dev", role=UserRole.PHYSICIAN)
    headers = await auth_headers(client, "author@medvanta.dev")
    await _seed_evidence(client, headers)

    response = await client.post(
        "/api/v1/reports",
        json={"clinical_question": "fever headache rash"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    report = response.json()["data"]
    assert report["version"] == 1
    assert report["evidence_snapshot"]
    assert report["sections"]
    # Reproducibility: the report records how it was generated.
    assert report["generation_metadata"]["prompt_version"]
    assert report["generation_metadata"]["model"]

    fetched = await client.get(f"/api/v1/reports/{report['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["data"]["evidence_snapshot"] == report["evidence_snapshot"]


async def test_knowledge_graph_entries_expose_their_evidence(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(session, email="graph@medvanta.dev", role=UserRole.RESEARCHER)
    headers = await auth_headers(client, "graph@medvanta.dev")
    await _seed_evidence(client, headers)

    listing = await client.get("/api/v1/knowledge", headers=headers)
    assert listing.status_code == 200, listing.text
    concepts = listing.json()["data"]
    assert concepts

    concept_id = concepts[0]["id"]
    evidence = await client.get(
        f"/api/v1/knowledge/{concept_id}/evidence", headers=headers
    )
    assert evidence.status_code == 200
