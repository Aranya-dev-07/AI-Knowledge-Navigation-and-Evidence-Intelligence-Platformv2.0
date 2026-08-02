/**
 * Interactive evidence exploration interface for TrustLens AI.
 *
 * Displays retrieved evidence for a verification report grouped into
 * supporting, contradicting, and neutral sections, with search,
 * filtering, sorting, expandable detail cards, citation previews, and
 * a stance-distribution chart. Purely presentational — contains no
 * verification logic; all stance/credibility/relevance values are
 * consumed as-is from the backend.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { get } from "../services/api.js";

// ----------------------------------------------------------------------
// Constants
// ----------------------------------------------------------------------

const STANCE_CONFIG = {
  supporting: {
    label: "Supporting",
    badgeClass: "badge-verified",
    color: "#16A34A",
    barColor: "#86EFAC",
  },
  contradicting: {
    label: "Contradicting",
    badgeClass: "badge-contradiction",
    color: "#DC2626",
    barColor: "#FCA5A5",
  },
  neutral: {
    label: "Neutral",
    badgeClass: "badge-neutral",
    color: "#64748B",
    barColor: "#CBD5E1",
  },
};

const STANCE_FILTERS = [
  { id: "all", label: "All" },
  { id: "supporting", label: "Supporting" },
  { id: "contradicting", label: "Contradicting" },
  { id: "neutral", label: "Neutral" },
];

const SORT_OPTIONS = [
  { id: "relevance", label: "Most relevant" },
  { id: "credibility", label: "Most credible" },
  { id: "newest", label: "Newest" },
];

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconSearch(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="11" cy="11" r="7" />
      <path d="m20 20-3.5-3.5" strokeLinecap="round" />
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

function IconChevronDown(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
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
 * Resolve stance display configuration, falling back to neutral for
 * unrecognized values.
 * @param {string} stance - The raw stance value from the API.
 * @returns {{label: string, badgeClass: string, color: string, barColor: string}}
 */
function resolveStanceConfig(stance) {
  return STANCE_CONFIG[stance] || STANCE_CONFIG.neutral;
}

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
 * Extract a bare hostname from a URL for compact display.
 * @param {string|undefined} url - The source URL.
 * @returns {string} The hostname, or an empty string if invalid/absent.
 */
function getHostname(url) {
  if (!url) return "";
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

// ----------------------------------------------------------------------
// Confidence indicator
// ----------------------------------------------------------------------

/**
 * A small labeled progress bar representing a 0-1 score.
 * @param {{ label: string, value: number, color: string }} props
 * @returns {JSX.Element}
 */
function ScoreBar({ label, value, color }) {
  const percent = Math.round((value ?? 0) * 100);
  return (
    <div className="flex-1">
      <div className="mb-1 flex items-center justify-between text-xs text-[#4B5563]">
        <span>{label}</span>
        <span className="font-medium text-[#1F2937]">{percent}%</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#F0FDF4]">
        <div
          className="h-full rounded-full transition-all duration-200"
          style={{ width: `${percent}%`, backgroundColor: color }}
        />
      </div>
    </div>
  );
}

// ----------------------------------------------------------------------
// Stance distribution chart
// ----------------------------------------------------------------------

/**
 * A Recharts pie chart summarizing the stance distribution of the
 * current evidence set.
 * @param {{ counts: { supporting: number, contradicting: number, neutral: number } }} props
 * @returns {JSX.Element|null}
 */
function StanceDistributionChart({ counts }) {
  const total = counts.supporting + counts.contradicting + counts.neutral;

  const data = useMemo(
    () =>
      [
        { key: "supporting", name: "Supporting", value: counts.supporting },
        { key: "contradicting", name: "Contradicting", value: counts.contradicting },
        { key: "neutral", name: "Neutral", value: counts.neutral },
      ].filter((entry) => entry.value > 0),
    [counts]
  );

  if (total === 0) return null;

  return (
    <div className="flex flex-col items-center gap-3 sm:flex-row sm:gap-6">
      <div className="h-32 w-32 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              innerRadius={32}
              outerRadius={56}
              paddingAngle={2}
            >
              {data.map((entry) => (
                <Cell key={entry.key} fill={resolveStanceConfig(entry.key).color} />
              ))}
            </Pie>
            <Tooltip
              formatter={(value, name) => [`${value} item(s)`, name]}
              contentStyle={{
                borderRadius: 8,
                borderColor: "#D1FAE5",
                fontSize: 12,
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>

      <ul className="flex flex-1 flex-wrap gap-x-6 gap-y-2 text-sm">
        {Object.entries(counts).map(([key, count]) => (
          <li key={key} className="flex items-center gap-2">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: resolveStanceConfig(key).color }}
              aria-hidden="true"
            />
            <span className="text-[#4B5563]">
              {resolveStanceConfig(key).label}: <strong className="text-[#1F2937]">{count}</strong>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// ----------------------------------------------------------------------
// Evidence card
// ----------------------------------------------------------------------

/**
 * A single expandable evidence card.
 * @param {{
 *   item: object,
 *   isExpanded: boolean,
 *   onToggle: () => void
 * }} props
 * @returns {JSX.Element}
 */
function EvidenceCard({ item, isExpanded, onToggle }) {
  const stanceConfig = resolveStanceConfig(item.stance);
  const hostname = getHostname(item.source_url);

  return (
    <article className="card flex flex-col gap-3 p-4">
      <div className="flex items-start justify-between gap-2">
        <span className={`badge ${stanceConfig.badgeClass}`}>{stanceConfig.label}</span>
        {item.created_at && (
          <span className="shrink-0 text-xs text-[#4B5563]">{formatDate(item.created_at)}</span>
        )}
      </div>

      <h3 className="text-sm font-semibold leading-snug text-[#1F2937]">
        {item.source_name}
      </h3>

      {hostname && (
        <p className="truncate text-xs text-[#4B5563]" title={item.source_url}>
          {hostname}
        </p>
      )}

      <p className={`text-sm text-[#4B5563] ${isExpanded ? "" : "truncate-3"}`}>
        {item.excerpt || "No excerpt available for this source."}
      </p>

      <div className="flex flex-col gap-2 sm:flex-row">
        <ScoreBar label="Credibility" value={item.credibility_score} color={stanceConfig.barColor} />
        <ScoreBar label="Relevance" value={item.relevance_score} color={stanceConfig.barColor} />
      </div>

      {isExpanded && (
        <div className="mt-1 space-y-2 border-t border-[#D1FAE5] pt-3">
          {item.citation ? (
            <div>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-[#4B5563]">
                Citation
              </p>
              <p className="rounded-md bg-[#F0FDF4] p-2 font-mono text-xs text-[#1F2937]">
                {item.citation}
              </p>
            </div>
          ) : (
            <p className="text-xs text-[#4B5563]">No formatted citation is available for this source.</p>
          )}
        </div>
      )}

      <div className="mt-1 flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={onToggle}
          className="flex items-center gap-1 rounded-md px-1.5 py-1 text-xs font-medium text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937]"
          aria-expanded={isExpanded}
        >
          <IconChevronDown
            className={`h-3.5 w-3.5 transition-transform duration-150 ${isExpanded ? "rotate-180" : ""}`}
          />
          {isExpanded ? "Show less" : "Show more"}
        </button>

        {item.source_url && (
          <a
            href={item.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 rounded-md px-1.5 py-1 text-xs font-medium text-[#4ADE80] hover:underline"
          >
            View source
            <IconExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>
    </article>
  );
}

// ----------------------------------------------------------------------
// Evidence section
// ----------------------------------------------------------------------

/**
 * A titled grid section for one stance group of evidence.
 * @param {{
 *   stanceKey: string,
 *   items: object[],
 *   expandedId: string|null,
 *   onToggle: (id: string) => void
 * }} props
 * @returns {JSX.Element|null}
 */
function EvidenceSection({ stanceKey, items, expandedId, onToggle }) {
  if (items.length === 0) return null;

  const config = resolveStanceConfig(stanceKey);

  return (
    <section aria-labelledby={`evidence-section-${stanceKey}`} className="mb-8">
      <div className="mb-3 flex items-center gap-2">
        <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: config.color }} aria-hidden="true" />
        <h3 id={`evidence-section-${stanceKey}`} className="text-base font-semibold text-[#1F2937]">
          {config.label} evidence
        </h3>
        <span className="text-sm text-[#4B5563]">({items.length})</span>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {items.map((item) => (
          <EvidenceCard
            key={item.id}
            item={item}
            isExpanded={expandedId === item.id}
            onToggle={() => onToggle(item.id)}
          />
        ))}
      </div>
    </section>
  );
}

// ----------------------------------------------------------------------
// Main component
// ----------------------------------------------------------------------

/**
 * Interactive evidence exploration interface.
 * @param {{ reportId: string }} props - The verification report whose
 *   evidence should be explored.
 * @returns {JSX.Element} The rendered evidence explorer.
 */
export default function EvidenceExplorer({ reportId }) {
  const [evidence, setEvidence] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [stanceFilter, setStanceFilter] = useState("all");
  const [sortBy, setSortBy] = useState("relevance");
  const [expandedId, setExpandedId] = useState(null);

  // ---- Data fetching ----

  const fetchEvidence = useCallback(async () => {
    if (!reportId) return;

    setIsLoading(true);
    setError(null);

    try {
      const response = await get(`/verification/reports/${reportId}/details`);
      setEvidence(response.evidence || []);
    } catch (fetchError) {
      setError(fetchError.message || "Failed to load evidence for this report.");
    } finally {
      setIsLoading(false);
    }
  }, [reportId]);

  useEffect(() => {
    fetchEvidence();
  }, [fetchEvidence]);

  // ---- Search, filter, sort ----

  const handleToggleExpanded = useCallback((id) => {
    setExpandedId((prev) => (prev === id ? null : id));
  }, []);

  const filteredEvidence = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    let result = evidence.filter((item) => {
      const matchesStance = stanceFilter === "all" || item.stance === stanceFilter;
      if (!matchesStance) return false;

      if (!query) return true;
      const haystack = `${item.source_name} ${item.excerpt || ""}`.toLowerCase();
      return haystack.includes(query);
    });

    result = [...result].sort((a, b) => {
      if (sortBy === "credibility") return (b.credibility_score ?? 0) - (a.credibility_score ?? 0);
      if (sortBy === "newest") return new Date(b.created_at || 0) - new Date(a.created_at || 0);
      return (b.relevance_score ?? 0) - (a.relevance_score ?? 0);
    });

    return result;
  }, [evidence, searchQuery, stanceFilter, sortBy]);

  const groupedEvidence = useMemo(
    () => ({
      supporting: filteredEvidence.filter((item) => item.stance === "supporting"),
      contradicting: filteredEvidence.filter((item) => item.stance === "contradicting"),
      neutral: filteredEvidence.filter((item) => item.stance === "neutral"),
    }),
    [filteredEvidence]
  );

  const stanceCounts = useMemo(
    () => ({
      supporting: evidence.filter((item) => item.stance === "supporting").length,
      contradicting: evidence.filter((item) => item.stance === "contradicting").length,
      neutral: evidence.filter((item) => item.stance === "neutral").length,
    }),
    [evidence]
  );

  // ----------------------------------------------------------------------
  // Render
  // ----------------------------------------------------------------------

  return (
    <div className="w-full">
      <div className="mb-6 flex items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-[#1F2937]">Evidence Explorer</h2>
          <p className="mt-1 text-sm text-[#4B5563]">
            Browse and compare the sources gathered for this claim.
          </p>
        </div>
      </div>

      {/* Loading state */}
      {isLoading && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center justify-center rounded-lg border border-[#D1FAE5] bg-[#F0FDF4] px-4 py-12 text-sm text-[#4B5563]"
        >
          Loading evidence...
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
              onClick={fetchEvidence}
              className="mt-2 rounded-md border border-[#FCA5A5] px-3 py-1 text-xs font-medium text-[#b91c1c] hover:bg-[#FCA5A5]/10"
            >
              Try again
            </button>
          </div>
        </div>
      )}

      {/* Empty state */}
      {!isLoading && !error && evidence.length === 0 && (
        <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-[#D1FAE5] bg-white px-4 py-12 text-center">
          <IconInbox className="mb-3 h-8 w-8 text-[#4B5563]" />
          <p className="text-sm font-medium text-[#1F2937]">No evidence found</p>
          <p className="mt-1 max-w-sm text-sm text-[#4B5563]">
            No evidence has been retained for this claim yet.
          </p>
        </div>
      )}

      {/* Content */}
      {!isLoading && !error && evidence.length > 0 && (
        <>
          {/* Stance distribution */}
          <div className="card mb-6 p-4">
            <StanceDistributionChart counts={stanceCounts} />
          </div>

          {/* Search, filter, sort controls */}
          <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex w-full items-center gap-2 rounded-lg border border-[#D1FAE5] bg-white px-3 py-2 sm:max-w-xs">
              <IconSearch className="h-4 w-4 shrink-0 text-[#4B5563]" />
              <input
                type="search"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="Search evidence..."
                className="w-full bg-transparent text-sm text-[#1F2937] placeholder:text-[#4B5563] focus:outline-none"
                aria-label="Search evidence"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div role="group" aria-label="Filter by stance" className="flex gap-1 rounded-lg bg-[#F0FDF4] p-1">
                {STANCE_FILTERS.map((filter) => (
                  <button
                    key={filter.id}
                    type="button"
                    onClick={() => setStanceFilter(filter.id)}
                    aria-pressed={stanceFilter === filter.id}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors duration-150 ${
                      stanceFilter === filter.id
                        ? "bg-white text-[#1F2937] shadow-sm"
                        : "text-[#4B5563] hover:text-[#1F2937]"
                    }`}
                  >
                    {filter.label}
                  </button>
                ))}
              </div>

              <label className="flex items-center gap-2 text-xs text-[#4B5563]">
                <span className="sr-only">Sort evidence by</span>
                <select
                  value={sortBy}
                  onChange={(event) => setSortBy(event.target.value)}
                  className="rounded-lg border border-[#D1FAE5] bg-white px-2 py-1.5 text-xs text-[#1F2937] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
                >
                  {SORT_OPTIONS.map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </div>

          {/* No results after filtering */}
          {filteredEvidence.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-[#D1FAE5] bg-white px-4 py-10 text-center">
              <IconInbox className="mb-3 h-7 w-7 text-[#4B5563]" />
              <p className="text-sm font-medium text-[#1F2937]">No matching evidence</p>
              <p className="mt-1 text-sm text-[#4B5563]">
                Try adjusting your search or filter criteria.
              </p>
            </div>
          ) : (
            <>
              <EvidenceSection
                stanceKey="supporting"
                items={groupedEvidence.supporting}
                expandedId={expandedId}
                onToggle={handleToggleExpanded}
              />
              <EvidenceSection
                stanceKey="contradicting"
                items={groupedEvidence.contradicting}
                expandedId={expandedId}
                onToggle={handleToggleExpanded}
              />
              <EvidenceSection
                stanceKey="neutral"
                items={groupedEvidence.neutral}
                expandedId={expandedId}
                onToggle={handleToggleExpanded}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}