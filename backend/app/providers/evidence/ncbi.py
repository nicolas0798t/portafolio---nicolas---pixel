import json
from typing import Any

from app.core.config import settings
from app.core.exceptions import SourceUnavailableError
from app.providers.http import ResilientHTTPClient

EUTILS_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


class NCBIClient:
    """Thin async wrapper over the official NCBI E-utilities endpoints."""

    def __init__(self, base_url: str = EUTILS_BASE_URL) -> None:
        # NCBI allows 3 req/s without an API key and 10 req/s with one.
        requests_per_second = 9.0 if settings.ncbi_api_key else 2.5
        self._http = ResilientHTTPClient(
            base_url, provider_name="ncbi", requests_per_second=requests_per_second
        )

    def _common_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {"tool": settings.ncbi_tool}
        if settings.ncbi_email:
            params["email"] = settings.ncbi_email
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key
        return params

    async def esearch(
        self,
        db: str,
        term: str,
        *,
        retmax: int = 20,
        retstart: int = 0,
        sort: str = "relevance",
        mindate: str | None = None,
        maxdate: str | None = None,
    ) -> dict[str, Any]:
        params = self._common_params() | {
            "db": db,
            "term": term,
            "retmode": "json",
            "retmax": retmax,
            "retstart": retstart,
            "sort": sort,
        }
        if mindate or maxdate:
            params |= {"datetype": "pdat", "mindate": mindate, "maxdate": maxdate}
        raw = await self._http.get_text("/esearch.fcgi", params)
        return self._as_json(raw)

    async def esummary(self, db: str, ids: list[str]) -> dict[str, Any]:
        if not ids:
            return {"result": {"uids": []}}
        params = self._common_params() | {
            "db": db,
            "id": ",".join(ids),
            "retmode": "json",
        }
        raw = await self._http.get_text("/esummary.fcgi", params)
        return self._as_json(raw)

    async def efetch(self, db: str, ids: list[str], *, rettype: str | None = None) -> str:
        if not ids:
            return ""
        params = self._common_params() | {
            "db": db,
            "id": ",".join(ids),
            "retmode": "xml",
        }
        if rettype:
            params["rettype"] = rettype
        return await self._http.get_text("/efetch.fcgi", params)

    async def elink(self, dbfrom: str, db: str, ids: list[str]) -> dict[str, Any]:
        params = self._common_params() | {
            "dbfrom": dbfrom,
            "db": db,
            "id": ",".join(ids),
            "retmode": "json",
        }
        raw = await self._http.get_text("/elink.fcgi", params)
        return self._as_json(raw)

    @staticmethod
    def _as_json(raw: str) -> dict[str, Any]:
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SourceUnavailableError(
                "NCBI returned a non-JSON payload", details={"provider": "ncbi"}
            ) from exc

    async def aclose(self) -> None:
        await self._http.aclose()
