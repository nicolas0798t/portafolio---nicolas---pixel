"""Grounding validator: the hallucination guard.

Every sentence of a generated response must cite an evidence chunk and must be
lexically supported by that chunk. Unsupported sentences are rejected.
"""

import re

from app.schemas.clinical import EvidencePack, GroundingResult
from app.schemas.evidence import Citation

CITATION_PATTERN = re.compile(r"\[(\d+)\]")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_STOPWORDS = {
    "the",
    "a",
    "an",
    "of",
    "in",
    "and",
    "or",
    "with",
    "is",
    "are",
    "was",
    "were",
    "to",
    "for",
    "on",
    "that",
    "this",
    "by",
    "as",
    "at",
    "from",
    "be",
    "it",
    "its",
}
SUPPORT_THRESHOLD = 0.65


def _content_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {token for token in tokens if token not in _STOPWORDS and len(token) > 2}


def sentence_is_supported(sentence: str, evidence_text: str) -> bool:
    sentence_tokens = _content_tokens(sentence)
    if not sentence_tokens:
        return False
    evidence_tokens = _content_tokens(evidence_text)
    overlap = len(sentence_tokens & evidence_tokens) / len(sentence_tokens)
    return overlap >= SUPPORT_THRESHOLD


def _split_sentences(text: str) -> list[str]:
    """Split into sentences, keeping trailing citation markers attached."""
    sentences: list[str] = []
    for fragment in _SENTENCE_SPLIT.split(text):
        fragment = fragment.strip()
        if not fragment:
            continue
        if sentences and not CITATION_PATTERN.sub("", fragment).strip():
            sentences[-1] = f"{sentences[-1]} {fragment}"
            continue
        sentences.append(fragment)
    return sentences


class GroundingValidator:
    """Validates generated text against the evidence pack that produced it."""

    def validate(
        self, generated_response: str, pack: EvidencePack, citations: list[Citation]
    ) -> GroundingResult:
        text = (generated_response or "").strip()
        if not text or text == "INSUFFICIENT_EVIDENCE":
            return GroundingResult(grounded=False, unsupported_claims=[])

        citation_by_index = {citation.index: citation for citation in citations}
        supported: list[str] = []
        unsupported: list[str] = []

        for sentence in _split_sentences(text):
            indexes = [int(value) for value in CITATION_PATTERN.findall(sentence)]
            if not indexes:
                unsupported.append(sentence)
                continue
            bare_sentence = CITATION_PATTERN.sub("", sentence)
            evidence_text = " ".join(
                citation_by_index[index].excerpt or ""
                for index in indexes
                if index in citation_by_index
            )
            if not evidence_text.strip():
                unsupported.append(sentence)
                continue
            if sentence_is_supported(bare_sentence, evidence_text):
                supported.append(sentence)
            else:
                unsupported.append(sentence)

        return GroundingResult(
            grounded=bool(supported) and not unsupported,
            unsupported_claims=unsupported,
            supported_sentences=supported,
        )

    def strip_ungrounded(self, result: GroundingResult) -> str:
        return " ".join(result.supported_sentences).strip()
