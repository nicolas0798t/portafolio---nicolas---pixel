# MEDVANTA — Backend & Medical Evidence Intelligence Engine

**Clinical Evidence Intelligence — Search. Verify. Compare. Validate.**

> **Research / Development Environment.** MEDVANTA is not a clinically certified
> product and is not an "AI doctor". It retrieves, structures, compares, cites and
> supports the physician validation of biomedical evidence. Every output is
> clinical decision support and requires assessment by a qualified healthcare
> professional. The system stores **no patient-identifiable data**.

## Safety rules enforced by the code

| Rule | Where |
| --- | --- |
| No evidence → no claim (`INSUFFICIENT_EVIDENCE`) | `app/clinical/`, `app/services/clinical_service.py` |
| No source → no medical fact (full provenance chain) | `app/models/claim.py`, `app/evidence/citations.py` |
| AI is not a source of truth (grounding + citation validation) | `app/evidence/grounding.py`, `app/providers/llm/` |
| Diagnosis safety (`diagnosis_confirmed: false`) | `app/schemas/clinical.py` |
| Only verified physicians validate claims | `app/validation/review_service.py` |
| Licenses are never inferred | `app/ingestion/license_policy.py` |

Differential ranking exposes `evidence_match_score` (strength of retrieved
evidence) and never a `diagnosis_probability`.

## Stack

Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, PostgreSQL 16
with pgvector, Redis, Celery, httpx, lxml, Argon2, PyJWT, pytest, Ruff, Docker.

## Layout

```
app/
  api/          routers, dependencies, middleware (rate limit, secure headers, request IDs)
  core/         config, security, logging, exceptions, cache
  db/           engine/session, base metadata, portable column types
  models/       SQLAlchemy models (users, documents, concepts, claims, reviews, audit…)
  schemas/      Pydantic v2 request/response contracts
  repositories/ data access
  services/     evidence, clinical, knowledge, report orchestration
  providers/    evidence providers (real + mock), embeddings, LLM, reranker
  ingestion/    validate → normalize → license → dedupe → parse → chunk → entities → claims → embed
  search/       query normalization, lexical (FTS), semantic (pgvector), hybrid, reranking
  clinical/     lexicon, entity extraction, differential and comparison engines
  evidence/     scoring, conflict detection, citations, grounding validator, evidence pack
  validation/   physician review workflow and immutable validation events
  reports/      versioned reports with evidence snapshots
  audit/        audit logging
  workers/      Celery app, background jobs and beat schedule
```

## Setup (local)

```bash
cd backend
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
```

Start PostgreSQL (pgvector) and Redis — either your own instances or:

```bash
docker compose up -d postgres redis
```

Run migrations and the API:

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

Background jobs:

```bash
celery -A app.workers.celery_app.celery_app worker --loglevel=info
celery -A app.workers.celery_app.celery_app beat --loglevel=info
```

## Docker

```bash
docker compose up --build
```

Brings up `postgres` (pgvector), `redis`, `api` (migrations run at entrypoint),
`worker` and `beat`. The API listens on <http://localhost:8000>.

## Configuration

All settings come from environment variables; see `.env.example`. Never commit
real secrets. Relevant groups: database/Redis, JWT, NCBI credentials
(`NCBI_EMAIL`, `NCBI_API_KEY`, `NCBI_TOOL`), per-provider enable flags, LLM and
embedding providers, rate limits, provider timeout/retry/circuit-breaker/cache,
and `MIN_EVIDENCE_DOCUMENTS`.

### Mock mode

`MOCK_EXTERNAL_SERVICES=true` (default) swaps every real provider for a mock
implementing the same interface, backed by clearly labelled synthetic fixtures
(`app/providers/evidence/fixtures.py`, license `SYNTHETIC-FIXTURE`). Real
providers never return synthetic data. Set it to `false` and supply
`NCBI_EMAIL` to hit the official NCBI/PMC/Europe PMC APIs.

## Seed data (development only)

```bash
python scripts/seed.py
```

Creates fictitious demo users — `admin@`, `physician@`, `reviewer@`,
`researcher@`, `viewer@medvanta.demo` — with password `MedvantaDemo123!`, and
ingests synthetic fixtures for a few sample queries. Never run against a real
environment.

## Tests

```bash
python -m pytest          # unit, integration, API and safety tests (SQLite in-memory)
python -m ruff check app scripts tests
python -m ruff format --check app scripts tests
```

Safety tests cover: no source → no claim, no evidence → `INSUFFICIENT_EVIDENCE`,
unverified physician cannot validate, unsupported LLM output rejected, and
conflicting sources flagged.

## API

Docs at `/docs`, `/redoc`, `/openapi.json`. All public routes live under
`/api/v1`. Responses are `{"data": ..., "meta": ...}`; errors are
`{"error": {"code", "message", "details"}}` using the catalogue in
`app/core/exceptions.py`.

Health: `GET /health`, `/health/db`, `/health/redis`, `/health/providers`.

## Known follow-ups

- `EvidenceService.search(ingest=True)` still ingests inside the request path;
  long term this should be delegated entirely to the Celery ingestion jobs.
- Entity extraction uses a deterministic clinical lexicon behind an abstraction;
  a spaCy/scispaCy backend can be plugged in without touching callers.
