"""Unit tests for the Evidence Intelligence Engine.

Covers evidence retrieval (Crossref, Semantic Scholar, arXiv,
Wikipedia), duplicate removal, credibility scoring, relevance ranking,
citation generation, and full pipeline orchestration. All external
APIs and heavy ML dependencies are mocked so these tests run without
network access or model downloads.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from core.system import ExternalServiceError
from engines.evidence.citations import (
    CitationStyle,
    format_apa,
    format_doi,
    generate_bibtex,
    validate_citation,
)
from engines.evidence.pipeline import (
    EvidencePackage,
    EvidencePipelineError,
    EvidencePipelineStage,
    run_evidence_pipeline,
)
from engines.evidence.processing import (
    EvidenceStance,
    ProcessedEvidence,
    normalize_scores,
    score_credibility,
)
from engines.evidence.retrieval import (
    EvidenceSourceType,
    RawEvidenceItem,
    deduplicate_evidence,
    search_crossref,
)


# ------------------------------------------------------------------
# Shared fixtures / fakes
# ------------------------------------------------------------------


def _make_raw_item(
    title: str = "Sample Study on Climate Change",
    doi: str | None = "10.1000/abc123",
    source_type: EvidenceSourceType = EvidenceSourceType.CROSSREF,
    citation_count: int | None = 50,
    authors: list[str] | None = None,
    published_at: str | None = "2023-05-01",
) -> RawEvidenceItem:
    """Build a RawEvidenceItem for use across evidence tests.

    Args:
        title: The item's title.
        doi: The item's DOI, if any.
        source_type: Which source the item is attributed to.
        citation_count: Reported citation count, if any.
        authors: List of author names.
        published_at: Publication date string.

    Returns:
        RawEvidenceItem: The constructed test item.
    """
    return RawEvidenceItem(
        title=title,
        authors=authors or ["Jane Smith", "John Doe"],
        summary="This study examines long-term trends in global temperature and precipitation.",
        url="https://example.com/study",
        doi=doi,
        source_type=source_type,
        published_at=published_at,
        citation_count=citation_count,
        raw={},
    )


class FakeAsyncClient:
    """A minimal fake httpx.AsyncClient for mocking retrieval requests."""

    def __init__(self, response: httpx.Response | None = None, error: Exception | None = None) -> None:
        """Initialize the fake client with a canned response or error."""
        self._response = response
        self._error = error
        self.headers: dict[str, str] = {}

    async def request(self, method: str, url: str, params: dict | None = None) -> httpx.Response:
        """Simulate an HTTP request, returning the canned response or
        raising the configured error.
        """
        if self._error:
            raise self._error
        return self._response

    async def __aenter__(self) -> "FakeAsyncClient":
        """Support use as an async context manager."""
        return self

    async def __aexit__(self, *args: object) -> None:
        """Support use as an async context manager."""
        return None


def _make_response(json_payload: dict, status_code: int = 200) -> httpx.Response:
    """Build a mock httpx.Response with a JSON body.

    Args:
        json_payload: The JSON payload to embed in the response.
        status_code: The HTTP status code to simulate.

    Returns:
        httpx.Response: A real httpx.Response object for realistic
            behavior (e.g. raise_for_status).
    """
    request = httpx.Request("GET", "https://api.crossref.org/works")
    return httpx.Response(status_code=status_code, json=json_payload, request=request)


# ------------------------------------------------------------------
# Evidence retrieval
# ------------------------------------------------------------------


class TestEvidenceRetrieval:
    """Tests for external evidence source search functions."""

    @pytest.mark.asyncio
    async def test_search_crossref_success(self) -> None:
        """A successful Crossref search should return normalized
        evidence items.
        """
        payload = {
            "message": {
                "items": [
                    {
                        "title": ["Climate Trends"],
                        "author": [{"given": "Jane", "family": "Smith"}],
                        "DOI": "10.1000/xyz",
                        "URL": "https://doi.org/10.1000/xyz",
                        "abstract": "An abstract.",
                        "is-referenced-by-count": 12,
                    }
                ]
            }
        }
        response = _make_response(payload)
        fake_client = FakeAsyncClient(response=response)

        with patch("engines.evidence.retrieval._build_client", return_value=fake_client):
            results = await search_crossref("climate change")

        assert len(results) == 1
        assert results[0].title == "Climate Trends"
        assert results[0].source_type == EvidenceSourceType.CROSSREF
        assert results[0].citation_count == 12

    @pytest.mark.asyncio
    async def test_search_crossref_retries_then_fails(self) -> None:
        """Persistent transport errors should exhaust retries and raise
        ExternalServiceError.
        """
        fake_client = FakeAsyncClient(error=httpx.ConnectError("connection refused"))

        with patch("engines.evidence.retrieval._build_client", return_value=fake_client), patch(
            "engines.evidence.retrieval.asyncio.sleep", new=AsyncMock()
        ):
            with pytest.raises(ExternalServiceError):
                await search_crossref("climate change", limit=5)

    @pytest.mark.asyncio
    async def test_search_wikipedia_success(self) -> None:
        """A successful Wikipedia search should return normalized
        evidence items with cleaned snippets.
        """
        from engines.evidence.retrieval import search_wikipedia

        payload = {
            "query": {
                "search": [
                    {
                        "title": "Climate change",
                        "snippet": "Climate change refers to <span>long-term</span> shifts.",
                        "timestamp": "2023-01-01T00:00:00Z",
                    }
                ]
            }
        }
        response = _make_response(payload)
        fake_client = FakeAsyncClient(response=response)

        with patch("engines.evidence.retrieval._build_client", return_value=fake_client):
            results = await search_wikipedia("climate change")

        assert len(results) == 1
        assert results[0].source_type == EvidenceSourceType.WIKIPEDIA
        assert "<span>" not in results[0].summary

    @pytest.mark.asyncio
    async def test_lookup_doi_not_found_returns_none(self) -> None:
        """A 404 response from Crossref DOI lookup should return None
        rather than raising.
        """
        from engines.evidence.retrieval import lookup_doi

        with patch(
            "engines.evidence.retrieval._request_with_retries",
            new=AsyncMock(
                side_effect=ExternalServiceError("not found", details={"error": "404 Not Found"})
            ),
        ):
            result = await lookup_doi("10.1000/missing")

        assert result is None


# ------------------------------------------------------------------
# Duplicate removal
# ------------------------------------------------------------------


class TestDuplicateRemoval:
    """Tests for evidence deduplication across sources."""

    def test_deduplicate_by_doi(self) -> None:
        """Items sharing the same DOI should be deduplicated, keeping
        the first occurrence.
        """
        item_a = _make_raw_item(title="Study A", doi="10.1000/same")
        item_b = _make_raw_item(title="Study A Duplicate", doi="10.1000/same")

        result = deduplicate_evidence([item_a, item_b])

        assert len(result) == 1
        assert result[0].title == "Study A"

    def test_deduplicate_by_normalized_title_when_no_doi(self) -> None:
        """Items with no DOI should be deduplicated by normalized
        title.
        """
        item_a = _make_raw_item(title="Climate Change: Effects!", doi=None)
        item_b = _make_raw_item(title="climate change effects", doi=None)

        result = deduplicate_evidence([item_a, item_b])

        assert len(result) == 1

    def test_deduplicate_keeps_distinct_items(self) -> None:
        """Items with different DOIs/titles should both be retained."""
        item_a = _make_raw_item(title="Study A", doi="10.1000/a")
        item_b = _make_raw_item(title="Study B", doi="10.1000/b")

        result = deduplicate_evidence([item_a, item_b])

        assert len(result) == 2


# ------------------------------------------------------------------
# Credibility scoring & ranking
# ------------------------------------------------------------------


class TestCredibilityAndRanking:
    """Tests for credibility scoring, score normalization, and
    relevance-based ranking.
    """

    def test_score_credibility_academic_source_higher_than_wikipedia(self) -> None:
        """A Crossref item should score higher credibility than an
        equivalent Wikipedia item.
        """
        academic_item = _make_raw_item(source_type=EvidenceSourceType.CROSSREF, citation_count=100)
        wiki_item = _make_raw_item(source_type=EvidenceSourceType.WIKIPEDIA, citation_count=None)

        academic_score = score_credibility(academic_item)
        wiki_score = score_credibility(wiki_item)

        assert academic_score > wiki_score
        assert 0.0 <= academic_score <= 1.0
        assert 0.0 <= wiki_score <= 1.0

    def test_score_credibility_caps_at_one(self) -> None:
        """Credibility score should never exceed 1.0 regardless of
        citation count.
        """
        item = _make_raw_item(source_type=EvidenceSourceType.CROSSREF, citation_count=10_000_000)
        assert score_credibility(item) <= 1.0

    def test_normalize_scores_scales_to_unit_range(self) -> None:
        """normalize_scores should min-max scale values into [0, 1]."""
        result = normalize_scores([10.0, 20.0, 30.0])

        assert result[0] == 0.0
        assert result[-1] == 1.0
        assert 0.0 <= result[1] <= 1.0

    def test_normalize_scores_handles_identical_values(self) -> None:
        """Identical input scores should all normalize to 1.0 rather
        than raising a division error.
        """
        result = normalize_scores([5.0, 5.0, 5.0])
        assert result == [1.0, 1.0, 1.0]

    def test_normalize_scores_empty_input(self) -> None:
        """Normalizing an empty list should return an empty list."""
        assert normalize_scores([]) == []

    def test_split_by_stance_groups_correctly(self) -> None:
        """split_by_stance should group processed evidence by their
        stance label.
        """
        from engines.evidence.processing import split_by_stance

        supporting = ProcessedEvidence(
            title="A", summary="s", url=None, doi=None,
            source_type=EvidenceSourceType.CROSSREF, stance=EvidenceStance.SUPPORTING,
            credibility_score=0.8, relevance_score=0.7, confidence=0.75,
        )
        contradicting = ProcessedEvidence(
            title="B", summary="s", url=None, doi=None,
            source_type=EvidenceSourceType.ARXIV, stance=EvidenceStance.CONTRADICTING,
            credibility_score=0.6, relevance_score=0.5, confidence=0.55,
        )

        grouped = split_by_stance([supporting, contradicting])

        assert grouped["supporting"] == [supporting]
        assert grouped["contradicting"] == [contradicting]
        assert grouped["neutral"] == []


# ------------------------------------------------------------------
# Citation generation
# ------------------------------------------------------------------


class TestCitationGeneration:
    """Tests for citation formatting and validation."""

    def test_format_doi_normalizes_various_inputs(self) -> None:
        """format_doi should normalize prefixed and bare DOIs to the
        same canonical URL.
        """
        assert format_doi("10.1000/xyz") == "https://doi.org/10.1000/xyz"
        assert format_doi("https://doi.org/10.1000/xyz") == "https://doi.org/10.1000/xyz"
        assert format_doi("doi:10.1000/xyz") == "https://doi.org/10.1000/xyz"
        assert format_doi(None) is None

    def test_format_apa_with_complete_metadata(self) -> None:
        """A fully populated item should produce a complete APA
        citation.
        """
        item = _make_raw_item()
        citation = format_apa(item)

        assert citation.style == CitationStyle.APA
        assert citation.is_complete is True
        assert "Smith" in citation.formatted
        assert "2023" in citation.formatted

    def test_format_apa_with_missing_metadata_degrades_gracefully(self) -> None:
        """An item with no authors or date should still produce a
        usable citation, flagged as incomplete.
        """
        item = _make_raw_item(authors=[], published_at=None, doi=None)
        citation = format_apa(item)

        assert citation.is_complete is False
        assert "Unknown Author" in citation.formatted
        assert "(n.d.)" in citation.formatted

    def test_generate_bibtex_produces_valid_structure(self) -> None:
        """generate_bibtex should produce a well-formed @entry{...}
        block.
        """
        item = _make_raw_item()
        citation = generate_bibtex(item)

        assert citation.formatted.startswith("@misc{")
        assert "title = {Sample Study on Climate Change}" in citation.formatted
        assert citation.formatted.strip().endswith("}")

    def test_validate_citation_flags_missing_link(self) -> None:
        """A citation with no URL or DOI should be marked invalid with
        a relevant warning.
        """
        item = _make_raw_item(doi=None)
        item.url = None
        citation = format_apa(item)

        validation = validate_citation(citation)

        assert validation["is_valid"] is False
        assert any("URL" in w or "DOI" in w for w in validation["warnings"])

    def test_validate_citation_passes_for_complete_citation(self) -> None:
        """A fully populated citation should pass validation with no
        warnings.
        """
        item = _make_raw_item()
        citation = format_apa(item)

        validation = validate_citation(citation)

        assert validation["is_valid"] is True
        assert validation["warnings"] == []


# ------------------------------------------------------------------
# Pipeline execution
# ------------------------------------------------------------------


class TestPipelineExecution:
    """Tests for the full evidence pipeline orchestration."""

    @pytest.mark.asyncio
    async def test_run_evidence_pipeline_success(self) -> None:
        """A successful run should return a populated EvidencePackage
        with all stages completed.
        """
        raw_items = [_make_raw_item()]
        processed_item = ProcessedEvidence(
            title="Sample Study on Climate Change",
            summary="A study.",
            url="https://example.com/study",
            doi="10.1000/abc123",
            source_type=EvidenceSourceType.CROSSREF,
            stance=EvidenceStance.SUPPORTING,
            credibility_score=0.85,
            relevance_score=0.8,
            confidence=0.82,
        )

        with patch(
            "engines.evidence.pipeline.aggregate_evidence", new=AsyncMock(return_value=raw_items)
        ), patch(
            "engines.evidence.pipeline.process_evidence", return_value=[processed_item]
        ), patch(
            "engines.evidence.pipeline.generate_reference_list", return_value=[]
        ):
            package = await run_evidence_pipeline(
                "The climate is changing.", claim_id="claim-1"
            )

        assert isinstance(package, EvidencePackage)
        assert package.claim_id == "claim-1"
        assert package.total_sources_retrieved == 1
        assert package.total_sources_retained == 1
        assert len(package.supporting_evidence) == 1
        assert EvidencePipelineStage.CITATION_GENERATION in package.completed_stages

    @pytest.mark.asyncio
    async def test_run_evidence_pipeline_retrieval_failure_raises(self) -> None:
        """A retrieval failure should raise EvidencePipelineError
        tagged with the RETRIEVAL stage.
        """
        with patch(
            "engines.evidence.pipeline.aggregate_evidence",
            new=AsyncMock(side_effect=RuntimeError("all sources down")),
        ):
            with pytest.raises(EvidencePipelineError) as exc_info:
                await run_evidence_pipeline("The climate is changing.")

        assert exc_info.value.stage == EvidencePipelineStage.RETRIEVAL

    @pytest.mark.asyncio
    async def test_run_evidence_pipeline_processing_failure_raises(self) -> None:
        """A processing failure should raise EvidencePipelineError
        tagged with the PROCESSING stage.
        """
        raw_items = [_make_raw_item()]

        with patch(
            "engines.evidence.pipeline.aggregate_evidence", new=AsyncMock(return_value=raw_items)
        ), patch(
            "engines.evidence.pipeline.process_evidence",
            side_effect=RuntimeError("embedding model unavailable"),
        ):
            with pytest.raises(EvidencePipelineError) as exc_info:
                await run_evidence_pipeline("The climate is changing.")

        assert exc_info.value.stage == EvidencePipelineStage.PROCESSING

    @pytest.mark.asyncio
    async def test_run_evidence_pipeline_batch_isolates_failures(self) -> None:
        """A batch run should isolate individual claim failures without
        aborting the whole batch.
        """
        from engines.evidence.pipeline import run_evidence_pipeline_batch

        good_package = EvidencePackage(
            claim_id="1",
            claim_text="Good claim",
            supporting_evidence=[],
            contradicting_evidence=[],
            neutral_evidence=[],
            citations={},
            total_sources_retrieved=0,
            total_sources_retained=0,
            processing_time_seconds=0.01,
        )

        async def _fake_run(claim_text: str, **kwargs: object):
            """Simulate one claim succeeding and one claim failing."""
            if claim_text == "Good claim":
                return good_package
            raise EvidencePipelineError(
                stage=EvidencePipelineStage.RETRIEVAL,
                claim_text=claim_text,
                message="failed",
            )

        with patch("engines.evidence.pipeline.run_evidence_pipeline", side_effect=_fake_run):
            results = await run_evidence_pipeline_batch(
                [{"id": "1", "text": "Good claim"}, {"id": "2", "text": "Bad claim"}]
            )

        assert results[0] is good_package
        assert isinstance(results[1], EvidencePipelineError)