"""NLP analysis utilities for processed content.

Implements the analytical layer of the Content Intelligence Engine:
named entity recognition, keyword extraction, topic extraction, text
classification, semantic embeddings, and content summary metadata.
Built on spaCy, Sentence Transformers, and Hugging Face Transformers.
"""

from collections import Counter
from functools import lru_cache
from typing import Any

import numpy as np
from sentence_transformers import SentenceTransformer
from transformers import Pipeline, pipeline

from core.config import settings
from core.system import get_logger
from engines.content.preprocess import get_nlp_model, segment_sentences

logger = get_logger("trustlens.engine")

# Candidate high-level subject domains, aligned with TrustLens's
# supported research disciplines.
DEFAULT_TOPIC_LABELS: tuple[str, ...] = (
    "science",
    "technology",
    "medicine",
    "law",
    "history",
    "journalism",
    "politics",
    "economics",
    "education",
)


# ----------------------------------------------------------------------
# Model loading
# ----------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    """Load (and cache) the configured sentence embedding model.

    Returns:
        SentenceTransformer: The loaded sentence embedding model.
    """
    return SentenceTransformer(
        settings.EMBEDDING_MODEL_NAME, device=settings.AI_MODEL_DEVICE
    )


@lru_cache(maxsize=1)
def get_zero_shot_classifier() -> Pipeline:
    """Load (and cache) a zero-shot text classification pipeline.

    Used for both topic extraction and general text classification
    against arbitrary candidate labels.

    Returns:
        Pipeline: A Hugging Face zero-shot classification pipeline.
    """
    device = 0 if settings.AI_MODEL_DEVICE == "cuda" else -1
    return pipeline(
        "zero-shot-classification",
        model="facebook/bart-large-mnli",
        device=device,
    )


# ----------------------------------------------------------------------
# Named Entity Recognition
# ----------------------------------------------------------------------


def extract_entities(text: str) -> list[dict[str, Any]]:
    """Extract named entities from text using spaCy.

    Args:
        text: The input text to analyze.

    Returns:
        list[dict[str, Any]]: A list of entities, each with ``"text"``,
            ``"label"`` (entity type, e.g. ``"PERSON"``, ``"ORG"``),
            ``"start_char"``, and ``"end_char"``.
    """
    nlp = get_nlp_model()
    doc = nlp(text)

    return [
        {
            "text": ent.text,
            "label": ent.label_,
            "start_char": ent.start_char,
            "end_char": ent.end_char,
        }
        for ent in doc.ents
    ]


def summarize_entity_counts(entities: list[dict[str, Any]]) -> dict[str, int]:
    """Summarize entity extraction results by entity label frequency.

    Args:
        entities: A list of entity dictionaries, as returned by
            ``extract_entities``.

    Returns:
        dict[str, int]: A mapping of entity label to occurrence count,
            sorted by descending frequency.
    """
    counts = Counter(entity["label"] for entity in entities)
    return dict(counts.most_common())


# ----------------------------------------------------------------------
# Keyword extraction
# ----------------------------------------------------------------------


def extract_keywords(text: str, top_n: int = 10) -> list[dict[str, Any]]:
    """Extract representative keywords/keyphrases from text.

    Uses spaCy noun chunks and proper-noun tokens as keyword candidates,
    ranked by embedding similarity to the overall document meaning.

    Args:
        text: The input text to analyze.
        top_n: Maximum number of keywords to return. Defaults to 10.

    Returns:
        list[dict[str, Any]]: A list of keywords, each with
            ``"keyword"`` and ``"relevance_score"`` (cosine similarity
            to the document embedding, rounded to 4 decimal places),
            sorted by descending relevance.
    """
    nlp = get_nlp_model()
    doc = nlp(text)

    candidates: set[str] = set()
    for chunk in doc.noun_chunks:
        cleaned = chunk.text.strip()
        if 1 < len(cleaned.split()) <= 4:
            candidates.add(cleaned)
    for token in doc:
        if token.pos_ == "PROPN" and not token.is_stop:
            candidates.add(token.text.strip())

    candidate_list = [c for c in candidates if c]
    if not candidate_list:
        return []

    model = get_embedding_model()
    doc_embedding = model.encode(text, convert_to_numpy=True)
    candidate_embeddings = model.encode(candidate_list, convert_to_numpy=True)

    scores = _cosine_similarity_batch(doc_embedding, candidate_embeddings)

    ranked = sorted(zip(candidate_list, scores), key=lambda item: item[1], reverse=True)

    return [
        {"keyword": keyword, "relevance_score": round(float(score), 4)}
        for keyword, score in ranked[:top_n]
    ]


def _cosine_similarity_batch(vector: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """Compute cosine similarity between one vector and a batch of
    vectors.

    Args:
        vector: A single embedding vector, shape ``(d,)``.
        matrix: A batch of embedding vectors, shape ``(n, d)``.

    Returns:
        np.ndarray: Cosine similarity scores, shape ``(n,)``.
    """
    vector_norm = vector / (np.linalg.norm(vector) + 1e-10)
    matrix_norm = matrix / (np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-10)
    return matrix_norm @ vector_norm


# ----------------------------------------------------------------------
# Topic extraction
# ----------------------------------------------------------------------


def extract_topics(
    text: str, candidate_labels: tuple[str, ...] = DEFAULT_TOPIC_LABELS, top_n: int = 3
) -> list[dict[str, Any]]:
    """Classify text against a set of candidate topic labels using
    zero-shot classification.

    Args:
        text: The input text to classify.
        candidate_labels: The set of possible topic labels. Defaults to
            ``DEFAULT_TOPIC_LABELS``.
        top_n: Maximum number of top-scoring topics to return. Defaults
            to 3.

    Returns:
        list[dict[str, Any]]: A list of topics, each with ``"topic"``
            and ``"score"`` (classification confidence, rounded to 4
            decimal places), sorted by descending score.
    """
    if not text.strip():
        return []

    classifier = get_zero_shot_classifier()
    result = classifier(text, candidate_labels=list(candidate_labels), multi_label=True)

    topics = [
        {"topic": label, "score": round(float(score), 4)}
        for label, score in zip(result["labels"], result["scores"])
    ]

    return topics[:top_n]


# ----------------------------------------------------------------------
# Text classification
# ----------------------------------------------------------------------


def classify_text(text: str, candidate_labels: list[str]) -> dict[str, Any]:
    """Classify text against an arbitrary set of candidate labels.

    General-purpose classification utility (e.g. content type,
    intent, or domain-specific categories), distinct from the
    fixed-domain ``extract_topics`` function.

    Args:
        text: The input text to classify.
        candidate_labels: The candidate labels to classify the text
            against.

    Returns:
        dict[str, Any]: A dictionary with ``"predicted_label"`` (the
            top-scoring label), ``"confidence"``, and ``"all_scores"``
            (a list of ``{"label", "score"}`` dictionaries for every
            candidate, sorted by descending score).

    Raises:
        ValueError: If ``candidate_labels`` is empty.
    """
    if not candidate_labels:
        raise ValueError("candidate_labels must not be empty")

    classifier = get_zero_shot_classifier()
    result = classifier(text, candidate_labels=candidate_labels, multi_label=False)

    all_scores = [
        {"label": label, "score": round(float(score), 4)}
        for label, score in zip(result["labels"], result["scores"])
    ]

    return {
        "predicted_label": all_scores[0]["label"],
        "confidence": all_scores[0]["score"],
        "all_scores": all_scores,
    }


# ----------------------------------------------------------------------
# Semantic embeddings
# ----------------------------------------------------------------------


def generate_embedding(text: str) -> list[float]:
    """Generate a semantic embedding vector for a piece of text.

    Args:
        text: The input text to embed.

    Returns:
        list[float]: The embedding vector, with dimensionality matching
            ``settings.EMBEDDING_DIMENSION``.
    """
    model = get_embedding_model()
    embedding = model.encode(text, convert_to_numpy=True, normalize_embeddings=True)
    return embedding.tolist()


def generate_embeddings_batch(texts: list[str]) -> list[list[float]]:
    """Generate semantic embedding vectors for a batch of texts.

    Args:
        texts: The list of input texts to embed.

    Returns:
        list[list[float]]: A list of embedding vectors, one per input
            text, in the same order.
    """
    if not texts:
        return []

    model = get_embedding_model()
    embeddings = model.encode(
        texts,
        batch_size=settings.EMBEDDING_BATCH_SIZE,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    return embeddings.tolist()


def compute_semantic_similarity(text_a: str, text_b: str) -> float:
    """Compute the semantic similarity between two texts.

    Args:
        text_a: The first text.
        text_b: The second text.

    Returns:
        float: The cosine similarity between the two texts' embeddings,
            rounded to 4 decimal places (range approximately -1 to 1).
    """
    model = get_embedding_model()
    embeddings = model.encode([text_a, text_b], convert_to_numpy=True)
    similarity = _cosine_similarity_batch(embeddings[0], embeddings[1:2])[0]
    return round(float(similarity), 4)


# ----------------------------------------------------------------------
# Content summary metadata
# ----------------------------------------------------------------------


def build_content_summary(text: str) -> dict[str, Any]:
    """Build a structured analytical summary for a piece of content.

    Combines named entity recognition, keyword extraction, topic
    extraction, and basic structural metadata into a single result.

    Args:
        text: The input text to analyze.

    Returns:
        dict[str, Any]: A dictionary with ``"entities"``,
            ``"entity_counts"``, ``"keywords"``, ``"topics"``,
            ``"sentence_count"``, and ``"primary_topic"`` (the
            highest-scoring topic label, or ``None`` if none detected).
    """
    entities = extract_entities(text)
    keywords = extract_keywords(text)
    topics = extract_topics(text)
    sentence_count = len(segment_sentences(text))

    logger.info(
        "Built content summary | entities=%s | keywords=%s | topics=%s",
        len(entities),
        len(keywords),
        len(topics),
    )

    return {
        "entities": entities,
        "entity_counts": summarize_entity_counts(entities),
        "keywords": keywords,
        "topics": topics,
        "sentence_count": sentence_count,
        "primary_topic": topics[0]["topic"] if topics else None,
    }