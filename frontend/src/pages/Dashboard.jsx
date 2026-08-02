/**
 * Dashboard page for TrustLens AI.
 *
 * Provides an overview of recent research activity: summary cards,
 * processing statistics, recent research sessions and verifications,
 * quick navigation actions, and an integrated evidence explorer for
 * inspecting the evidence behind a selected verification report.
 * Contains no verification logic — all scores/verdicts/statuses are
 * displayed exactly as returned by the backend.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { get } from "../services/api.js";
import { ROUTES } from "../config.js";
import EvidenceExplorer from "../components/EvidenceExplorer.jsx";

// ----------------------------------------------------------------------
// Constants
// ----------------------------------------------------------------------

const RESEARCH_STATUS_STYLES = {
  completed: { label: "Completed", badgeClass: "badge-verified" },
  processing: { label: "Processing", badgeClass: "badge-warning" },
  pending: { label: "Pending", badgeClass: "badge-warning" },
  failed: { label: "Failed", badgeClass: "badge-contradiction" },
};

const VERDICT_STYLES = {
  true: { label: "True", badgeClass: "badge-verified" },
  false: { label: "False", badgeClass: "badge-contradiction" },
  partially_true: { label: "Partially True", badgeClass: "badge-warning" },
  misleading: { label: "Misleading", badgeClass: "badge-contradiction" },
  unverified: { label: "Unverified", badgeClass: "badge-neutral" },
};

const RECENT_ITEMS_LIMIT = 5;

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconPlus(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M12 5v14M5 12h14" strokeLinecap="round" />
    </svg>
  );
}

function IconFolder(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M3 7a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7Z" strokeLinejoin="round" />
    </svg>
  );
}

function IconShieldCheck(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M12 3 4.5 6v6c0 4.5 3.2 7.7 7.5 9 4.3-1.3 7.5-4.5 7.5-9V6L12 3Z" strokeLinecap="round" strokeLinejoin="round" />
      <path d="m9 12 2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconClock(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 8v4.5l3 2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconAlertCircle(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 8v5" strokeLinecap="round" />
      <circle cx="12" cy="16" r="0.5" fill="currentColor" />
    </svg>
  );
}

function IconArrowRight(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconInbox(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M4 12h4l2 3h4l2-3h4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M4 12 5.5 5a1 1 0 0 1 1-.8h11a1 1 0 0 1 1 .8L20 12v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-6Z" strokeLinejoin="round" />
    </svg>
  );
}

// ----------------------------------------------------------------------
// Helpers
// ----------------------------------------------------------------------

/**
 * Format an ISO date string into a short, human-readable date.
 * @param {string|undefined} isoDate - The ISO 8601 date string.
 * @returns {string} A formatted date, or an empty string if absent.
 */
function formatDate(isoDate) {
  if (!isoDate) return "";
  try {
    return new Date(isoDate).toLocaleDateString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  } catch {
    return "";
  }
}

/**
 * Count items by a given status/verdict field.
 * @param {object[]} items - The items to tally.
 * @param {string} field - The field name to group by.
 * @returns {Record<string, number>} A map of value to count.
 */
function countByField(items, field) {
  return items.reduce((acc, item) => {
    const key = item[field] || "unknown";
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});
}

// ----------------------------------------------------------------------
// Summary card
// ----------------------------------------------------------------------

/**
 * A single summary statistic card.
 * @param {{ label: string, value: number|string, icon: Function, accent: string }} props
 * @returns {JSX.Element}
 */
function SummaryCard({ label, value, icon: Icon, accent }) {
  return (
    <div className="card flex items-center gap-3 p-4">
      <span
        className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg"
        style={{ backgroundColor: accent }}
      >
        <Icon className="h-5 w-5 text-[#1F2937]" />
      </span>
      <div className="min-w-0">
        <p className="text-2xl font-bold text-[#1F2937]">{value}</p>
        <p className="truncate text-sm text-[#4B5563]">{label}</p>
      </div>
    </div>
  );
}

// ----------------------------------------------------------------------
// Main component
// ----------------------------------------------------------------------

/**
 * The application's Dashboard page.
 * @returns {JSX.Element} The rendered Dashboard page.
 */
export default function Dashboard() {
  const [researchSessions, setResearchSessions] = useState([]);
  const [verificationReports, setVerificationReports] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedReportId, setSelectedReportId] = useState(null);

  // ---- Data fetching ----

  const fetchDashboardData = useCallback(async () => {
    setIsLoading(true);
    setError(null);

    try {
      const [research, verifications] = await Promise.all([
        get("/research/history", { params: { limit: 20, offset: 0 } }),
        get("/verification/history", { params: { limit: 20, offset: 0 } }),
      ]);
      setResearchSessions(research || []);
      setVerificationReports(verifications || []);
    } catch (fetchError) {
      setError(fetchError.message || "Failed to load dashboard data.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchDashboardData();
  }, [fetchDashboardData]);

  // ---- Derived statistics ----

  const researchStatusCounts = useMemo(
    () => countByField(researchSessions, "status"),
    [researchSessions]
  );

  const verdictCounts = useMemo(
    () => countByField(verificationReports, "verdict"),
    [verificationReports]
  );

  const chartData = useMemo(
    () =>
      Object.entries(researchStatusCounts).map(([status, count]) => ({
        status: RESEARCH_STATUS_STYLES[status]?.label || status,
        count,
      })),
    [researchStatusCounts]
  );

  const recentResearchSessions = useMemo(
    () => researchSessions.slice(0, RECENT_ITEMS_LIMIT),
    [researchSessions]
  );

  const recentVerifications = useMemo(
    () => verificationReports.slice(0, RECENT_ITEMS_LIMIT),
    [verificationReports]
  );

  const completedCount = researchStatusCounts.completed || 0;
  const processingCount = (researchStatusCounts.processing || 0) + (researchStatusCounts.pending || 0);
  const verifiedCount =
    (verdictCounts.true || 0) + (verdictCounts.false || 0) + (verdictCounts.partially_true || 0);

  // ----------------------------------------------------------------------
  // Render
  // ----------------------------------------------------------------------

  return (
    <div className="mx-auto w-full max-w-6xl">
      {/* Page heading */}
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#1F2937] sm:text-3xl">Dashboard</h1>
          <p className="mt-2 text-sm text-[#4B5563] sm:text-base">
            An overview of your research sessions, verification activity, and evidence.
          </p>
        </div>
        <Link
          to={ROUTES.RESEARCH}
          className="inline-flex items-center gap-2 rounded-lg bg-[#86EFAC] px-4 py-2 text-sm font-semibold text-[#1F2937] transition-colors duration-150 hover:bg-[#4ADE80]"
        >
          <IconPlus className="h-4 w-4" />
          New Research
        </Link>
      </div>

      {/* Loading state */}
      {isLoading && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center justify-center rounded-lg border border-[#D1FAE5] bg-[#F0FDF4] px-4 py-12 text-sm text-[#4B5563]"
        >
          Loading dashboard...
        </div>
      )}

      {/* Error state */}
      {!isLoading && error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] px-4 py-3 text-sm text-[#b91c1c]"
        >
          <IconAlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <div className="flex-1">
            <p>{error}</p>
            <button
              type="button"
              onClick={fetchDashboardData}
              className="mt-2 rounded-md border border-[#FCA5A5] px-3 py-1 text-xs font-medium text-[#b91c1c] hover:bg-[#FCA5A5]/10"
            >
              Try again
            </button>
          </div>
        </div>
      )}

      {!isLoading && !error && (
        <>
          {/* Summary cards */}
          <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <SummaryCard
              label="Total research sessions"
              value={researchSessions.length}
              icon={IconFolder}
              accent="#86EFAC"
            />
            <SummaryCard
              label="Completed"
              value={completedCount}
              icon={IconShieldCheck}
              accent="#5EEAD4"
            />
            <SummaryCard
              label="In progress"
              value={processingCount}
              icon={IconClock}
              accent="#7DD3FC"
            />
            <SummaryCard
              label="Claims verified"
              value={verifiedCount}
              icon={IconShieldCheck}
              accent="#86EFAC"
            />
          </div>

          {/* Processing statistics */}
          <div className="card mb-6 p-4">
            <h2 className="mb-4 text-base font-semibold text-[#1F2937]">Processing Statistics</h2>
            {chartData.length === 0 ? (
              <p className="text-sm text-[#4B5563]">No research sessions yet.</p>
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#D1FAE5" />
                    <XAxis dataKey="status" tick={{ fontSize: 12, fill: "#4B5563" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#4B5563" }} />
                    <Tooltip
                      contentStyle={{ borderRadius: 8, borderColor: "#D1FAE5", fontSize: 12 }}
                    />
                    <Bar dataKey="count" fill="#4ADE80" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Recent research sessions */}
            <div className="card p-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-semibold text-[#1F2937]">Recent Research</h2>
                <Link
                  to={ROUTES.RESEARCH}
                  className="flex items-center gap-1 text-xs font-medium text-[#4ADE80] hover:underline"
                >
                  View all
                  <IconArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              {recentResearchSessions.length === 0 ? (
                <EmptyRow message="No research sessions yet." />
              ) : (
                <ul className="divide-y divide-[#D1FAE5]">
                  {recentResearchSessions.map((session) => {
                    const statusInfo =
                      RESEARCH_STATUS_STYLES[session.status] || RESEARCH_STATUS_STYLES.pending;
                    return (
                      <li key={session.id} className="flex items-center justify-between gap-3 py-2.5">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-[#1F2937]">
                            {session.title}
                          </p>
                          <p className="text-xs text-[#4B5563]">{formatDate(session.created_at)}</p>
                        </div>
                        <span className={`badge ${statusInfo.badgeClass}`}>{statusInfo.label}</span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            {/* Recent verifications */}
            <div className="card p-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-semibold text-[#1F2937]">Recent Verifications</h2>
                <Link
                  to={ROUTES.VERIFICATION_HISTORY}
                  className="flex items-center gap-1 text-xs font-medium text-[#4ADE80] hover:underline"
                >
                  View all
                  <IconArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              {recentVerifications.length === 0 ? (
                <EmptyRow message="No verification reports yet." />
              ) : (
                <ul className="divide-y divide-[#D1FAE5]">
                  {recentVerifications.map((report) => {
                    const verdictInfo = VERDICT_STYLES[report.verdict] || VERDICT_STYLES.unverified;
                    const isSelected = selectedReportId === report.id;
                    return (
                      <li key={report.id} className="flex items-center justify-between gap-3 py-2.5">
                        <div className="min-w-0">
                          <p className="text-xs text-[#4B5563]">{formatDate(report.created_at)}</p>
                          <p className="text-xs text-[#4B5563]">
                            Confidence: {Math.round((report.confidence_score || 0) * 100)}%
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className={`badge ${verdictInfo.badgeClass}`}>{verdictInfo.label}</span>
                          <button
                            type="button"
                            onClick={() => setSelectedReportId(isSelected ? null : report.id)}
                            className={`rounded-md px-2 py-1 text-xs font-medium transition-colors duration-150 ${
                              isSelected
                                ? "bg-[#86EFAC] text-[#1F2937]"
                                : "text-[#4ADE80] hover:bg-[#F0FDF4]"
                            }`}
                          >
                            {isSelected ? "Hide evidence" : "View evidence"}
                          </button>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </div>

          {/* Evidence explorer for the selected verification report */}
          {selectedReportId && (
            <div className="card p-4 sm:p-6">
              <EvidenceExplorer reportId={selectedReportId} />
            </div>
          )}
        </>
      )}
    </div>
  );
}

// ----------------------------------------------------------------------
// Empty row helper
// ----------------------------------------------------------------------

/**
 * A compact empty-state row used within list panels.
 * @param {{ message: string }} props
 * @returns {JSX.Element}
 */
function EmptyRow({ message }) {
  return (
    <div className="flex flex-col items-center justify-center py-8 text-center">
      <IconInbox className="mb-2 h-6 w-6 text-[#4B5563]" />
      <p className="text-sm text-[#4B5563]">{message}</p>
    </div>
  );
}