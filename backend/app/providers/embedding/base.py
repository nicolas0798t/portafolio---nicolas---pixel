from abc import ABC, abstractmethod


class EmbeddingProvider(ABC):
    """Vector embedding abstraction: never couple the system to one model."""

    name: str = "base"
    model: str = "base"
    dimensions: int = 0

    @abstractmethod
    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_text(self, text: str) -> list[float]:
        vectors = await self.embed_texts([text])
        return vectors[0]

    async def aclose(self) -> None:
        return None
