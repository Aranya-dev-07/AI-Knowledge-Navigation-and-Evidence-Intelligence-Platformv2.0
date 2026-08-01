"""Verification & Explainable Intelligence Engine package.

Exposes evidence validation, explainable reasoning, verification
report generation, and the orchestration pipeline used to produce
transparent, evidence-based verification results.
"""

from engines.verification.pipeline import (
    VerificationPackage,
    VerificationPipelineError,
    VerificationPipelineStage,
    run_verification_pipeline,
    run_verification_pipeline_batch,
)
from engines.verification.reasoning import (
    ConfidenceEstimate,
    ConfidenceLevel,
    EvidenceSynthesis,
    GapType,
    InformationGap,
    ReasoningResult,
    ReasoningStep,
    detect_information_gaps,
    estimate_confidence,
    estimate_uncertainty,
    generate_justification,
    generate_reasoning,
    generate_reasoning_async,
    synthesize_contradicting_evidence,
    synthesize_supporting_evidence,
)
from engines.verification.reports import (
    ConfidenceMetrics,
    EvidenceQualitySummary,
    EvidenceReportEntry,
    ReasoningSummary,
    VerificationReport,
    determine_verdict,
    generate_verification_report,
)
from engines.verification.verifier import (
    DEFAULT_MIN_QUALITY_SCORE,
    ConsensusLevel,
    ConsistencyAnalysisResult,
    ContradictionRecord,
    EvidenceQualityAssessment,
    VerificationMetrics,
    VerificationResult,
    VerifierError,
    analyze_cross_source_consistency,
    assess_evidence_quality,
    assess_evidence_quality_batch,
    detect_duplicate_evidence,
    evaluate_source_credibility,
    filter_low_quality_evidence,
    measure_consensus,
    validate_evidence_package,
)

__all__ = [
    # pipeline
    "VerificationPackage",
    "VerificationPipelineError",
    "VerificationPipelineStage",
    "run_verification_pipeline",
    "run_verification_pipeline_batch",
    # reasoning
    "ConfidenceEstimate",
    "ConfidenceLevel",
    "EvidenceSynthesis",
    "GapType",
    "InformationGap",
    "ReasoningResult",
    "ReasoningStep",
    "detect_information_gaps",
    "estimate_confidence",
    "estimate_uncertainty",
    "generate_justification",
    "generate_reasoning",
    "generate_reasoning_async",
    "synthesize_contradicting_evidence",
    "synthesize_supporting_evidence",
    # reports
    "ConfidenceMetrics",
    "EvidenceQualitySummary",
    "EvidenceReportEntry",
    "ReasoningSummary",
    "VerificationReport",
    "determine_verdict",
    "generate_verification_report",
    # verifier
    "DEFAULT_MIN_QUALITY_SCORE",
    "ConsensusLevel",
    "ConsistencyAnalysisResult",
    "ContradictionRecord",
    "EvidenceQualityAssessment",
    "VerificationMetrics",
    "VerificationResult",
    "VerifierError",
    "analyze_cross_source_consistency",
    "assess_evidence_quality",
    "assess_evidence_quality_batch",
    "detect_duplicate_evidence",
    "evaluate_source_credibility",
    "filter_low_quality_evidence",
    "measure_consensus",
    "validate_evidence_package",
]