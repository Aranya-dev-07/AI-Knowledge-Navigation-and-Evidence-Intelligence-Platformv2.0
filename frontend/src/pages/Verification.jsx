/**
 * Verification page for TrustLens AI.
 *
 * Hosts the verification workflow for a single report: a quick-glance
 * VerificationPanel followed by the full ReportViewer. Contains no
 * business logic — VerificationPanel manages its own data fetching,
 * and this page's own fetch simply passes the raw report payload
 * through to ReportViewer without transformation.
 */

import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { get } from "../services/api.js";
import { ROUTES } from "../config.js";
import VerificationPanel from "../components/VerificationPanel.jsx";
import ReportViewer from "../components/ReportViewer.jsx";
import { EmptyState, ErrorState, LoadingSpinner } from "../components/UI.jsx";

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconShieldCheck(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path
        d="M12 3 4.5 6v6c0 4.5 3.2 7.7 7.5 9 4.3-1.3 7.5-4.5 7.5-9V6L12 3Z"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="m9 12 2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// ----------------------------------------------------------------------
// Component
// ----------------------------------------------------------------------

/**
 * The Verification page.
 * @returns {JSX.Element} The rendered Verification page.
 */
export default function Verification() {
  const { reportId } = useParams();

  const [report, setReport] = useState(null);
  const [isLoading, setIsLoading] = useState(Boolean(reportId));
  const [error, setError] = useState(null);

  const fetchReport = useCallback(async () => {
    if (!reportId) return;

    setIsLoading(true);
    setError(null);

    try {
      const response = await get(`/verification/reports/${reportId}/details`);
      setReport(response);
    } catch (fetchError) {
      setError(fetchError.message || "Failed to load this verification report.");
    } finally {
      setIsLoading(false);
    }
  }, [reportId]);

  useEffect(() => {
    fetchReport();
  }, [fetchReport]);

  // ----------------------------------------------------------------------
  // Render
  // ----------------------------------------------------------------------

  return (
    <div className="mx-auto w-full max-w-4xl">
      {/* Page heading */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-[#1F2937] sm:text-3xl">Verification</h1>
        <p className="mt-2 text-sm text-[#4B5563] sm:text-base">
          Review the evidence-based verification outcome for this claim, including
          confidence, consistency, and the full explainable report.
        </p>
      </div>

      {/* No report selected */}
      {!reportId && (
        <EmptyState
          icon={<IconShieldCheck className="h-8 w-8" />}
          title="No verification report selected"
          description="Choose a claim from your verification history to view its results."
          action={
            <Link
              to={ROUTES.VERIFICATION_HISTORY}
              className="rounded-lg bg-[#86EFAC] px-4 py-2 text-sm font-semibold text-[#1F2937] transition-colors duration-150 hover:bg-[#4ADE80]"
            >
              View verification history
            </Link>
          }
        />
      )}

      {/* Loading state */}
      {reportId && isLoading && (
        <div className="flex items-center justify-center rounded-lg border border-[#D1FAE5] bg-[#F0FDF4] px-4 py-12">
          <LoadingSpinner size="lg" label="Loading verification report..." />
        </div>
      )}

      {/* Error state */}
      {reportId && !isLoading && error && (
        <ErrorState description={error} onRetry={fetchReport} />
      )}

      {/* Verification workflow */}
      {reportId && !isLoading && !error && (
        <div className="space-y-8">
          <section aria-labelledby="verification-overview-heading">
            <h2 id="verification-overview-heading" className="sr-only">
              Verification overview
            </h2>
            <VerificationPanel reportId={reportId} />
          </section>

          <section aria-labelledby="verification-full-report-heading">
            <h2
              id="verification-full-report-heading"
              className="mb-3 text-lg font-semibold text-[#1F2937]"
            >
              Full Report
            </h2>
            <ReportViewer reportId={reportId} report={report} />
          </section>
        </div>
      )}
    </div>
  );
}