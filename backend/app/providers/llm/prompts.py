"""Versioned clinical prompt templates.

Prompts are never scattered string literals: each has a key and a version that
is persisted with every generation for reproducibility.
"""

from dataclasses import dataclass

SYSTEM_RULES = (
    "You are an evidence interpretation assistant for licensed healthcare "
    "professionals. You may only use the supplied EVIDENCE PACK. You must not "
    "invent sources, PMIDs, DOIs, books or studies. You must not state that a "
    "patient has a condition. Every medical statement must cite an evidence "
    "chunk using [n] markers. If the evidence is insufficient, answer exactly "
    "INSUFFICIENT_EVIDENCE."
)


@dataclass(frozen=True)
class Prompt:
    key: str
    version: str
    template: str

    def render(self, **kwargs: object) -> str:
        return self.template.format(**kwargs)


EVIDENCE_SUMMARY_PROMPT = Prompt(
    key="evidence_summary",
    version="v1",
    template=(
        SYSTEM_RULES
        + "\n\nCLINICAL QUESTION:\n{query}\n\nCLINICAL CONCEPTS:\n{concepts}\n\n"
        "EVIDENCE PACK:\n{evidence}\n\nCONFLICTS:\n{conflicts}\n\n"
        "Summarize what the evidence supports, with [n] citations only."
    ),
)

EVIDENCE_COMPARISON_PROMPT = Prompt(
    key="evidence_comparison",
    version="v1",
    template=(
        SYSTEM_RULES
        + "\n\nCONDITIONS TO COMPARE:\n{conditions}\n\nEVIDENCE PACK:\n{evidence}\n\n"
        "Compare the conditions strictly on the supplied evidence."
    ),
)

REPORT_PROMPT = Prompt(
    key="evidence_report",
    version="v1",
    template=(
        SYSTEM_RULES + "\n\nCLINICAL QUESTION:\n{query}\n\nEVIDENCE PACK:\n{evidence}\n\n"
        "CONFLICTS:\n{conflicts}\n\nProduce a structured evidence report."
    ),
)

ENTITY_EXTRACTION_PROMPT = Prompt(
    key="entity_extraction",
    version="v1",
    template=(
        "Extract clinical entities from the text. Return JSON only.\n\nTEXT:\n{text}"
    ),
)

PROMPTS: dict[str, Prompt] = {
    prompt.key: prompt
    for prompt in (
        EVIDENCE_SUMMARY_PROMPT,
        EVIDENCE_COMPARISON_PROMPT,
        REPORT_PROMPT,
        ENTITY_EXTRACTION_PROMPT,
    )
}
