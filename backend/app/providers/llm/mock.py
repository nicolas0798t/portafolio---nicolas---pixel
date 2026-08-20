import re
from typing import Any

from app.clinical.entities import get_entity_extractor
from app.core.config import settings
from app.providers.llm.base import LLMGeneration, LLMProvider
from app.providers.llm.prompts import (
    EVIDENCE_COMPARISON_PROMPT,
    EVIDENCE_SUMMARY_PROMPT,
    REPORT_PROMPT,
)
from app.schemas.clinical import EvidencePack


def render_evidence(pack: EvidencePack) -> str:
    lines: list[str] = []
    for index, chunk in enumerate(pack.retrieved_chunks, start=1):
        lines.append(
            f"[{index}] source={chunk.source} id={chunk.identifier} "
            f"section={chunk.section or '-'}\n{chunk.text}"
        )
    return "\n\n".join(lines)


def render_conflicts(pack: EvidencePack) -> str:
    if not pack.conflicts:
        return "none"
    return "\n".join(
        f"- {conflict.conflict_type}: {conflict.source_a} vs {conflict.source_b}"
        for conflict in pack.conflicts
    )


class MockLLMProvider(LLMProvider):
    """Deterministic extractive provider used in development and tests.

    It only re-emits sentences taken from the evidence pack, so its output is
    grounded by construction and never introduces unsupported statements.
    """

    name = "mock"
    model = "mock-clinical-1"
    model_version = "1.0.0"

    async def generate(
        self, prompt: str, *, prompt_key: str, prompt_version: str
    ) -> LLMGeneration:
        return LLMGeneration(
            text=prompt,
            provider=self.name,
            model=self.model,
            model_version=self.model_version,
            temperature=settings.llm_temperature,
            prompt_version=prompt_version,
            prompt_key=prompt_key,
        )

    async def extract_entities(self, text: str) -> list[dict[str, Any]]:
        return [
            {
                "entity": entity.entity,
                "type": entity.type.value,
                "start": entity.start,
                "end": entity.end,
            }
            for entity in get_entity_extractor().extract(text)
        ]

    def _extractive_summary(self, pack: EvidencePack, limit: int = 6) -> str:
        sentences: list[str] = []
        for index, chunk in enumerate(pack.retrieved_chunks[:limit], start=1):
            for raw in re.split(r"(?<=[.!?])\s+", chunk.text.strip()):
                excerpt = raw.strip()
                if not excerpt:
                    continue
                if not excerpt.endswith((".", "!", "?")):
                    excerpt += "."
                sentences.append(f"{excerpt[:-1]} [{index}]{excerpt[-1]}")
        return " ".join(sentences)

    def _generation(self, text: str, prompt_key: str, version: str) -> LLMGeneration:
        return LLMGeneration(
            text=text,
            provider=self.name,
            model=self.model,
            model_version=self.model_version,
            temperature=settings.llm_temperature,
            prompt_version=version,
            prompt_key=prompt_key,
        )

    async def summarize_evidence(self, pack: EvidencePack) -> LLMGeneration:
        if not pack.retrieved_chunks:
            return self._generation(
                "INSUFFICIENT_EVIDENCE",
                EVIDENCE_SUMMARY_PROMPT.key,
                EVIDENCE_SUMMARY_PROMPT.version,
            )
        return self._generation(
            self._extractive_summary(pack),
            EVIDENCE_SUMMARY_PROMPT.key,
            EVIDENCE_SUMMARY_PROMPT.version,
        )

    async def compare_evidence(
        self, pack: EvidencePack, conditions: list[str]
    ) -> LLMGeneration:
        if not pack.retrieved_chunks:
            return self._generation(
                "INSUFFICIENT_EVIDENCE",
                EVIDENCE_COMPARISON_PROMPT.key,
                EVIDENCE_COMPARISON_PROMPT.version,
            )
        return self._generation(
            self._extractive_summary(pack, limit=len(conditions) * 3),
            EVIDENCE_COMPARISON_PROMPT.key,
            EVIDENCE_COMPARISON_PROMPT.version,
        )

    async def generate_report(self, pack: EvidencePack) -> LLMGeneration:
        if not pack.retrieved_chunks:
            return self._generation(
                "INSUFFICIENT_EVIDENCE", REPORT_PROMPT.key, REPORT_PROMPT.version
            )
        return self._generation(
            self._extractive_summary(pack, limit=10),
            REPORT_PROMPT.key,
            REPORT_PROMPT.version,
        )
