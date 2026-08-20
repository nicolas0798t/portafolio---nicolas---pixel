import json
from typing import Any

import httpx

from app.core.config import settings
from app.core.exceptions import SourceUnavailableError
from app.providers.llm.base import LLMGeneration, LLMProvider
from app.providers.llm.mock import render_conflicts, render_evidence
from app.providers.llm.prompts import (
    ENTITY_EXTRACTION_PROMPT,
    EVIDENCE_COMPARISON_PROMPT,
    EVIDENCE_SUMMARY_PROMPT,
    REPORT_PROMPT,
    Prompt,
)
from app.schemas.clinical import EvidencePack


class OpenAILLMProvider(LLMProvider):
    """OpenAI-compatible chat completions provider."""

    name = "openai"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str = "https://api.openai.com/v1",
    ) -> None:
        self._api_key = api_key or settings.llm_api_key
        if not self._api_key:
            raise SourceUnavailableError(
                "LLM provider 'openai' requires an API key",
                details={"provider": "openai"},
            )
        self.model = model or settings.llm_model
        self.model_version = self.model
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=settings.provider_timeout_seconds,
            headers={"Authorization": f"Bearer {self._api_key}"},
        )

    async def _chat(self, prompt: str, prompt_obj: Prompt) -> LLMGeneration:
        response = await self._client.post(
            "/chat/completions",
            json={
                "model": self.model,
                "temperature": settings.llm_temperature,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        response.raise_for_status()
        payload = response.json()
        return LLMGeneration(
            text=payload["choices"][0]["message"]["content"],
            provider=self.name,
            model=self.model,
            model_version=payload.get("model", self.model),
            temperature=settings.llm_temperature,
            prompt_version=prompt_obj.version,
            prompt_key=prompt_obj.key,
            usage=payload.get("usage", {}),
        )

    async def generate(
        self, prompt: str, *, prompt_key: str, prompt_version: str
    ) -> LLMGeneration:
        return await self._chat(
            prompt, Prompt(key=prompt_key, version=prompt_version, template="{0}")
        )

    async def extract_entities(self, text: str) -> list[dict[str, Any]]:
        generation = await self._chat(
            ENTITY_EXTRACTION_PROMPT.render(text=text), ENTITY_EXTRACTION_PROMPT
        )
        try:
            parsed = json.loads(generation.text)
        except json.JSONDecodeError:
            return []
        return parsed if isinstance(parsed, list) else []

    async def summarize_evidence(self, pack: EvidencePack) -> LLMGeneration:
        prompt = EVIDENCE_SUMMARY_PROMPT.render(
            query=pack.query,
            concepts=", ".join(pack.clinical_concepts),
            evidence=render_evidence(pack),
            conflicts=render_conflicts(pack),
        )
        return await self._chat(prompt, EVIDENCE_SUMMARY_PROMPT)

    async def compare_evidence(
        self, pack: EvidencePack, conditions: list[str]
    ) -> LLMGeneration:
        prompt = EVIDENCE_COMPARISON_PROMPT.render(
            conditions=", ".join(conditions), evidence=render_evidence(pack)
        )
        return await self._chat(prompt, EVIDENCE_COMPARISON_PROMPT)

    async def generate_report(self, pack: EvidencePack) -> LLMGeneration:
        prompt = REPORT_PROMPT.render(
            query=pack.query,
            evidence=render_evidence(pack),
            conflicts=render_conflicts(pack),
        )
        return await self._chat(prompt, REPORT_PROMPT)

    async def aclose(self) -> None:
        await self._client.aclose()
