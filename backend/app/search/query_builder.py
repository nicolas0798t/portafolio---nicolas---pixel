"""Translate normalized user queries into provider query syntax."""

from app.clinical.lexicon import mesh_terms_for, synonyms_for
from app.models.enums import DocumentType
from app.schemas.evidence import SearchFilters

PUBLICATION_TYPE_FILTERS: dict[DocumentType, str] = {
    DocumentType.SYSTEMATIC_REVIEW: "systematic review[pt]",
    DocumentType.META_ANALYSIS: "meta-analysis[pt]",
    DocumentType.REVIEW: "review[pt]",
    DocumentType.RANDOMIZED_CONTROLLED_TRIAL: "randomized controlled trial[pt]",
    DocumentType.GUIDELINE: "practice guideline[pt]",
    DocumentType.CASE_REPORT: "case reports[pt]",
    DocumentType.JOURNAL_ARTICLE: "journal article[pt]",
}


def expand_term(term: str) -> str:
    """Expand a clinical finding into a synonym/MeSH OR-group."""
    variants = {synonym.lower() for synonym in synonyms_for(term)}
    parts = [f'"{variant}"[tiab]' for variant in sorted(variants)]
    parts.extend(f'"{mesh}"[mh]' for mesh in mesh_terms_for(term))
    if len(parts) == 1:
        return parts[0]
    return "(" + " OR ".join(parts) + ")"


def build_pubmed_term(query: str, filters: SearchFilters | None = None) -> str:
    """Build a structured boolean PubMed term from free text findings."""
    from app.search.query_normalizer import normalize_query

    normalized = normalize_query(query)
    findings = normalized.clinical_findings or [query.strip()]
    term = " AND ".join(expand_term(finding) for finding in findings)

    if filters is not None:
        type_filters = [
            PUBLICATION_TYPE_FILTERS[document_type]
            for document_type in filters.document_types
            if document_type in PUBLICATION_TYPE_FILTERS
        ]
        if type_filters:
            term = f"{term} AND ({' OR '.join(type_filters)})"
        if filters.language:
            term = f"{term} AND {filters.language}[la]"
    return term
