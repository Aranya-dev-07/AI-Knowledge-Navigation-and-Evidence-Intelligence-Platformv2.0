"""Unit tests for the Content Intelligence Engine.

Covers content loading, text preprocessing, NLP analysis, claim
extraction, full pipeline orchestration, and the research service
layer. All external/heavy dependencies (spaCy, Sentence Transformers,
Transformers, Whisper, EasyOCR, HTTPX) are mocked so these tests run
without requiring model downloads or network access.
"""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from engines.content.claims import (
    ClaimType,
    ExtractedClaimCandidate,
    normalize_claim_text,
    segment_claim_candidates,
)
from engines.content.loaders import ContentType, LoadedContent, detect_content_type
from engines.content.pipeline import (
    ContentPipelineError,
    ContentPipelineResult,
    PipelineStage,
    run_content_pipeline,
)
from engines.content.preprocess import clean_text, normalize_quotes_and_dashes
from services.research_service import (
    ContentFetchError,
    InvalidResearchRequestError,
    ResearchSessionNotFoundError,
    create_research_session,
)


# ------------------------------------------------------------------
# Content loading
# ------------------------------------------------------------------


class TestContentLoading:
    """Tests for content type detection and the loading stage."""

    def test_detect_content_type_pdf(self) -> None:
        """A '.pdf' extension should be detected as PDF content."""
        assert detect_content_type("document.pdf") == ContentType.PDF

    def test_detect_content_type_image(self) -> None:
        """A '.png' extension should be detected as image content."""
        assert detect_content_type("photo.png") == ContentType.IMAGE

    def test_detect_content_type_web_page(self) -> None:
        """An http(s) URL should be detected as a web page."""
        assert detect_content_type("https://example.com/article") == ContentType.WEB_PAGE

    def test_detect_content_type_unknown(self) -> None:
        """An unrecognized extension should be detected as unknown."""
        assert detect_content_type("file.xyz") == ContentType.UNKNOWN

    def test_load_local_file_success(self, tmp_path) -> None:
        """Loading a plain text file should return its contents."""
        file_path = tmp_path / "sample.txt"
        file_path.write_text("Hello TrustLens", encoding="utf-8")

        from engines.content.loaders import load_local_file

        result = load_local_file(str(file_path))

        assert isinstance(result, LoadedContent)
        assert result.text == "Hello TrustLens"
        assert result.content_type == ContentType.TEXT
        assert result.metadata["file_size_bytes"] > 0

    def test_load_local_file_missing_raises(self, tmp_path) -> None:
        """Loading a nonexistent file should raise FileNotFoundError."""
        from engines.content.loaders import load_local_file

        missing_path = tmp_path / "does_not_exist.txt"

        with pytest.raises(FileNotFoundError):
            load_local_file(str(missing_path))

    @pytest.mark.asyncio
    async def test_load_web_page_success(self) -> None:
        """Loading a web page should extract text and metadata from the
        HTML response.
        """
        from engines.content.loaders import load_web_page

        mock_response = MagicMock()
        mock_response.text = "<html><head><title>Test</title></head><body>Body text</body></html>"
        mock_response.content = b"<html></html>"
        mock_response.status_code = 200
        mock_response.url = "https://example.com"
        mock_response.headers = {"content-type": "text/html"}
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None

        with patch("engines.content.loaders.httpx.AsyncClient", return_value=mock_client):
            result = await load_web_page("https://example.com")

        assert result.content_type == ContentType.WEB_PAGE
        assert "Body text" in result.text
        assert result.metadata["status_code"] == 200

    @pytest.mark.asyncio
    async def test_load_web_page_http_error_propagates(self) -> None:
        """An HTTP error from the client should propagate to the
        caller.
        """
        import httpx

        from engines.content.loaders import load_web_page

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=httpx.ConnectError("failed"))
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None

        with patch("engines.content.loaders.httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(httpx.ConnectError):
                await load_web_page("https://unreachable.example.com")


# ------------------------------------------------------------------
# Text preprocessing
# ------------------------------------------------------------------


class TestPreprocessing:
    """Tests for text cleaning, normalization, and language detection."""

    def test_clean_text_collapses_whitespace(self) -> None:
        """Multiple spaces and tabs should collapse into a single
        space.
        """
        assert clean_text("Hello    world\t\ttoday") == "Hello world today"

    def test_clean_text_strips_urls(self) -> None:
        """URLs should be removed when strip_urls is True."""
        result = clean_text("Visit https://example.com now", strip_urls=True)
        assert "https://example.com" not in result

    def test_normalize_quotes_and_dashes(self) -> None:
        """Smart quotes should be replaced with ASCII equivalents."""
        result = normalize_quotes_and_dashes("\u201cHello\u201d \u2014 world")
        assert result == '"Hello" - world'

    def test_detect_language_empty_text(self) -> None:
        """Detecting language on empty text should return None with
        zero confidence.
        """
        from engines.content.preprocess import detect_language

        result = detect_language("   ")
        assert result["language"] is None
        assert result["confidence"] == 0.0

    def test_detect_language_handles_exception(self) -> None:
        """A LangDetectException should be handled gracefully."""
        from langdetect import LangDetectException

        from engines.content.preprocess import detect_language

        with patch(
            "engines.content.preprocess.detect_langs",
            side_effect=LangDetectException(0, "no features"),
        ):
            result = detect_language("some text")

        assert result["language"] is None
        assert result["confidence"] == 0.0


# ------------------------------------------------------------------
# NLP analysis
# ------------------------------------------------------------------


class TestAnalysis:
    """Tests for entity extraction, keywords, topics, and embeddings."""

    def test_extract_entities_uses_spacy_pipeline(self) -> None:
        """extract_entities should map spaCy doc.ents into dictionaries."""
        from engines.content import analysis

        mock_ent = SimpleNamespace(text="Anthropic", label_="ORG", start_char=0, end_char=9)
        mock_doc = SimpleNamespace(ents=[mock_ent])
        mock_nlp = MagicMock(return_value=mock_doc)

        with patch("engines.content.analysis.get_nlp_model", return_value=mock_nlp):
            entities = analysis.extract_entities("Anthropic released a paper.")

        assert entities == [
            {"text": "Anthropic", "label": "ORG", "start_char": 0, "end_char": 9}
        ]

    def test_summarize_entity_counts(self) -> None:
        """summarize_entity_counts should tally entities by label."""
        from engines.content.analysis import summarize_entity_counts

        entities = [
            {"text": "A", "label": "ORG", "start_char": 0, "end_char": 1},
            {"text": "B", "label": "ORG", "start_char": 2, "end_char": 3},
            {"text": "C", "label": "PERSON", "start_char": 4, "end_char": 5},
        ]

        counts = summarize_entity_counts(entities)
        assert counts == {"ORG": 2, "PERSON": 1}

    def test_generate_embedding_normalizes_and_returns_list(self) -> None:
        """generate_embedding should return a plain list of floats."""
        from engines.content import analysis

        mock_model = MagicMock()
        mock_model.encode.return_value = MagicMock(tolist=lambda: [0.1, 0.2, 0.3])

        with patch("engines.content.analysis.get_embedding_model", return_value=mock_model):
            embedding = analysis.generate_embedding("some text")

        assert embedding == [0.1, 0.2, 0.3]

    def test_classify_text_requires_labels(self) -> None:
        """classify_text should raise ValueError for an empty label
        list.
        """
        from engines.content.analysis import classify_text

        with pytest.raises(ValueError):
            classify_text("some text", [])

    def test_classify_text_returns_top_label(self) -> None:
        """classify_text should return the top-scoring label and
        confidence.
        """
        from engines.content import analysis

        mock_classifier = MagicMock(
            return_value={"labels": ["news", "opinion"], "scores": [0.9, 0.1]}
        )

        with patch("engines.content.analysis.get_zero_shot_classifier", return_value=mock_classifier):
            result = analysis.classify_text("Breaking news today", ["news", "opinion"])

        assert result["predicted_label"] == "news"
        assert result["confidence"] == 0.9


# ------------------------------------------------------------------
# Claim extraction
# ------------------------------------------------------------------


class TestClaimExtraction:
    """Tests for claim segmentation, normalization, and identification."""

    def test_normalize_claim_text_strips_quotes_and_whitespace(self) -> None:
        """normalize_claim_text should collapse whitespace and strip
        wrapping quotes.
        """
        result = normalize_claim_text('  "The sky   is blue"  ')
        assert result == "The sky is blue"

    def test_segment_claim_candidates_filters_questions(self) -> None:
        """Sentences ending in '?' should be excluded from candidates."""
        mock_token = SimpleNamespace(pos_="VERB")
        mock_doc = SimpleNamespace(__iter__=lambda self: iter([mock_token]))
        mock_nlp = MagicMock(return_value=mock_doc)

        with patch("engines.content.claims.get_nlp_model", return_value=mock_nlp), patch(
            "engines.content.claims.segment_sentences",
            return_value=["The Earth orbits the Sun.", "Is this true?"],
        ):
            candidates = segment_claim_candidates("irrelevant raw text")

        assert candidates == ["The Earth orbits the Sun."]

    def test_identify_claim_accepts_high_confidence_factual_sentence(self) -> None:
        """A sentence classified as a high-confidence factual claim
        should be accepted.
        """
        from engines.content import claims as claims_module

        mock_classification = {"claim_type": ClaimType.FACTUAL, "confidence": 0.9}

        with patch.object(
            claims_module, "classify_statement_type", return_value=mock_classification
        ), patch.object(claims_module, "extract_entities", return_value=[]):
            result = claims_module.identify_claim("Water boils at 100 degrees Celsius.")

        assert isinstance(result, ExtractedClaimCandidate)
        assert result.claim_type == ClaimType.FACTUAL
        assert result.confidence == 0.9

    def test_identify_claim_rejects_low_confidence(self) -> None:
        """A sentence with low factual-claim confidence should be
        rejected (returns None).
        """
        from engines.content import claims as claims_module

        mock_classification = {"claim_type": ClaimType.FACTUAL, "confidence": 0.2}

        with patch.object(
            claims_module, "classify_statement_type", return_value=mock_classification
        ):
            result = claims_module.identify_claim("This might possibly be true.")

        assert result is None

    def test_identify_claim_downgrades_opinion_markers(self) -> None:
        """A sentence containing an opinion marker should be
        downgraded and rejected even with a high raw score.
        """
        from engines.content import claims as claims_module

        mock_classification = {"claim_type": ClaimType.FACTUAL, "confidence": 0.9}

        with patch.object(
            claims_module, "classify_statement_type", return_value=mock_classification
        ):
            result = claims_module.identify_claim("I think the sky is blue.")

        assert result is None


# ------------------------------------------------------------------
# Pipeline execution
# ------------------------------------------------------------------


class TestPipelineExecution:
    """Tests for the full content pipeline orchestration."""

    @pytest.mark.asyncio
    async def test_run_content_pipeline_success(self) -> None:
        """A successful run should return a populated
        ContentPipelineResult with all stages completed.
        """
        loaded = LoadedContent(
            content_type=ContentType.TEXT,
            source="sample.txt",
            text="The Earth orbits the Sun.",
            metadata={"file_size_bytes": 42},
        )
        preprocessed = {
            "cleaned_text": "The Earth orbits the Sun.",
            "sentences": ["The Earth orbits the Sun."],
            "tokens": ["The", "Earth", "orbits", "the", "Sun"],
            "significant_tokens": ["Earth", "orbits", "Sun"],
            "language": {"language": "en", "confidence": 0.99},
            "statistics": {"word_count": 5},
        }
        summary = {
            "entities": [{"text": "Earth", "label": "LOC", "start_char": 4, "end_char": 9}],
            "entity_counts": {"LOC": 1},
            "keywords": [{"keyword": "Earth", "relevance_score": 0.8}],
            "topics": [{"topic": "science", "score": 0.7}],
            "sentence_count": 1,
            "primary_topic": "science",
        }
        claim = ExtractedClaimCandidate(
            text="The Earth orbits the Sun.",
            original_sentence="The Earth orbits the Sun.",
            claim_type=ClaimType.FACTUAL,
            confidence=0.95,
        )

        with patch(
            "engines.content.pipeline.load_content", new=AsyncMock(return_value=loaded)
        ), patch(
            "engines.content.pipeline.preprocess_text", return_value=preprocessed
        ), patch(
            "engines.content.pipeline.build_content_summary", return_value=summary
        ), patch(
            "engines.content.pipeline.generate_embedding", return_value=[0.1, 0.2]
        ), patch(
            "engines.content.pipeline.extract_claims", return_value=[claim]
        ), patch(
            "engines.content.pipeline.enrich_metadata",
            return_value={"language": "en", "statistics": {"word_count": 5}},
        ):
            result = await run_content_pipeline("sample.txt")

        assert isinstance(result, ContentPipelineResult)
        assert result.cleaned_text == "The Earth orbits the Sun."
        assert result.language == "en"
        assert len(result.claims) == 1
        assert PipelineStage.CLAIM_EXTRACTION in result.completed_stages

    @pytest.mark.asyncio
    async def test_run_content_pipeline_skip_claim_extraction(self) -> None:
        """When skip_claim_extraction is True, the claim extraction
        stage should not run and claims should be empty.
        """
        loaded = LoadedContent(
            content_type=ContentType.TEXT, source="sample.txt", text="Some text.", metadata={}
        )
        preprocessed = {
            "cleaned_text": "Some text.",
            "sentences": ["Some text."],
            "tokens": [],
            "significant_tokens": [],
            "language": {"language": "en", "confidence": 0.9},
            "statistics": {"word_count": 2},
        }
        summary = {
            "entities": [],
            "entity_counts": {},
            "keywords": [],
            "topics": [],
            "sentence_count": 1,
            "primary_topic": None,
        }

        with patch(
            "engines.content.pipeline.load_content", new=AsyncMock(return_value=loaded)
        ), patch(
            "engines.content.pipeline.preprocess_text", return_value=preprocessed
        ), patch(
            "engines.content.pipeline.build_content_summary", return_value=summary
        ), patch(
            "engines.content.pipeline.generate_embedding", return_value=[]
        ), patch(
            "engines.content.pipeline.extract_claims"
        ) as mock_extract_claims, patch(
            "engines.content.pipeline.enrich_metadata", return_value={}
        ):
            result = await run_content_pipeline("sample.txt", skip_claim_extraction=True)

        mock_extract_claims.assert_not_called()
        assert result.claims == []
        assert PipelineStage.CLAIM_EXTRACTION not in result.completed_stages

    @pytest.mark.asyncio
    async def test_run_content_pipeline_loading_failure_raises_pipeline_error(self) -> None:
        """A loader failure should be wrapped in a ContentPipelineError
        tagged with the LOADING stage.
        """
        with patch(
            "engines.content.pipeline.load_content",
            new=AsyncMock(side_effect=RuntimeError("network down")),
        ):
            with pytest.raises(ContentPipelineError) as exc_info:
                await run_content_pipeline("https://unreachable.example.com")

        assert exc_info.value.stage == PipelineStage.LOADING


# ------------------------------------------------------------------
# Research service
# ------------------------------------------------------------------


class FakeAsyncSession:
    """A minimal fake AsyncSession supporting the operations used by
    research_service, for isolated unit testing without a real
    database.
    """

    def __init__(self) -> None:
        """Initialize the fake session's in-memory state."""
        self.added: list[object] = []
        self.committed = False

    def add(self, obj: object) -> None:
        """Record an object as added to the session."""
        self.added.append(obj)

    async def flush(self) -> None:
        """Simulate assigning a primary key on flush."""
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()

    async def commit(self) -> None:
        """Mark the session as committed."""
        self.committed = True

    async def refresh(self, obj: object) -> None:
        """No-op refresh for the fake session."""
        return None

    async def __aenter__(self) -> "FakeAsyncSession":
        """Support use as an async context manager."""
        return self

    async def __aexit__(self, *args: object) -> None:
        """Support use as an async context manager."""
        return None


class TestResearchService:
    """Tests for the research service layer, with the database and
    content pipeline mocked.
    """

    @pytest.mark.asyncio
    async def test_create_research_session_requires_title(self) -> None:
        """A blank title should raise InvalidResearchRequestError."""
        from database.schemas import ResearchRequest

        payload = ResearchRequest(title="   ", description=None, raw_text=None)

        with pytest.raises(InvalidResearchRequestError):
            await create_research_session(payload, user_id=uuid.uuid4())

    @pytest.mark.asyncio
    async def test_create_research_session_without_raw_text(self) -> None:
        """Creating a session without raw_text should skip analysis and
        remain in PENDING status.
        """
        from database.schemas import ResearchRequest

        payload = ResearchRequest(title="My Research", description="desc", raw_text=None)
        fake_session = FakeAsyncSession()

        with patch(
            "services.research_service.async_session_factory", return_value=fake_session
        ):
            response = await create_research_session(payload, user_id=uuid.uuid4())

        assert response.title == "My Research"
        assert fake_session.committed is True

    @pytest.mark.asyncio
    async def test_create_research_session_analysis_failure_raises(self) -> None:
        """A failure during raw-text analysis should raise
        InvalidResearchRequestError.
        """
        from database.schemas import ResearchRequest

        payload = ResearchRequest(title="My Research", description=None, raw_text="Some text.")
        fake_session = FakeAsyncSession()

        with patch(
            "services.research_service.async_session_factory", return_value=fake_session
        ), patch(
            "services.research_service._run_text_analysis",
            new=AsyncMock(side_effect=ContentFetchError("analysis failed")),
        ):
            with pytest.raises(InvalidResearchRequestError):
                await create_research_session(payload, user_id=uuid.uuid4())

    @pytest.mark.asyncio
    async def test_get_owned_project_not_found_raises(self) -> None:
        """Fetching a project that does not belong to the user should
        raise ResearchSessionNotFoundError.
        """
        from services.research_service import _get_owned_project

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None

        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ResearchSessionNotFoundError):
            await _get_owned_project(mock_session, uuid.uuid4(), uuid.uuid4())