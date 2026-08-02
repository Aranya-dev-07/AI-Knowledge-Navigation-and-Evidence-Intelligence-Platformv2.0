/**
 * Reusable frontend utility functions for TrustLens AI.
 *
 * Pure, framework-agnostic helpers for formatting, text manipulation,
 * clipboard/download interactions, and status/color mapping. Contains
 * no React code and no business/domain logic — only generic,
 * presentation-adjacent utilities.
 */

// ----------------------------------------------------------------------
// Date & time formatting
// ----------------------------------------------------------------------

/**
 * Format an ISO date string into a short, human-readable date.
 * @param {string|Date|null|undefined} value - The date to format.
 * @param {Intl.DateTimeFormatOptions} [options] - Optional Intl format overrides.
 * @returns {string} The formatted date, or an empty string if invalid/absent.
 */
export function formatDate(value, options = {}) {
  if (!value) return "";
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "";

  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    ...options,
  });
}

/**
 * Format an ISO date string into a date and time string.
 * @param {string|Date|null|undefined} value - The date to format.
 * @returns {string} The formatted date/time, or an empty string if invalid/absent.
 */
export function formatDateTime(value) {
  if (!value) return "";
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "";

  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/**
 * Format a date as a human-friendly relative time (e.g. "3 hours ago").
 * @param {string|Date|null|undefined} value - The date to format.
 * @param {Date} [now] - The reference "current" time, defaults to now.
 * @returns {string} The relative time string, or an empty string if invalid/absent.
 */
export function formatRelativeTime(value, now = new Date()) {
  if (!value) return "";
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "";

  const diffSeconds = Math.round((date.getTime() - now.getTime()) / 1000);
  const absSeconds = Math.abs(diffSeconds);

  const UNITS = [
    ["year", 31536000],
    ["month", 2592000],
    ["week", 604800],
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
    ["second", 1],
  ];

  if (typeof Intl.RelativeTimeFormat === "function") {
    const formatter = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
    for (const [unit, secondsInUnit] of UNITS) {
      if (absSeconds >= secondsInUnit || unit === "second") {
        const delta = Math.round(diffSeconds / secondsInUnit);
        return formatter.format(delta, unit);
      }
    }
  }

  return formatDate(date);
}

// ----------------------------------------------------------------------
// Number & percentage formatting
// ----------------------------------------------------------------------

/**
 * Format a number with locale-aware grouping and fixed decimal places.
 * @param {number|null|undefined} value - The number to format.
 * @param {number} [decimals=0] - Number of decimal places.
 * @returns {string} The formatted number, or "0" if invalid/absent.
 */
export function formatNumber(value, decimals = 0) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "0";
  return number.toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

/**
 * Format a fractional value (0-1) as a percentage string.
 * @param {number|null|undefined} value - The fractional value (e.g. 0.82).
 * @param {number} [decimals=0] - Number of decimal places.
 * @returns {string} The formatted percentage (e.g. "82%").
 */
export function formatPercent(value, decimals = 0) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "0%";
  return `${(number * 100).toFixed(decimals)}%`;
}

/**
 * Clamp a number between a minimum and maximum value.
 * @param {number} value - The value to clamp.
 * @param {number} min - The minimum allowed value.
 * @param {number} max - The maximum allowed value.
 * @returns {number} The clamped value.
 */
export function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

// ----------------------------------------------------------------------
// Confidence score formatting
// ----------------------------------------------------------------------

/**
 * Format a 0-1 confidence score as a rounded percentage string.
 * @param {number|null|undefined} score - The confidence score.
 * @returns {string} The formatted confidence percentage (e.g. "76%").
 */
export function formatConfidenceScore(score) {
  return formatPercent(score, 0);
}

/**
 * Classify a 0-1 confidence score into a qualitative band label.
 * @param {number|null|undefined} score - The confidence score.
 * @returns {"very_high"|"high"|"moderate"|"low"|"very_low"} The confidence band.
 */
export function getConfidenceBand(score) {
  const number = Number(score) || 0;
  if (number >= 0.85) return "very_high";
  if (number >= 0.7) return "high";
  if (number >= 0.5) return "moderate";
  if (number >= 0.3) return "low";
  return "very_low";
}

// ----------------------------------------------------------------------
// File size formatting
// ----------------------------------------------------------------------

/**
 * Format a byte count into a human-readable file size string.
 * @param {number|null|undefined} bytes - The size in bytes.
 * @param {number} [decimals=1] - Number of decimal places.
 * @returns {string} The formatted size (e.g. "2.4 MB").
 */
export function formatFileSize(bytes, decimals = 1) {
  const size = Number(bytes);
  if (!Number.isFinite(size) || size < 0) return "0 B";
  if (size === 0) return "0 B";

  const units = ["B", "KB", "MB", "GB", "TB"];
  const exponent = Math.min(Math.floor(Math.log(size) / Math.log(1024)), units.length - 1);
  const value = size / 1024 ** exponent;

  return `${exponent === 0 ? value : value.toFixed(decimals)} ${units[exponent]}`;
}

// ----------------------------------------------------------------------
// Text truncation
// ----------------------------------------------------------------------

/**
 * Truncate text to a maximum length, appending a suffix if cut.
 * @param {string} text - The text to truncate.
 * @param {number} maxLength - Maximum length, including the suffix.
 * @param {string} [suffix="..."] - String appended when truncation occurs.
 * @returns {string} The original or truncated text.
 */
export function truncateText(text, maxLength, suffix = "...") {
  if (typeof text !== "string") return "";
  if (text.length <= maxLength) return text;
  const cutoff = Math.max(0, maxLength - suffix.length);
  return `${text.slice(0, cutoff).trimEnd()}${suffix}`;
}

/**
 * Truncate text to a maximum number of words.
 * @param {string} text - The text to truncate.
 * @param {number} maxWords - Maximum number of words to keep.
 * @param {string} [suffix="..."] - String appended when truncation occurs.
 * @returns {string} The original or word-truncated text.
 */
export function truncateWords(text, maxWords, suffix = "...") {
  if (typeof text !== "string") return "";
  const words = text.trim().split(/\s+/);
  if (words.length <= maxWords) return text;
  return `${words.slice(0, maxWords).join(" ")}${suffix}`;
}

/**
 * Capitalize the first letter of a string.
 * @param {string} text - The text to capitalize.
 * @returns {string} The capitalized text.
 */
export function capitalize(text) {
  if (typeof text !== "string" || text.length === 0) return "";
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/**
 * Convert a snake_case or kebab-case string into a human-readable label.
 * @param {string} value - The raw identifier string.
 * @returns {string} A title-cased, space-separated label.
 */
export function humanizeLabel(value) {
  if (typeof value !== "string" || value.length === 0) return "";
  return value
    .replace(/[_-]+/g, " ")
    .trim()
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

// ----------------------------------------------------------------------
// Copy-to-clipboard helper
// ----------------------------------------------------------------------

/**
 * Copy a string to the user's clipboard, with a fallback for
 * environments without the async Clipboard API.
 * @param {string} text - The text to copy.
 * @returns {Promise<boolean>} Resolves to true on success, false on failure.
 */
export async function copyToClipboard(text) {
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fall through to the legacy fallback below.
    }
  }

  if (typeof document === "undefined") return false;

  try {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.focus();
    textarea.select();
    const succeeded = document.execCommand("copy");
    document.body.removeChild(textarea);
    return succeeded;
  } catch {
    return false;
  }
}

// ----------------------------------------------------------------------
// Download helper
// ----------------------------------------------------------------------

/**
 * Trigger a browser download of the given content as a file.
 * @param {string|Blob} content - The content to download.
 * @param {string} filename - The suggested filename for the download.
 * @param {string} [mimeType="text/plain"] - The MIME type of the content.
 */
export function downloadFile(content, filename, mimeType = "text/plain") {
  if (typeof document === "undefined") return;

  const blob = content instanceof Blob ? content : new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);

  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);

  URL.revokeObjectURL(url);
}

/**
 * Trigger a browser download from an existing Blob response (e.g. an
 * Axios blob response body).
 * @param {Blob} blob - The blob to download.
 * @param {string} filename - The suggested filename for the download.
 */
export function downloadBlob(blob, filename) {
  downloadFile(blob, filename, blob?.type || "application/octet-stream");
}

// ----------------------------------------------------------------------
// Color / status mapping
// ----------------------------------------------------------------------

/** Official TrustLens AI color palette. */
export const PALETTE = Object.freeze({
  primary: "#86EFAC",
  primaryHover: "#4ADE80",
  secondary: "#5EEAD4",
  accent: "#7DD3FC",
  background: "#F8FAFC",
  surface: "#F0FDF4",
  sidebar: "#ECFDF5",
  card: "#FFFFFF",
  textPrimary: "#1F2937",
  textSecondary: "#4B5563",
  border: "#D1FAE5",
  verified: "#16A34A",
  warning: "#FACC15",
  contradiction: "#FCA5A5",
  neutral: "#CBD5E1",
});

const STATUS_BADGE_CLASSES = Object.freeze({
  verified: "badge-verified",
  true: "badge-verified",
  completed: "badge-verified",
  supporting: "badge-verified",
  warning: "badge-warning",
  processing: "badge-warning",
  pending: "badge-warning",
  partially_true: "badge-warning",
  contradiction: "badge-contradiction",
  contradicting: "badge-contradiction",
  false: "badge-contradiction",
  misleading: "badge-contradiction",
  failed: "badge-contradiction",
  neutral: "badge-neutral",
  unverified: "badge-neutral",
});

const STATUS_COLORS = Object.freeze({
  verified: PALETTE.verified,
  true: PALETTE.verified,
  completed: PALETTE.verified,
  supporting: PALETTE.verified,
  warning: PALETTE.warning,
  processing: PALETTE.warning,
  pending: PALETTE.warning,
  partially_true: PALETTE.warning,
  contradiction: PALETTE.contradiction,
  contradicting: PALETTE.contradiction,
  false: PALETTE.contradiction,
  misleading: PALETTE.contradiction,
  failed: PALETTE.contradiction,
  neutral: PALETTE.neutral,
  unverified: PALETTE.neutral,
});

/**
 * Map a status/verdict/stance string to the matching badge CSS class
 * defined in the global stylesheet.
 * @param {string} status - The status, verdict, or stance value.
 * @returns {string} The corresponding badge class, defaulting to "badge-neutral".
 */
export function getStatusBadgeClass(status) {
  return STATUS_BADGE_CLASSES[status] ?? "badge-neutral";
}

/**
 * Map a status/verdict/stance string to a representative hex color
 * from the official palette.
 * @param {string} status - The status, verdict, or stance value.
 * @returns {string} The corresponding hex color, defaulting to neutral.
 */
export function getStatusColor(status) {
  return STATUS_COLORS[status] ?? PALETTE.neutral;
}

// ----------------------------------------------------------------------
// Generic utility functions
// ----------------------------------------------------------------------

/**
 * Join truthy class name fragments into a single className string.
 * @param {...(string|false|null|undefined)} classes - Class name fragments.
 * @returns {string} The combined className string.
 */
export function classNames(...classes) {
  return classes.filter(Boolean).join(" ");
}

/**
 * Create a debounced version of a function that delays invocation
 * until after `delayMs` have elapsed since the last call.
 * @param {Function} fn - The function to debounce.
 * @param {number} [delayMs=300] - The debounce delay, in milliseconds.
 * @returns {Function} The debounced function.
 */
export function debounce(fn, delayMs = 300) {
  let timeoutId;
  return function debounced(...args) {
    clearTimeout(timeoutId);
    timeoutId = setTimeout(() => fn.apply(this, args), delayMs);
  };
}

/**
 * Extract the bare hostname from a URL for compact display.
 * @param {string|null|undefined} url - The URL to parse.
 * @returns {string} The hostname without a leading "www.", or an empty string if invalid.
 */
export function getHostname(url) {
  if (!url) return "";
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

/**
 * Generate a simple, non-cryptographic unique identifier.
 * @returns {string} A unique identifier string.
 */
export function generateId() {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 9)}`;
}

/**
 * Safely access a nested property path on an object without throwing.
 * @param {object} obj - The source object.
 * @param {string} path - A dot-separated property path (e.g. "a.b.c").
 * @param {*} [fallback] - The value to return if the path is not found.
 * @returns {*} The resolved value, or the fallback.
 */
export function getNestedValue(obj, path, fallback = undefined) {
  if (!obj || typeof path !== "string") return fallback;
  const result = path.split(".").reduce((acc, key) => (acc == null ? acc : acc[key]), obj);
  return result === undefined ? fallback : result;
}