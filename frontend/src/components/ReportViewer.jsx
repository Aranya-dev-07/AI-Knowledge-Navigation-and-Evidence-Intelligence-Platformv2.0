/**
 * Complete verification report viewer for TrustLens AI.
 *
 * Renders the full, structured verification report — executive
 * summary, outcome, confidence metrics, supporting/contradicting
 * evidence, citations, and metadata — with export actions and a
 * print-friendly layout. Purely presentational; the report data is
 * supplied by the caller.
 */

import { useState } from "react";
import { post } from "../services/api.js";
import { Badge, Button, Card } from "./UI.jsx";
import {
  downloadBlob,
  formatConfidenceScore,
  formatDateTime,
  formatPercent,
  getHostname,
  humanizeLabel,
} from "../utils/helpers.js";

// ----------------------------------------------------------------------
// Constants
// ----------------------------------------------------------------------

const VERDICT_CONFIG = {
  true: { label: "True", variant: "verified" },
  false: { label: "False", variant: "contradiction" },
  partially_true: { label: "Partially True", variant: "warning" },
  misleading: { label: "Misleading", variant: "contradiction" },
  unverified: { label: "Unverified", variant: "neutral" },
};

const GAP_SEVERITY_VARIANT = {
  high: "contradiction",
  medium: "warning",
  low: "neutral",
};

const EXPORT_FORMATS = [
  { id: "pdf", label: "PDF" },
  { id: "csv", label: "CSV" },
  { id: "json", label: "JSON" },
];

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconDownload(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M12 4v12m0 0-4-4m4 4 4-4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconPrinter(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M6 9V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M6 18H4a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1h16a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-2" strokeLinejoin="round" />
      <path d="M6 14h12v6a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1v-6Z" strokeLinejoin="round" />
    </svg>
  );
}

function IconExternalLink(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M14 4h6v6M20 4 10 14" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M18 13v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// ----------------------------------------------------------------------
// Sub-sections
// ----------------------------------------------------------------------

/**
 * A titled report section wrapper for consistent spacing/print rules.
 * @param {{ title: string, children: React.ReactNode }} props
 * @returns {JSX.Element}
 */
function ReportSection({ title, children }) {
  return (
    <section className="break-inside-avoid py-5 first:pt-0">
      <h2 className="mb-3 text-base font-semibold text-[#1F2937]">{title}</h2>
      {children}
    </section>
  );
}

/**
 * A single evidence entry row within a supporting/contradicting list.
 * @param {{ item: object }} props
 * @returns {JSX.Element}
 */
function EvidenceEntry({ item }) {
  const hostname = getHostname(item.url);

  return (
    <div className="rounded-lg border border-[#D1FAE5] bg-white p-3">
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-medium text-[#1F2937]">{item.title}</h3>
        {item.url && (
          <a
            href={item.url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex shrink-0 items-center gap-1 text-xs font-medium text-[#4ADE80] hover:underline print:hidden"
          >
            Source
            <IconExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>
      {hostname && <p className="mt-0.5 text-xs text-[#4B5563]">{hostname}</p>}
      {item.summary && <p className="mt-2 text-sm text-[#4B5563]">{item.summary}</p>}
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#4B5563]">
        <span>
          Credibility: <strong className="text-[#1F2937]">{formatPercent(item.credibility_score)}</strong>
        </span>
        <span>
          Relevance: <strong className="text-[#1F2937]">{formatPercent(item.relevance_score)}</strong>
        </span>
        {item.source_type && <span>Source type: {humanizeLabel(item.source_type)}</span>}
      </div>
      {item.citation && (
        <p className="mt-2 rounded-md bg-[#F0FDF4] p-2 font-mono text-xs text-[#1F2937]">
          {item.citation}
        </p>
      )}
    </div>
  );
}

// ----------------------------------------------------------------------
// Main component
// ----------------------------------------------------------------------

/**
 * Renders a complete, structured verification report.
 * @param {{ reportId: string, report: object }} props - The report's
 *   identifier (for exports) and its full structured data.
 * @returns {JSX.Element} The rendered report viewer.
 */
export default function ReportViewer({ reportId, report }) {
  const [exportingFormat, setExportingFormat] = useState(null);
  const [exportError, setExportError] = useState(null);

  if (!report) return null;

  const verdictConfig = VERDICT_CONFIG[report.verdict] || VERDICT_CONFIG.unverified;
  const confidence = report.confidence || {};
  const qualitySummary = report.quality_summary || {};
  const reasoning = report.reasoning_summary || {};
  const supportingEvidence = report.supporting_evidence || [];
  const contradictingEvidence = report.contradicting_evidence || [];
  const citations = report.citations || [];
  const informationGaps = reasoning.information_gaps || [];

  /**
   * Export the report in the given format and trigger a file download.
   * @param {string} format - The export format ("pdf" | "csv" | "json").
   */
  async function handleExport(format) {
    if (!reportId) return;

    setExportingFormat(format);
    setExportError(null);

    try {
      const blob = await post(
        `/verification/reports/${reportId}/export`,
        { format },
        { responseType: "blob" }
      );
      downloadBlob(blob, `verification_report_${reportId}.${format}`);
    } catch (error) {
      setExportError(error.message || "Failed to export the report.");
    } finally {
      setExportingFormat(null);
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl print:max-w-full">
      {/* Actions (hidden when printing) */}
      <div className="mb-4 flex flex-wrap items-center justify-end gap-2 print:hidden">
        {EXPORT_FORMATS.map((format) => (
          <Button
            key={format.id}
            variant="secondary"
            size="sm"
            leftIcon={<IconDownload className="h-4 w-4" />}
            isLoading={exportingFormat === format.id}
            onClick={() => handleExport(format.id)}
          >
            Export {format.label}
          </Button>
        ))}
        <Button
          variant="ghost"
          size="sm"
          leftIcon={<IconPrinter className="h-4 w-4" />}
          onClick={() => window.print()}
        >
          Print
        </Button>
      </div>

      {exportError && (
        <p role="alert" className="mb-4 text-sm text-[#dc2626] print:hidden">
          {exportError}
        </p>
      )}

      <Card className="print:border-none print:shadow-none">
        {/* Report metadata (header) */}
        <div className="mb-2 flex flex-col gap-2 border-b border-[#D1FAE5] pb-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wide text-[#4B5563]">
              TrustLens AI Verification Report
            </p>
            <h1 className="mt-1 text-lg font-bold leading-snug text-[#1F2937] sm:text-xl">
              {report.claim_text}
            </h1>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2 sm:flex-col sm:items-end">
            <Badge variant={verdictConfig.variant}>{verdictConfig.label}</Badge>
            {report.consensus_level && (
              <Badge variant="neutral">{humanizeLabel(report.consensus_level)}</Badge>
            )}
          </div>
        </div>
        {report.generated_at && (
          <p className="text-xs text-[#4B5563]">Generated {formatDateTime(report.generated_at)}</p>
        )}

        <div className="divide-y divide-[#D1FAE5]">
          {/* Executive summary */}
          <ReportSection title="Executive Summary">
            <p className="text-sm leading-relaxed text-[#4B5563]">{report.executive_summary}</p>
          </ReportSection>

          {/* Confidence metrics */}
          <ReportSection title="Confidence Metrics">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-[#D1FAE5] bg-white p-3 text-center">
                <p className="text-xl font-bold text-[#1F2937]">
                  {formatConfidenceScore(confidence.confidence_score)}
                </p>
                <p className="text-xs text-[#4B5563]">Confidence score</p>
              </div>
              <div className="rounded-lg border border-[#D1FAE5] bg-white p-3 text-center">
                <p className="text-xl font-bold text-[#1F2937]">
                  {humanizeLabel(confidence.confidence_level)}
                </p>
                <p className="text-xs text-[#4B5563]">Confidence level</p>
              </div>
              <div className="rounded-lg border border-[#D1FAE5] bg-white p-3 text-center">
                <p className="text-xl font-bold text-[#1F2937]">
                  {formatPercent(confidence.uncertainty_score)}
                </p>
                <p className="text-xs text-[#4B5563]">Uncertainty</p>
              </div>
              <div className="rounded-lg border border-[#D1FAE5] bg-white p-3 text-center">
                <p className="text-xl font-bold text-[#1F2937]">
                  {qualitySummary.total_evidence_count ?? 0}
                </p>
                <p className="text-xs text-[#4B5563]">Evidence items</p>
              </div>
            </div>

            {confidence.contributing_factors?.length > 0 && (
              <ul className="mt-3 space-y-1 text-sm text-[#4B5563]">
                {confidence.contributing_factors.map((factor) => (
                  <li key={factor} className="flex gap-2">
                    <span aria-hidden="true">&bull;</span>
                    <span>{factor}</span>
                  </li>
                ))}
              </ul>
            )}
          </ReportSection>

          {/* Supporting evidence */}
          <ReportSection title={`Supporting Evidence (${supportingEvidence.length})`}>
            {supportingEvidence.length === 0 ? (
              <p className="text-sm text-[#4B5563]">No supporting evidence was found.</p>
            ) : (
              <div className="space-y-3">
                {supportingEvidence.map((item, index) => (
                  <EvidenceEntry key={`${item.title}-${index}`} item={item} />
                ))}
              </div>
            )}
          </ReportSection>

          {/* Contradicting evidence */}
          <ReportSection title={`Contradicting Evidence (${contradictingEvidence.length})`}>
            {contradictingEvidence.length === 0 ? (
              <p className="text-sm text-[#4B5563]">No contradicting evidence was found.</p>
            ) : (
              <div className="space-y-3">
                {contradictingEvidence.map((item, index) => (
                  <EvidenceEntry key={`${item.title}-${index}`} item={item} />
                ))}
              </div>
            )}
          </ReportSection>

          {/* Information gaps */}
          {informationGaps.length > 0 && (
            <ReportSection title="Information Gaps">
              <ul className="space-y-2">
                {informationGaps.map((gap, index) => (
                  <li key={index} className="flex items-start gap-2">
                    <Badge variant={GAP_SEVERITY_VARIANT[gap.severity] || "neutral"}>
                      {humanizeLabel(gap.severity)}
                    </Badge>
                    <span className="text-sm text-[#4B5563]">{gap.description}</span>
                  </li>
                ))}
              </ul>
            </ReportSection>
          )}

          {/* Citation list */}
          <ReportSection title={`Citations (${citations.length})`}>
            {citations.length === 0 ? (
              <p className="text-sm text-[#4B5563]">No citations are available for this report.</p>
            ) : (
              <ol className="space-y-2">
                {citations.map((citation, index) => (
                  <li key={index} className="flex gap-2 text-sm text-[#4B5563]">
                    <span className="shrink-0 text-[#4B5563]">[{index + 1}]</span>
                    <span className="text-[#1F2937]">{citation.formatted}</span>
                  </li>
                ))}
              </ol>
            )}
          </ReportSection>

          {/* Report metadata (footer) */}
          <ReportSection title="Report Metadata">
            <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
              <div className="flex justify-between gap-2 border-b border-[#D1FAE5] py-1.5">
                <dt className="text-[#4B5563]">Average credibility</dt>
                <dd className="font-medium text-[#1F2937]">
                  {formatPercent(qualitySummary.average_credibility)}
                </dd>
              </div>
              <div className="flex justify-between gap-2 border-b border-[#D1FAE5] py-1.5">
                <dt className="text-[#4B5563]">Average relevance</dt>
                <dd className="font-medium text-[#1F2937]">
                  {formatPercent(qualitySummary.average_relevance)}
                </dd>
              </div>
              <div className="flex justify-between gap-2 border-b border-[#D1FAE5] py-1.5">
                <dt className="text-[#4B5563]">Source diversity</dt>
                <dd className="font-medium text-[#1F2937]">
                  {qualitySummary.source_diversity ?? 0} type(s)
                </dd>
              </div>
              <div className="flex justify-between gap-2 border-b border-[#D1FAE5] py-1.5">
                <dt className="text-[#4B5563]">Rejected evidence</dt>
                <dd className="font-medium text-[#1F2937]">{qualitySummary.rejected_count ?? 0}</dd>
              </div>
            </dl>
          </ReportSection>
        </div>
      </Card>
    </div>
  );
}