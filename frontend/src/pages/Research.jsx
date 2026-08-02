/**
 * Research page for TrustLens AI.
 *
 * Hosts the research workspace where users submit content (text, a
 * URL, or an uploaded document) for analysis, with the standard page
 * heading, description, and responsive layout. Contains no business
 * logic — data fetching and submission are handled entirely within
 * ResearchWorkspace.
 */

import { useCallback, useState } from "react";
import ResearchWorkspace from "../components/ResearchWorkspace.jsx";

/**
 * The Research page.
 * @returns {JSX.Element} The rendered Research page.
 */
export default function Research() {
  const [isLoading, setIsLoading] = useState(false);
  const [pageError, setPageError] = useState(null);
  const [lastSession, setLastSession] = useState(null);

  /**
   * Handle a newly created research session bubbled up from the
   * workspace, clearing any prior page-level error state.
   * @param {object} session - The created research session.
   */
  const handleSessionCreated = useCallback((session) => {
    setPageError(null);
    setLastSession(session);
  }, []);

  return (
    <div className="mx-auto w-full max-w-5xl">
      {/* Page heading */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-[#1F2937] sm:text-3xl">Research</h1>
        <p className="mt-2 max-w-2xl text-sm text-[#4B5563] sm:text-base">
          Submit an article, document, or claim for TrustLens AI to analyze. We&apos;ll
          extract factual claims and gather evidence so you can verify them with
          transparent, explainable reasoning.
        </p>
      </div>

      {/* Loading state */}
      {isLoading && (
        <div
          role="status"
          aria-live="polite"
          className="mb-6 flex items-center justify-center rounded-lg border border-[#D1FAE5] bg-[#F0FDF4] px-4 py-8 text-sm text-[#4B5563]"
        >
          Loading research workspace...
        </div>
      )}

      {/* Error state */}
      {pageError && !isLoading && (
        <div
          role="alert"
          className="mb-6 rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] px-4 py-3 text-sm text-[#b91c1c]"
        >
          {pageError}
        </div>
      )}

      {/* Research workspace */}
      {!isLoading && (
        <div className="pb-10">
          <ResearchWorkspace onSessionCreated={handleSessionCreated} />
        </div>
      )}
    </div>
  );
}