"""Evidence Intelligence Engine package.

Exposes evidence retrieval, processing/ranking, citation generation,
and the orchestration pipeline used to gather and evaluate evidence
for extracted claims.
"""

from engines.evidence.citations import (
    Citation,
    CitationStyle,
    format_apa,
    format_citation,
    format_doi,
    format_ieee,
    format_mla,
    generate_bibtex,
    generate_reference_list,
    validate_citation,
)
from engines.evidence.pipeline import (
    DEFAULT_SOURCES,
    EvidencePackage,
    EvidencePipelineError,
    EvidencePipelineStage,
    run_evidence_pipeline,
    run_evidence_pipeline_batch,
)
from engines.evidence.processing import (
    DEFAULT_MIN_RELEVANCE,
    EvidenceStance,
    ProcessedEvidence,
    calculate_confidence,
    classify_stance,
    filter_evidence,
    generate_evidence_metadata,
    normalize_scores,
    process_evidence,
    rank_by_relevance,
    score_credibility,
    score_relevance,
    split_by_stance,
)
from engines.evidence.retrieval import (
    EvidenceSourceType,
    RawEvidenceItem,
    aggregate_evidence,
    deduplicate_evidence,
    lookup_doi,
    search_arxiv,
    search_crossref,
    search_semantic_scholar,
    search_wikipedia,
    sort_evidence_by_relevance,
)

__all__ = [
    # citations
    "Citation",
    "CitationStyle",
    "format_apa",
    "format_citation",
    "format_doi",
    "format_ieee",
    "format_mla",
    "generate_bibtex",
    "generate_reference_list",
    "validate_citation",
    # pipeline
    "DEFAULT_SOURCES",
    "EvidencePackage",
    "EvidencePipelineError",
    "EvidencePipelineStage",
    "run_evidence_pipeline",
    "run_evidence_pipeline_batch",
    # processing
    "DEFAULT_MIN_RELEVANCE",
    "EvidenceStance",
    "ProcessedEvidence",
    "calculate_confidence",
    "classify_stance",
    "filter_evidence",
    "generate_evidence_metadata",
    "normalize_scores",
    "process_evidence",
    "rank_by_relevance",
    "score_credibility",
    "score_relevance",
    "split_by_stance",
    # retrieval
    "EvidenceSourceType",
    "RawEvidenceItem",
    "aggregate_evidence",
    "deduplicate_evidence",
    "lookup_doi",
    "search_arxiv",
    "search_crossref",
    "search_semantic_scholar",
    "search_wikipedia",
    "sort_evidence_by_relevance",
]