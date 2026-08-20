"""Structure-aware chunking.

Chunks follow the document structure (section / subsection / paragraph) and
never blindly split on a character count.
"""

import re
from dataclasses import dataclass

from app.schemas.evidence import DocumentSectionPayload

MAX_TOKENS = 220
MIN_TOKENS = 25
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


def count_tokens(text: str) -> int:
    return len(text.split())


@dataclass
class Chunk:
    text: str
    section: str | None
    subsection: str | None
    paragraph_index: int
    chunk_index: int
    token_count: int
    content_type: str = "paragraph"


def _split_long_paragraph(paragraph: str) -> list[str]:
    sentences = _SENTENCE_SPLIT.split(paragraph)
    parts: list[str] = []
    buffer: list[str] = []
    for sentence in sentences:
        buffer.append(sentence)
        if count_tokens(" ".join(buffer)) >= MAX_TOKENS:
            parts.append(" ".join(buffer).strip())
            buffer = []
    if buffer:
        parts.append(" ".join(buffer).strip())
    return [part for part in parts if part]


def chunk_sections(sections: list[DocumentSectionPayload]) -> list[Chunk]:
    chunks: list[Chunk] = []
    chunk_index = 0
    for section in sections:
        buffer: list[str] = []
        buffer_start = 0
        for paragraph_index, paragraph in enumerate(section.paragraphs):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            if section.section_type == "table":
                chunks.append(
                    Chunk(
                        text=paragraph,
                        section=section.title,
                        subsection=section.parent_title,
                        paragraph_index=paragraph_index,
                        chunk_index=chunk_index,
                        token_count=count_tokens(paragraph),
                        content_type="table",
                    )
                )
                chunk_index += 1
                continue

            if count_tokens(paragraph) > MAX_TOKENS:
                if buffer:
                    text = " ".join(buffer)
                    chunks.append(
                        Chunk(
                            text=text,
                            section=section.title,
                            subsection=section.parent_title,
                            paragraph_index=buffer_start,
                            chunk_index=chunk_index,
                            token_count=count_tokens(text),
                        )
                    )
                    chunk_index += 1
                    buffer = []
                for part in _split_long_paragraph(paragraph):
                    chunks.append(
                        Chunk(
                            text=part,
                            section=section.title,
                            subsection=section.parent_title,
                            paragraph_index=paragraph_index,
                            chunk_index=chunk_index,
                            token_count=count_tokens(part),
                        )
                    )
                    chunk_index += 1
                continue

            if not buffer:
                buffer_start = paragraph_index
            buffer.append(paragraph)
            if count_tokens(" ".join(buffer)) >= MIN_TOKENS:
                text = " ".join(buffer)
                chunks.append(
                    Chunk(
                        text=text,
                        section=section.title,
                        subsection=section.parent_title,
                        paragraph_index=buffer_start,
                        chunk_index=chunk_index,
                        token_count=count_tokens(text),
                    )
                )
                chunk_index += 1
                buffer = []

        if buffer:
            text = " ".join(buffer)
            chunks.append(
                Chunk(
                    text=text,
                    section=section.title,
                    subsection=section.parent_title,
                    paragraph_index=buffer_start,
                    chunk_index=chunk_index,
                    token_count=count_tokens(text),
                )
            )
            chunk_index += 1
    return chunks
