"""Curated clinical lexicon.

Deliberately small and explicit: synonym normalization must not depend on an
LLM. Extend with a terminology service (UMLS/SNOMED) when licensing allows.
"""

from dataclasses import dataclass, field

from app.models.enums import EntityType


@dataclass(frozen=True)
class LexiconEntry:
    canonical: str
    entity_type: EntityType
    synonyms: tuple[str, ...] = ()
    mesh_terms: tuple[str, ...] = ()
    external_codes: dict[str, str] = field(default_factory=dict)


LEXICON: tuple[LexiconEntry, ...] = (
    LexiconEntry(
        "fever",
        EntityType.SYMPTOM,
        ("pyrexia", "febrile state", "febrile", "high temperature", "hyperthermia"),
        ("Fever",),
    ),
    LexiconEntry(
        "headache",
        EntityType.SYMPTOM,
        ("cephalalgia", "head pain", "cephalgia"),
        ("Headache",),
    ),
    LexiconEntry(
        "rash",
        EntityType.CLINICAL_SIGN,
        ("exanthem", "skin eruption", "cutaneous eruption", "maculopapular rash"),
        ("Exanthema",),
    ),
    LexiconEntry(
        "neck stiffness",
        EntityType.CLINICAL_SIGN,
        ("nuchal rigidity", "stiff neck", "meningismus"),
        ("Meningism",),
    ),
    LexiconEntry(
        "photophobia",
        EntityType.SYMPTOM,
        ("light sensitivity", "light intolerance"),
        ("Photophobia",),
    ),
    LexiconEntry(
        "myalgia",
        EntityType.SYMPTOM,
        ("muscle pain", "muscle ache", "muscular pain"),
        ("Myalgia",),
    ),
    LexiconEntry(
        "arthralgia",
        EntityType.SYMPTOM,
        ("joint pain", "painful joints"),
        ("Arthralgia",),
    ),
    LexiconEntry("cough", EntityType.SYMPTOM, ("tussis", "coughing"), ("Cough",)),
    LexiconEntry(
        "dyspnea",
        EntityType.SYMPTOM,
        ("shortness of breath", "breathlessness", "dyspnoea"),
        ("Dyspnea",),
    ),
    LexiconEntry(
        "thrombocytopenia",
        EntityType.LABORATORY_FINDING,
        ("low platelet count", "low platelets"),
        ("Thrombocytopenia",),
    ),
    LexiconEntry(
        "leukocytosis",
        EntityType.LABORATORY_FINDING,
        ("elevated white blood cell count", "high wbc"),
        ("Leukocytosis",),
    ),
    LexiconEntry(
        "meningococcal meningitis",
        EntityType.DISEASE,
        ("neisseria meningitidis meningitis", "meningococcal disease"),
        ("Meningitis, Meningococcal",),
    ),
    LexiconEntry(
        "dengue fever",
        EntityType.DISEASE,
        ("dengue", "breakbone fever", "dengue virus infection"),
        ("Dengue",),
    ),
    LexiconEntry(
        "measles",
        EntityType.DISEASE,
        ("rubeola", "morbilli", "measles virus infection"),
        ("Measles",),
    ),
    LexiconEntry(
        "rocky mountain spotted fever",
        EntityType.DISEASE,
        ("rickettsia rickettsii infection", "rmsf"),
        ("Rocky Mountain Spotted Fever",),
    ),
    LexiconEntry(
        "influenza",
        EntityType.DISEASE,
        ("flu", "seasonal influenza", "influenza virus infection"),
        ("Influenza, Human",),
    ),
    LexiconEntry(
        "neisseria meningitidis",
        EntityType.PATHOGEN,
        ("meningococcus",),
        ("Neisseria meningitidis",),
    ),
    LexiconEntry(
        "lumbar puncture",
        EntityType.PROCEDURE,
        ("spinal tap", "csf sampling"),
        ("Spinal Puncture",),
    ),
    LexiconEntry(
        "ceftriaxone",
        EntityType.DRUG,
        ("rocephin",),
        ("Ceftriaxone",),
    ),
    LexiconEntry(
        "meninges",
        EntityType.ANATOMICAL_LOCATION,
        ("meningeal membranes",),
        ("Meninges",),
    ),
)

_TERM_INDEX: dict[str, LexiconEntry] = {}
for _entry in LEXICON:
    _TERM_INDEX[_entry.canonical.lower()] = _entry
    for _synonym in _entry.synonyms:
        _TERM_INDEX[_synonym.lower()] = _entry


def lookup(term: str) -> LexiconEntry | None:
    return _TERM_INDEX.get(term.strip().lower())


def canonical_term(term: str) -> str:
    entry = lookup(term)
    return entry.canonical if entry else term.strip().lower()


def synonyms_for(term: str) -> list[str]:
    entry = lookup(term)
    if entry is None:
        return [term.strip().lower()]
    return [entry.canonical, *entry.synonyms]


def mesh_terms_for(term: str) -> list[str]:
    entry = lookup(term)
    return list(entry.mesh_terms) if entry else []


def all_terms() -> list[str]:
    return sorted(_TERM_INDEX.keys(), key=len, reverse=True)
