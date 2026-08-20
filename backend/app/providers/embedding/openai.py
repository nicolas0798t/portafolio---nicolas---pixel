import json

from app.core.config import settings
from app.core.exceptions import SourceUnavailableError
from app.providers.embedding.base import EmbeddingProvider
from app.providers.http import ResilientHTTPClient


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI-compatible embeddings endpoint. Requires a configured API key."""

    name = "openai"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        dimensions: int | None = None,
    ) -> None:
        self._api_key = api_key or settings.llm_api_key
        if not self._api_key:
            raise SourceUnavailableError(
                "Embedding provider 'openai' requires an API key",
                details={"provider": "openai"},
            )
        self.model = model or settings.embedding_model
        self.dimensions = dimensions or settings.embedding_dimensions
        self._http = ResilientHTTPClient(
            base_url,
            provider_name="openai-embeddings",
            headers={"Authorization": f"Bearer {self._api_key}"},
        )

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        client = self._http._get_client()  # noqa: SLF001 - shared configured client
        response = await client.post(
            "/embeddings",
            json={"model": self.model, "input": texts, "dimensions": self.dimensions},
        )
        response.raise_for_status()
        payload = json.loads(response.text)
        return [item["embedding"] for item in payload["data"]]

    async def aclose(self) -> None:
        await self._http.aclose()
