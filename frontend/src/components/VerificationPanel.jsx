/**
 * Verification results panel for TrustLens AI.
 *
 * Fetches and displays a verification report exactly as returned by
 * the backend: verdict/status, confidence score, evidence agreement
 * and contradiction indicators (tallied from the report's own evidence
 * stances), reasoning summary, and a processing timeline. Purely
 * presentational — performs no scoring, verdict determination, or
 * other verification logic of its own.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { RadialBar, RadialBarChart, ResponsiveContainer } from "recharts";
import { get } from "../services/api.js";
import { formatConfidenceScore, formatDateTime, humanizeLabel } from "../utils/helpers.js";
import { Badge, Card, ErrorState, LoadingSpinner, ProgressBar } from "./UI.jsx";

// ----------------------------------------------------------------------
// Constants
// ----------------------------------------------------------------------

const VERDICT_VARIANTS = {
  true: "verified",
  false: "contradiction",
  partially_true: "warning",
  misleading: "contradiction",
  unverified: "neutral",
};

const VERDICT_LABELS = {
  true: "True",
  false: "False",
  partially_true: "Partially True",
  misleading: "Misleading",
  unverified: "Unverified",
};

const STANCE_LABELS = {
  supporting: "Supporting",
  contradicting: "Contradicting",
  neutral: "Neutral",
};

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconChevronDown(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconCheckCircle(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="m8.5 12 2.5 2.5 4.5-5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconCircle(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="9" />
    </svg>
  );
}

function IconScale(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M12 3v18M6 8l-3 6a3 3 0 0 0 6 0l-3-6ZM18 8l-3 6a3 3 0 0 0 6 0l-3-6ZM6 8h12" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconAlertTriangle(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M12 4 2.5 20h19L12 4Z" strokeLinejoin="round" />
      <path d="M12 10v4" strokeLinecap="round" />
      <circle cx="12" cy="17" r="0.5" fill="currentColor" />
    </svg>
  );
}

// ----------------------------------------------------------------------
// Expandable section wrapper
// ----------------------------------------------------------------------

/**
 * A collapsible content section with an accessible toggle header.
 * @param {{ title: string, defaultOpen?: boolean, children: React.ReactNode }} props
 * @returns {JSX.Element}
 */
function ExpandableSection({ title, defaultOpen = false, children }) {
  const [isOpen, setIsOpen] = useState(defaultOpen);

  return (
    <div className="border-t border-[#D1FAE5] first:border-t-0">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        className="flex w-full items-center justify-between py-3 text-left"
      >
        <span className="text-sm font-semibold text-[#1F2937]">{title}</span>
        <IconChevronDown
          className={`h-4 w-4 text-[#4B5563] transition-transform duration-150 ${isOpen ? "rotate-180" : ""}`}
        />
      </button>
      {isOpen && <div className="pb-4">{children}</div>}
    </div>
  );
}

// ----------------------------------------------------------------------
// Confidence gauge
// ----------------------------------------------------------------------

/**
 * A radial gauge visualizing the confidence score.
 * @param {{ score: number }} props
 * @returns {JSX.Element}
 */
function ConfidenceGauge({ score }) {
  const percent = Math.round((score ?? 0) * 100);
  const color = percent >= 70 ? "#16A34A" : percent >= 40 ? "#FACC15" : "#FCA5A5";

  const data = [{ name: "confidence", value: percent, fill: color }];

  return (
    <div className="relative h-32 w-32 shrink-0">
      <ResponsiveContainer width="100%" height="100%">
        <RadialBarChart
          innerRadius="75%"
          outerRadius="100%"
          data={data}
          startAngle={90}
          endAngle={-270}
        >
          <RadialBar dataKey="value" cornerRadius={8} background={{ fill: "#F0FDF4" }} />
        </RadialBarChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-xl font-bold text-[#1F2937]">{percent}%</span>
        <span className="text-[10px] text-[#4B5563]">Confidence</span>
      </div>
    </div>
  );
}

// ----------------------------------------------------------------------
// Processing timeline
// ----------------------------------------------------------------------

/**
 * A simple, backend-driven processing timeline.
 * @param {{ createdAt: string, updatedAt: string, isFinalized: boolean }} props
 * @returns {JSX.Element}
 */
function ProcessingTimeline({ createdAt, updatedAt, isFinalized }) {
  const steps = [
    { label: "Report created", timestamp: createdAt, complete: true },
    { label: "Evidence processed", timestamp: updatedAt, complete: true },
    { label: "Finalized", timestamp: isFinalized ? updatedAt : null, complete: isFinalized },
  ];

  return (
    <ol className="space-y-4">
      {steps.map((step, index) => (
        <li key={step.label} className="flex gap-3">
          <div className="flex flex-col items-center">
            {step.complete ? (
              <IconCheckCircle className="h-5 w-5 text-[#16A34A]" />
            ) : (
              <IconCircle className="h-5 w-5 text-[#CBD5E1]" />
            )}
            {index < steps.length - 1 && <span className="mt-1 h-6 w-px bg-[#D1FAE5]" />}
          </div>
          <div className="pb-1">
            <p className={`text-sm font-medium ${step.complete ? "text-[#1F2937]" : "text-[#4B5563]"}`}>
              {step.label}
            </p>
            {step.timestamp && (
              <p className="text-xs text-[#4B5563]">{formatDateTime(step.timestamp)}</p>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}

// ----------------------------------------------------------------------
// Main component
// ----------------------------------------------------------------------

/**
 * The verification results panel.
 * @param {{ reportId: string }} props - The verification report to display.
 * @returns {JSX.Element} The rendered verification panel.
 */
export default function VerificationPanel({ reportId }) {
  const [report, setReport] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchReport = useCallback(async () => {
    if (!reportId) return;

    setIsLoading(true);
    setError(null);

    try {
      const response = await get(`/verification/reports/${reportId}/details`);
      setReport(response);
    } catch (fetchError) {
      setError(fetchError.message || "Failed to load the verification report.");
    } finally {
      setIsLoading(false);
    }
  }, [reportId]);

  useEffect(() => {
    fetchReport();
  }, [fetchReport]);

  // ---- Evidence agreement / contradiction tally (display-only) ----

  const stanceCounts = useMemo(() => {
    const evidence = report?.evidence || [];
    return {
      supporting: evidence.filter((item) => item.stance === "supporting").length,
      contradicting: evidence.filter((item) => item.stance === "contradicting").length,
      neutral: evidence.filter((item) => item.stance === "neutral").length,
    };
  }, [report]);

  const totalStanceEvidence = stanceCounts.supporting + stanceCounts.contradicting + stanceCounts.neutral;
  const agreementRatio = totalStanceEvidence > 0 ? stanceCounts.supporting / totalStanceEvidence : 0;
  const contradictionRatio = totalStanceEvidence > 0 ? stanceCounts.contradicting / totalStanceEvidence : 0;

  // ----------------------------------------------------------------------
  // Render
  // ----------------------------------------------------------------------

  if (isLoading) {
    return (
      <Card className="flex items-center justify-center py-12">
        <LoadingSpinner size="lg" label="Loading verification report..." />
      </Card>
    );
  }

  if (error) {
    return <ErrorState title="Unable to load verification report" description={error} onRetry={fetchReport} />;
  }

  if (!report) {
    return null;
  }

  const verdictVariant = VERDICT_VARIANTS[report.verdict] || "neutral";
  const verdictLabel = VERDICT_LABELS[report.verdict] || humanizeLabel(report.verdict);

  return (
    <div className="w-full space-y-6">
      {/* Verification summary */}
      <Card padding="lg">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
          <ConfidenceGauge score={report.confidence_score} />

          <div className="flex-1">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <Badge variant={verdictVariant}>{verdictLabel}</Badge>
              <Badge variant={report.is_finalized ? "verified" : "warning"}>
                {report.is_finalized ? "Finalized" : "In progress"}
              </Badge>
            </div>
            <h2 className="text-lg font-bold text-[#1F2937]">Verification Summary</h2>
            <p className="mt-1 text-sm text-[#4B5563]">
              Based on {report.evidence_count} evidence item(s), this claim was assessed with{" "}
              <strong className="text-[#1F2937]">{formatConfidenceScore(report.confidence_score)}</strong>{" "}
              confidence.
            </p>
          </div>
        </div>
      </Card>

      {/* Evidence agreement & contradiction indicators */}
      <Card>
        <h3 className="mb-4 flex items-center gap-2 text-base font-semibold text-[#1F2937]">
          <IconScale className="h-4 w-4 text-[#4B5563]" />
          Evidence Agreement
        </h3>

        <div className="space-y-4">
          <ProgressBar
            label={`Supporting (${stanceCounts.supporting})`}
            value={agreementRatio * 100}
            color="#16A34A"
            showValue
          />
          <ProgressBar
            label={`Contradicting (${stanceCounts.contradicting})`}
            value={contradictionRatio * 100}
            color="#FCA5A5"
            showValue
          />
        </div>

        {stanceCounts.contradicting > 0 && (
          <div className="mt-4 flex items-start gap-2 rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] px-3 py-2.5 text-sm text-[#b91c1c]">
            <IconAlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              {stanceCounts.contradicting} source(s) contradict this claim. Review the contradicting
              evidence before drawing conclusions.
            </span>
          </div>
        )}

        {totalStanceEvidence === 0 && (
          <p className="mt-2 text-sm text-[#4B5563]">No stance-bearing evidence was recorded for this report.</p>
        )}
      </Card>

      {/* Reasoning, evidence breakdown, and timeline — expandable */}
      <Card padding="none">
        <div className="px-4 sm:px-6">
          <ExpandableSection title="Reasoning Summary" defaultOpen>
            {report.reasoning_summary ? (
              <p className="text-sm leading-relaxed text-[#4B5563]">{report.reasoning_summary}</p>
            ) : (
              <p className="text-sm text-[#4B5563]">No reasoning summary is available for this report.</p>
            )}
          </ExpandableSection>

          <ExpandableSection title={`Evidence Breakdown (${report.evidence_count})`}>
            {report.evidence && report.evidence.length > 0 ? (
              <ul className="divide-y divide-[#D1FAE5]">
                {report.evidence.map((item) => (
                  <li key={item.id} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-[#1F2937]">{item.source_name}</p>
                      <p className="text-xs text-[#4B5563]">
                        Credibility: {formatConfidenceScore(item.credibility_score)} · Relevance:{" "}
                        {formatConfidenceScore(item.relevance_score)}
                      </p>
                    </div>
                    <Badge
                      variant={
                        item.stance === "supporting"
                          ? "verified"
                          : item.stance === "contradicting"
                            ? "contradiction"
                            : "neutral"
                      }
                    >
                      {STANCE_LABELS[item.stance] || humanizeLabel(item.stance)}
                    </Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-[#4B5563]">No evidence is attached to this report.</p>
            )}
          </ExpandableSection>

          <ExpandableSection title="Processing Timeline">
            <ProcessingTimeline
              createdAt={report.created_at}
              updatedAt={report.updated_at}
              isFinalized={report.is_finalized}
            />
          </ExpandableSection>
        </div>
      </Card>
    </div>
  );
}