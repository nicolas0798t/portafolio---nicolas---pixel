from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.schemas.clinical import EvidencePack


@dataclass
class LLMGeneration:
    text: str
    provider: str
    model: str
    model_version: str
    temperature: float
    prompt_version: str
    prompt_key: str
    usage: dict[str, Any] = field(default_factory=dict)


class LLMProvider(ABC):
    """LLM abstraction. The LLM interprets evidence; it is never a source."""

    name: str = "base"
    model: str = "base"
    model_version: str = "unknown"

    @abstractmethod
    async def generate(
        self, prompt: str, *, prompt_key: str, prompt_version: str
    ) -> LLMGeneration: ...

    @abstractmethod
    async def extract_entities(self, text: str) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def summarize_evidence(self, pack: EvidencePack) -> LLMGeneration: ...

    @abstractmethod
    async def compare_evidence(
        self, pack: EvidencePack, conditions: list[str]
    ) -> LLMGeneration: ...

    @abstractmethod
    async def generate_report(self, pack: EvidencePack) -> LLMGeneration: ...

    async def aclose(self) -> None:
        return None
