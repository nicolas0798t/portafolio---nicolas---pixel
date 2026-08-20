"""Turn provider payloads into an ordered section structure."""

from bs4 import BeautifulSoup

from app.schemas.evidence import (
    DocumentSectionPayload,
    EvidenceDocument,
    FullTextPayload,
)


def sections_from_abstract(document: EvidenceDocument) -> list[DocumentSectionPayload]:
    if not document.abstract:
        return []
    paragraphs = [
        paragraph.strip()
        for paragraph in document.abstract.split("\n")
        if paragraph.strip()
    ]
    return [
        DocumentSectionPayload(
            title="Abstract",
            section_type="abstract",
            order_index=0,
            paragraphs=paragraphs,
        )
    ]


def sections_from_html(
    html: str, *, title: str = "Content"
) -> list[DocumentSectionPayload]:
    """Fallback parser for providers that only expose HTML."""
    soup = BeautifulSoup(html, "html.parser")
    sections: list[DocumentSectionPayload] = []
    current_title = title
    paragraphs: list[str] = []
    order = 0
    for element in soup.find_all(["h1", "h2", "h3", "p"]):
        text = element.get_text(" ", strip=True)
        if not text:
            continue
        if element.name in {"h1", "h2", "h3"}:
            if paragraphs:
                sections.append(
                    DocumentSectionPayload(
                        title=current_title, order_index=order, paragraphs=paragraphs
                    )
                )
                order += 1
                paragraphs = []
            current_title = text
        else:
            paragraphs.append(text)
    if paragraphs:
        sections.append(
            DocumentSectionPayload(
                title=current_title, order_index=order, paragraphs=paragraphs
            )
        )
    return sections


def merge_sections(
    document: EvidenceDocument, full_text: FullTextPayload | None
) -> list[DocumentSectionPayload]:
    """Full text when available and licensed, otherwise the abstract."""
    if full_text is not None and full_text.sections:
        return full_text.sections
    return sections_from_abstract(document)
