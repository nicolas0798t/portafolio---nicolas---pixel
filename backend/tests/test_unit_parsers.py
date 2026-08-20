"""Source parsing unit tests (offline payloads, no provider is contacted)."""

from datetime import date

from app.models.enums import DocumentType
from app.providers.evidence.parsers import (
    parse_esearch_ids,
    parse_europepmc_search,
    parse_pmc_full_text,
    parse_pubmed_article_set,
)

PUBMED_XML = """<?xml version="1.0"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>12345678</PMID>
      <Article>
        <Journal>
          <JournalIssue><PubDate><Year>2023</Year><Month>Mar</Month><Day>04</Day></PubDate></JournalIssue>
          <Title>Journal of Test Medicine</Title>
        </Journal>
        <ArticleTitle>Fever and rash in adults: a systematic review</ArticleTitle>
        <Abstract>
          <AbstractText>Fever with rash requires structured assessment.</AbstractText>
        </Abstract>
        <AuthorList>
          <Author><LastName>Morgan</LastName><Initials>A</Initials></Author>
        </AuthorList>
        <Language>eng</Language>
        <PublicationTypeList>
          <PublicationType>Systematic Review</PublicationType>
        </PublicationTypeList>
      </Article>
      <MeshHeadingList>
        <MeshHeading><DescriptorName>Fever</DescriptorName></MeshHeading>
      </MeshHeadingList>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="doi">10.1000/test.2023</ArticleId>
        <ArticleId IdType="pmc">PMC7654321</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>
"""

PMC_XML = """<?xml version="1.0"?>
<article>
  <front>
    <article-meta>
      <article-id pub-id-type="pmc">7654321</article-id>
      <title-group><article-title>Fever and rash in adults</article-title></title-group>
      <permissions>
        <license license-type="open-access" xmlns:xlink="http://www.w3.org/1999/xlink"
                 xlink:href="https://creativecommons.org/licenses/by/4.0/">
          <license-p>This is an open access article distributed under CC BY.</license-p>
        </license>
      </permissions>
    </article-meta>
  </front>
  <body>
    <sec><title>Clinical features</title>
      <p>Fever is the most frequent presenting sign.</p>
      <p>Rash may appear after the third day.</p>
    </sec>
  </body>
</article>
"""

EUROPEPMC_JSON = {
    "hitCount": 1,
    "resultList": {
        "result": [
            {
                "id": "38000001",
                "source": "MED",
                "pmid": "38000001",
                "pmcid": "PMC8000001",
                "doi": "10.1000/europepmc.1",
                "title": "Headache and fever: an observational study",
                "authorString": "Vance R, Sol R.",
                "journalTitle": "European Test Journal",
                "firstPublicationDate": "2024-02-15",
                "pubType": "journal article",
                "isOpenAccess": "Y",
                "abstractText": "Headache with fever in the emergency department.",
                "fullTextUrlList": {
                    "fullTextUrl": [
                        {
                            "url": "https://europepmc.org/article/MED/38000001",
                            "documentStyle": "html",
                        }
                    ]
                },
            }
        ]
    },
}


def test_parse_pubmed_article_set_keeps_full_provenance() -> None:
    documents = parse_pubmed_article_set(PUBMED_XML)
    assert len(documents) == 1
    document = documents[0]
    assert document.provider == "pubmed"
    assert document.pmid == "12345678"
    assert document.pmcid == "PMC7654321"
    assert document.doi == "10.1000/test.2023"
    assert document.publication_date == date(2023, 3, 4)
    assert document.document_type == DocumentType.SYSTEMATIC_REVIEW
    assert document.authors == ["Morgan A"]
    assert document.journal == "Journal of Test Medicine"
    assert document.source_metadata["mesh_terms"] == ["Fever"]
    assert document.retrieved_at is not None


def test_parse_pubmed_article_set_ignores_records_without_pmid() -> None:
    empty = "<PubmedArticleSet><PubmedArticle/></PubmedArticleSet>"
    assert parse_pubmed_article_set(empty) == []


def test_parse_pmc_full_text_reads_sections_and_license() -> None:
    payload = parse_pmc_full_text(PMC_XML)
    assert payload is not None
    assert payload.license == "CC BY"
    assert payload.reuse_allowed is True
    assert [section.title for section in payload.sections] == ["Clinical features"]
    assert len(payload.sections[0].paragraphs) == 2
    assert "Fever is the most frequent" in payload.plain_text


def test_parse_esearch_ids() -> None:
    ids, total = parse_esearch_ids(
        {"esearchresult": {"idlist": ["1", "2"], "count": "42"}}
    )
    assert ids == ["1", "2"]
    assert total == 42


def test_parse_europepmc_search_uses_provider_supplied_url() -> None:
    documents = parse_europepmc_search(EUROPEPMC_JSON)
    assert len(documents) == 1
    document = documents[0]
    assert document.provider == "europepmc"
    assert document.external_id == "38000001"
    assert document.doi == "10.1000/europepmc.1"
    assert document.publication_date == date(2024, 2, 15)
    assert document.url == "https://europepmc.org/article/MED/38000001"
    assert document.authors
