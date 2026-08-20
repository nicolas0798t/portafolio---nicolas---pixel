"""Pure parsing helpers for external biomedical payloads.

These functions never invent data: absent fields stay ``None``.
"""

from datetime import UTC, date, datetime
from typing import Any

from lxml import etree

from app.models.enums import DocumentType
from app.schemas.evidence import (
    DocumentSectionPayload,
    EvidenceDocument,
    FullTextPayload,
)

_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

PUBLICATION_TYPE_MAP: dict[str, DocumentType] = {
    "systematic review": DocumentType.SYSTEMATIC_REVIEW,
    "meta-analysis": DocumentType.META_ANALYSIS,
    "review": DocumentType.REVIEW,
    "randomized controlled trial": DocumentType.RANDOMIZED_CONTROLLED_TRIAL,
    "clinical trial": DocumentType.RANDOMIZED_CONTROLLED_TRIAL,
    "observational study": DocumentType.OBSERVATIONAL_STUDY,
    "case reports": DocumentType.CASE_REPORT,
    "practice guideline": DocumentType.GUIDELINE,
    "guideline": DocumentType.GUIDELINE,
    "journal article": DocumentType.JOURNAL_ARTICLE,
    "preprint": DocumentType.PREPRINT,
}


def map_publication_types(values: list[str]) -> DocumentType:
    ranked = [
        DocumentType.SYSTEMATIC_REVIEW,
        DocumentType.META_ANALYSIS,
        DocumentType.GUIDELINE,
        DocumentType.RANDOMIZED_CONTROLLED_TRIAL,
        DocumentType.REVIEW,
        DocumentType.OBSERVATIONAL_STUDY,
        DocumentType.CASE_REPORT,
        DocumentType.JOURNAL_ARTICLE,
        DocumentType.PREPRINT,
    ]
    mapped = {
        PUBLICATION_TYPE_MAP[value.strip().lower()]
        for value in values
        if value.strip().lower() in PUBLICATION_TYPE_MAP
    }
    for candidate in ranked:
        if candidate in mapped:
            return candidate
    return DocumentType.OTHER


def parse_partial_date(
    year: str | None, month: str | None = None, day: str | None = None
) -> date | None:
    if not year or not year.strip().isdigit():
        return None
    month_value = 1
    if month:
        token = month.strip().lower()
        if token.isdigit():
            month_value = max(1, min(12, int(token)))
        else:
            month_value = _MONTHS.get(token[:3], 1)
    day_value = int(day) if day and day.strip().isdigit() else 1
    try:
        max_day = 28 if month_value == 2 else 31
        return date(int(year), month_value, min(day_value, max_day))
    except ValueError:
        return date(int(year), month_value, 1)


def _text(node: Any) -> str:
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def parse_pubmed_article_set(
    xml_payload: str | bytes, *, retrieved_at: datetime | None = None
) -> list[EvidenceDocument]:
    """Parse an EFetch ``PubmedArticleSet`` XML payload."""
    retrieved_at = retrieved_at or datetime.now(UTC)
    if isinstance(xml_payload, str):
        xml_payload = xml_payload.encode("utf-8")
    root = etree.fromstring(xml_payload, parser=etree.XMLParser(recover=True))
    if root is None:
        return []

    documents: list[EvidenceDocument] = []
    for article in root.findall(".//PubmedArticle"):
        pmid = _text(article.find(".//PMID")) or None
        if not pmid:
            continue
        title = _text(article.find(".//ArticleTitle"))
        abstract_parts = [
            _text(node) for node in article.findall(".//Abstract/AbstractText")
        ]
        abstract = "\n".join(part for part in abstract_parts if part) or None

        authors: list[str] = []
        for author in article.findall(".//AuthorList/Author"):
            last = _text(author.find("LastName"))
            initials = _text(author.find("Initials"))
            collective = _text(author.find("CollectiveName"))
            if collective:
                authors.append(collective)
            elif last:
                authors.append(f"{last} {initials}".strip())

        pub_date_node = article.find(".//Journal/JournalIssue/PubDate")
        publication_date = None
        if pub_date_node is not None:
            publication_date = parse_partial_date(
                _text(pub_date_node.find("Year")) or None,
                _text(pub_date_node.find("Month")) or None,
                _text(pub_date_node.find("Day")) or None,
            )
            if publication_date is None:
                medline = _text(pub_date_node.find("MedlineDate"))
                if medline:
                    publication_date = parse_partial_date(medline.split()[0])

        doi = None
        pmcid = None
        for ident in article.findall(".//ArticleIdList/ArticleId"):
            id_type = ident.get("IdType")
            if id_type == "doi":
                doi = _text(ident) or None
            elif id_type == "pmc":
                pmcid = _text(ident) or None

        pub_types = [_text(node) for node in article.findall(".//PublicationType")]
        mesh_terms = [
            _text(node)
            for node in article.findall(".//MeshHeadingList/MeshHeading/DescriptorName")
        ]

        documents.append(
            EvidenceDocument(
                provider="pubmed",
                external_id=pmid,
                title=title,
                authors=authors,
                publication_date=publication_date,
                document_type=map_publication_types(pub_types),
                abstract=abstract,
                full_text_available=bool(pmcid),
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                doi=doi,
                pmid=pmid,
                pmcid=pmcid,
                journal=_text(article.find(".//Journal/Title")) or None,
                language=(_text(article.find(".//Language")) or "eng")[:3].lower(),
                retrieved_at=retrieved_at,
                source_metadata={
                    "publication_types": pub_types,
                    "mesh_terms": mesh_terms,
                },
            )
        )
    return documents


def _jats_license(root: Any) -> tuple[str | None, bool]:
    license_node = root.find(".//permissions/license")
    if license_node is None:
        return None, False
    href = license_node.get("{http://www.w3.org/1999/xlink}href") or ""
    text = _text(license_node).lower()
    license_type = license_node.get("license-type")
    label = None
    candidates = ("cc0", "cc by-nc-nd", "cc by-nc-sa", "cc by-nc", "cc by-sa", "cc by")
    for candidate in candidates:
        if candidate in href.lower() or candidate in text:
            label = candidate.upper()
            break
    if label is None and license_type:
        label = license_type.upper()
    reuse_allowed = bool(label and label.startswith(("CC BY", "CC0")))
    return label, reuse_allowed


def parse_pmc_full_text(
    xml_payload: str | bytes, *, retrieved_at: datetime | None = None
) -> FullTextPayload | None:
    """Parse a JATS XML article into ordered sections and paragraphs."""
    retrieved_at = retrieved_at or datetime.now(UTC)
    if isinstance(xml_payload, str):
        xml_payload = xml_payload.encode("utf-8")
    root = etree.fromstring(xml_payload, parser=etree.XMLParser(recover=True))
    if root is None:
        return None
    article = root.find(".//article") if root.tag != "article" else root
    if article is None:
        return None

    pmcid = None
    for ident in article.findall(".//article-meta/article-id"):
        if ident.get("pub-id-type") == "pmc":
            pmcid = f"PMC{_text(ident).lstrip('PMC')}"
    if pmcid is None:
        return None

    license_label, reuse_allowed = _jats_license(article)
    sections: list[DocumentSectionPayload] = []

    abstract = article.find(".//article-meta/abstract")
    if abstract is not None:
        paragraphs = [_text(node) for node in abstract.findall(".//p")]
        sections.append(
            DocumentSectionPayload(
                title="Abstract",
                section_type="abstract",
                order_index=0,
                paragraphs=[p for p in paragraphs if p],
            )
        )

    body = article.find(".//body")
    order = len(sections)
    if body is not None:
        for sec in body.findall(".//sec"):
            title = _text(sec.find("title")) or "Section"
            parent = sec.getparent()
            parent_title = (
                _text(parent.find("title"))
                if parent is not None and parent.tag == "sec"
                else None
            )
            paragraphs = [_text(node) for node in sec.findall("./p")]
            paragraphs = [p for p in paragraphs if p]
            if not paragraphs:
                continue
            sections.append(
                DocumentSectionPayload(
                    title=title,
                    section_type="section",
                    order_index=order,
                    parent_title=parent_title,
                    paragraphs=paragraphs,
                )
            )
            order += 1

    for table_wrap in article.findall(".//table-wrap"):
        caption = _text(table_wrap.find(".//caption")) or "Table"
        content = _text(table_wrap.find(".//table"))
        if not content:
            continue
        sections.append(
            DocumentSectionPayload(
                title=caption,
                section_type="table",
                order_index=order,
                paragraphs=[content],
            )
        )
        order += 1

    return FullTextPayload(
        provider="pmc",
        external_id=pmcid,
        license=license_label,
        reuse_allowed=reuse_allowed,
        sections=sections,
        retrieved_at=retrieved_at,
    )


def parse_pmc_article_metadata(
    xml_payload: str | bytes, *, retrieved_at: datetime | None = None
) -> EvidenceDocument | None:
    retrieved_at = retrieved_at or datetime.now(UTC)
    if isinstance(xml_payload, str):
        xml_payload = xml_payload.encode("utf-8")
    root = etree.fromstring(xml_payload, parser=etree.XMLParser(recover=True))
    if root is None:
        return None
    article = root.find(".//article") if root.tag != "article" else root
    if article is None:
        return None

    ids = {
        ident.get("pub-id-type"): _text(ident)
        for ident in article.findall(".//article-meta/article-id")
    }
    pmcid = ids.get("pmc")
    if not pmcid:
        return None
    pmcid = f"PMC{pmcid.lstrip('PMC')}"
    license_label, reuse_allowed = _jats_license(article)
    authors = []
    for contrib in article.findall(".//contrib-group/contrib"):
        surname = _text(contrib.find(".//surname"))
        given = _text(contrib.find(".//given-names"))
        if surname:
            authors.append(f"{surname} {given}".strip())

    pub_date = article.find(".//article-meta/pub-date")
    publication_date = (
        parse_partial_date(
            _text(pub_date.find("year")) or None,
            _text(pub_date.find("month")) or None,
            _text(pub_date.find("day")) or None,
        )
        if pub_date is not None
        else None
    )
    abstract_node = article.find(".//article-meta/abstract")
    abstract = _text(abstract_node) or None

    return EvidenceDocument(
        provider="pmc",
        external_id=pmcid,
        title=_text(article.find(".//article-meta/title-group/article-title")),
        authors=authors,
        publication_date=publication_date,
        document_type=DocumentType.JOURNAL_ARTICLE,
        abstract=abstract,
        full_text_available=article.find(".//body") is not None,
        url=f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmcid}/",
        doi=ids.get("doi"),
        pmid=ids.get("pmid"),
        pmcid=pmcid,
        journal=_text(article.find(".//journal-title")) or None,
        license=license_label,
        reuse_allowed=reuse_allowed,
        retrieved_at=retrieved_at,
        source_metadata={"ids": ids},
    )


def parse_esearch_ids(json_payload: dict[str, Any]) -> tuple[list[str], int]:
    result = json_payload.get("esearchresult", {})
    ids = [str(item) for item in result.get("idlist", [])]
    total = int(result.get("count", len(ids)) or 0)
    return ids, total


def parse_books_esummary(
    json_payload: dict[str, Any], *, retrieved_at: datetime | None = None
) -> list[EvidenceDocument]:
    """Parse an ESummary response from the NCBI ``books`` database."""
    retrieved_at = retrieved_at or datetime.now(UTC)
    result = json_payload.get("result", {})
    documents: list[EvidenceDocument] = []
    for uid in result.get("uids", []):
        item = result.get(uid, {})
        book_id = item.get("bookaccession") or item.get("book") or str(uid)
        title = item.get("title") or item.get("booktitle") or ""
        if not title:
            continue
        authors = [
            author.get("name", "")
            for author in item.get("authors", [])
            if author.get("name")
        ]
        documents.append(
            EvidenceDocument(
                provider="bookshelf",
                external_id=str(uid),
                title=title,
                authors=authors,
                publication_date=parse_partial_date(
                    (item.get("pubdate") or "").split(" ")[0] or None
                ),
                document_type=DocumentType.BOOK_CHAPTER,
                source_category="medical_textbook",
                abstract=item.get("description") or None,
                full_text_available=False,
                url=item.get("url"),
                book_id=book_id,
                publisher=item.get("publisher") or None,
                license=item.get("license") or None,
                reuse_allowed=False,
                retrieved_at=retrieved_at,
                source_metadata={
                    "chapter": item.get("chapter"),
                    "section": item.get("section"),
                    "booktitle": item.get("booktitle"),
                },
            )
        )
    return documents


def _europepmc_date(item: dict[str, Any]) -> date | None:
    published = item.get("firstPublicationDate")
    if published:
        parts = str(published).split("-")
        parsed = parse_partial_date(*parts[:3])
        if parsed is not None:
            return parsed
    return parse_partial_date(item.get("pubYear"))


def parse_europepmc_search(
    json_payload: dict[str, Any], *, retrieved_at: datetime | None = None
) -> list[EvidenceDocument]:
    retrieved_at = retrieved_at or datetime.now(UTC)
    results = json_payload.get("resultList", {}).get("result", [])
    documents: list[EvidenceDocument] = []
    for item in results:
        external_id = item.get("id")
        if not external_id:
            continue
        pub_types = item.get("pubTypeList", {}).get("pubType", [])
        if isinstance(pub_types, str):
            pub_types = [pub_types]
        full_text_available = item.get("hasTextMinedTerms") == "Y" or (
            item.get("isOpenAccess") == "Y" and bool(item.get("pmcid"))
        )
        documents.append(
            EvidenceDocument(
                provider="europepmc",
                external_id=str(external_id),
                title=item.get("title", ""),
                authors=[
                    author.strip()
                    for author in (item.get("authorString") or "").split(",")
                    if author.strip()
                ],
                publication_date=_europepmc_date(item),
                document_type=map_publication_types(pub_types),
                abstract=item.get("abstractText"),
                full_text_available=bool(full_text_available),
                url=item.get("fullTextUrlList", {}).get("fullTextUrl", [{}])[0].get("url")
                if item.get("fullTextUrlList")
                else None,
                doi=item.get("doi"),
                pmid=item.get("pmid"),
                pmcid=item.get("pmcid"),
                journal=(item.get("journalInfo") or {}).get("journal", {}).get("title"),
                license=item.get("license"),
                reuse_allowed=bool(item.get("license", "").lower().startswith("cc by")),
                retrieved_at=retrieved_at,
                source_metadata={"source": item.get("source")},
            )
        )
    return documents
