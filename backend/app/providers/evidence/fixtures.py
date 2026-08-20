"""Synthetic evidence fixtures used exclusively by the mock providers.

Every identifier here is fictitious (``SYNTH-*``) and never resolves to a real
publication. Mock providers must remain clearly distinguishable from real ones.
"""

from datetime import UTC, date, datetime

from app.models.enums import DocumentType, SourceCategory
from app.schemas.evidence import (
    DocumentSectionPayload,
    EvidenceDocument,
    FullTextPayload,
)

RETRIEVED_AT = datetime(2026, 1, 15, tzinfo=UTC)
SYNTHETIC_LICENSE = "SYNTHETIC-FIXTURE"


def _doc(
    external_id: str,
    provider: str,
    title: str,
    document_type: DocumentType,
    publication_date: date,
    abstract: str,
    *,
    journal: str | None = None,
    source_category: SourceCategory = SourceCategory.SCIENTIFIC_PUBLICATION,
    full_text: bool = True,
) -> EvidenceDocument:
    return EvidenceDocument(
        provider=provider,
        external_id=external_id,
        title=title,
        authors=["Synthetic Author A", "Synthetic Author B"],
        publication_date=publication_date,
        document_type=document_type,
        source_category=source_category,
        abstract=abstract,
        full_text_available=full_text,
        url=None,
        doi=None,
        pmid=external_id if provider in {"pubmed", "europepmc"} else None,
        pmcid=external_id if provider == "pmc" else None,
        journal=journal,
        license=SYNTHETIC_LICENSE,
        reuse_allowed=True,
        language="en",
        retrieved_at=RETRIEVED_AT,
        source_metadata={"synthetic": True},
    )


SYNTHETIC_DOCUMENTS: list[EvidenceDocument] = [
    _doc(
        "SYNTH-0001",
        "pubmed",
        "Clinical presentation of meningococcal meningitis: "
        "a synthetic systematic review",
        DocumentType.SYSTEMATIC_REVIEW,
        date(2024, 6, 1),
        "Synthetic review describing that meningococcal meningitis presents with "
        "fever, headache and neck stiffness, and that a rash is frequently observed.",
        journal="Synthetic Journal of Infectious Disease",
    ),
    _doc(
        "SYNTH-0002",
        "pmc",
        "Petechial rash and meningococcal disease: synthetic cohort analysis",
        DocumentType.OBSERVATIONAL_STUDY,
        date(2023, 3, 14),
        "Synthetic cohort reporting that meningococcal meningitis is associated with "
        "rash and photophobia in a majority of documented synthetic cases.",
        journal="Synthetic Clinical Cohorts",
    ),
    _doc(
        "SYNTH-0003",
        "europepmc",
        "Dengue fever clinical features: synthetic guideline summary",
        DocumentType.GUIDELINE,
        date(2025, 2, 10),
        "Synthetic guideline stating that dengue fever presents with fever, headache, "
        "myalgia, arthralgia and rash, and is associated with thrombocytopenia.",
        journal="Synthetic Global Health Guidance",
        source_category=SourceCategory.CLINICAL_GUIDELINE,
    ),
    _doc(
        "SYNTH-0004",
        "pubmed",
        "Measles rash and prodrome: synthetic randomized surveillance study",
        DocumentType.RANDOMIZED_CONTROLLED_TRIAL,
        date(2022, 9, 5),
        "Synthetic study reporting that measles presents with fever, cough and rash, "
        "and that headache is uncommon in the synthetic cohort.",
        journal="Synthetic Vaccine Research",
    ),
    _doc(
        "SYNTH-0005",
        "pubmed",
        "Rocky Mountain spotted fever triad: synthetic case series",
        DocumentType.CASE_REPORT,
        date(2021, 7, 22),
        "Synthetic case series noting that rocky mountain spotted fever presents with "
        "fever, headache and rash, and is associated with thrombocytopenia.",
        journal="Synthetic Case Reports in Medicine",
    ),
    _doc(
        "SYNTH-0006",
        "europepmc",
        "Influenza symptomatology: synthetic meta-analysis",
        DocumentType.META_ANALYSIS,
        date(2024, 11, 30),
        "Synthetic meta-analysis reporting that influenza presents with fever, "
        "headache, myalgia and cough. Influenza is not associated with rash.",
        journal="Synthetic Respiratory Medicine",
    ),
    _doc(
        "SYNTH-0007",
        "pmc",
        "Contradictory synthetic evidence on rash in influenza",
        DocumentType.OBSERVATIONAL_STUDY,
        date(2020, 5, 18),
        "Older synthetic observational report claiming that influenza presents with "
        "rash in a subset of synthetic patients.",
        journal="Synthetic Observational Reports",
    ),
    _doc(
        "SYNTH-0008",
        "bookshelf",
        "Synthetic Textbook of Clinical Evidence, Chapter 4: Febrile exanthems",
        DocumentType.BOOK_CHAPTER,
        date(2023, 1, 1),
        "Synthetic textbook chapter describing febrile exanthems and diagnostic "
        "approaches. Meningococcal meningitis is diagnosed by lumbar puncture and "
        "treated with ceftriaxone.",
        source_category=SourceCategory.MEDICAL_TEXTBOOK,
        full_text=False,
    ),
]

FULL_TEXTS: dict[str, list[DocumentSectionPayload]] = {
    "SYNTH-0001": [
        DocumentSectionPayload(
            title="Abstract",
            section_type="abstract",
            order_index=0,
            paragraphs=[
                "Synthetic systematic review of the clinical presentation of "
                "meningococcal meningitis."
            ],
        ),
        DocumentSectionPayload(
            title="Clinical findings",
            section_type="section",
            order_index=1,
            paragraphs=[
                "Meningococcal meningitis presents with fever in the majority of the "
                "synthetic cases reviewed.",
                "Meningococcal meningitis presents with headache and neck stiffness.",
                "Meningococcal meningitis is associated with rash, typically "
                "petechial in the synthetic dataset.",
            ],
        ),
        DocumentSectionPayload(
            title="Diagnosis",
            section_type="section",
            order_index=2,
            paragraphs=[
                "Meningococcal meningitis is diagnosed by lumbar puncture with "
                "cerebrospinal fluid analysis.",
            ],
        ),
    ],
    "SYNTH-0002": [
        DocumentSectionPayload(
            title="Results",
            section_type="section",
            order_index=0,
            paragraphs=[
                "Meningococcal meningitis is associated with rash in the synthetic "
                "cohort.",
                "Meningococcal meningitis presents with photophobia and fever.",
            ],
        )
    ],
    "SYNTH-0003": [
        DocumentSectionPayload(
            title="Clinical description",
            section_type="section",
            order_index=0,
            paragraphs=[
                "Dengue fever presents with fever, headache and myalgia.",
                "Dengue fever presents with rash during the synthetic critical phase.",
                "Dengue fever is associated with thrombocytopenia and arthralgia.",
            ],
        )
    ],
    "SYNTH-0004": [
        DocumentSectionPayload(
            title="Findings",
            section_type="section",
            order_index=0,
            paragraphs=[
                "Measles presents with fever, cough and rash.",
                "Measles is not associated with headache in this synthetic cohort.",
            ],
        )
    ],
    "SYNTH-0005": [
        DocumentSectionPayload(
            title="Case descriptions",
            section_type="section",
            order_index=0,
            paragraphs=[
                "Rocky mountain spotted fever presents with fever, headache and rash.",
                "Rocky mountain spotted fever is associated with thrombocytopenia.",
            ],
        )
    ],
    "SYNTH-0006": [
        DocumentSectionPayload(
            title="Results",
            section_type="section",
            order_index=0,
            paragraphs=[
                "Influenza presents with fever, headache and myalgia.",
                "Influenza is not associated with rash in the synthetic pooled data.",
            ],
        )
    ],
    "SYNTH-0007": [
        DocumentSectionPayload(
            title="Observations",
            section_type="section",
            order_index=0,
            paragraphs=[
                "Influenza is associated with rash in a synthetic subset of patients.",
            ],
        )
    ],
}


def full_text_for(external_id: str, provider: str) -> FullTextPayload | None:
    sections = FULL_TEXTS.get(external_id)
    if not sections:
        return None
    return FullTextPayload(
        provider=provider,
        external_id=external_id,
        license=SYNTHETIC_LICENSE,
        reuse_allowed=True,
        sections=sections,
        retrieved_at=RETRIEVED_AT,
    )
