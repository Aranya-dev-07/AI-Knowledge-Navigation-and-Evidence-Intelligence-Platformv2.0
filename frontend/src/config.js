/**
 * Central frontend configuration for TrustLens AI.
 *
 * Reads runtime values from Vite environment variables (import.meta.env)
 * where appropriate, falling back to sensible defaults. All exported
 * objects are deep-frozen to keep configuration immutable and prevent
 * accidental mutation elsewhere in the app. Contains no business logic.
 */

/**
 * Recursively freeze an object so nested values are also immutable.
 * @param {object} obj - The object to deep-freeze.
 * @returns {object} The same object, deeply frozen.
 */
function deepFreeze(obj) {
  Object.getOwnPropertyNames(obj).forEach((key) => {
    const value = obj[key];
    if (value && typeof value === "object" && !Object.isFrozen(value)) {
      deepFreeze(value);
    }
  });
  return Object.freeze(obj);
}

// ----------------------------------------------------------------------
// Environment configuration
// ----------------------------------------------------------------------

export const ENV = deepFreeze({
  MODE: import.meta.env.MODE || "development",
  IS_DEV: import.meta.env.DEV ?? true,
  IS_PROD: import.meta.env.PROD ?? false,
});

// ----------------------------------------------------------------------
// Backend API configuration
// ----------------------------------------------------------------------

export const API_VERSION = "v1";

export const API_CONFIG = deepFreeze({
  BASE_URL: import.meta.env.VITE_API_BASE_URL || "http://localhost:8000",
  VERSION: API_VERSION,
  PREFIX: `/api/${API_VERSION}`,
  get FULL_BASE_URL() {
    return `${this.BASE_URL}${this.PREFIX}`;
  },
  TIMEOUT_MS: Number(import.meta.env.VITE_API_TIMEOUT_MS) || 30000,
});

// ----------------------------------------------------------------------
// Application metadata
// ----------------------------------------------------------------------

export const APP_METADATA = deepFreeze({
  NAME: "TrustLens AI",
  TAGLINE: "AI-Powered Research, Verification & Knowledge Intelligence",
  VERSION: import.meta.env.VITE_APP_VERSION || "1.0.0",
  DESCRIPTION:
    "An AI-powered platform to help people understand, verify, and navigate digital information with transparency and evidence.",
});

// ----------------------------------------------------------------------
// Route constants
// ----------------------------------------------------------------------

export const ROUTES = deepFreeze({
  HOME: "/",
  LOGIN: "/login",
  REGISTER: "/register",
  DASHBOARD: "/dashboard",
  RESEARCH: "/research",
  RESEARCH_DETAIL: "/research/:sessionId",
  RESEARCH_UPLOAD: "/research/upload",
  RESEARCH_URL: "/research/url",
  CLAIMS: "/research/:sessionId/claims",
  VERIFICATION: "/verification",
  VERIFICATION_REPORT: "/verification/reports/:reportId",
  VERIFICATION_HISTORY: "/verification/history",
  PROFILE: "/profile",
  SETTINGS: "/settings",
  NOT_FOUND: "*",
});

// ----------------------------------------------------------------------
// Theme configuration
// ----------------------------------------------------------------------

export const THEME = deepFreeze({
  DEFAULT_MODE: "light",
  STORAGE_KEY: "trustlens-theme",
  COLORS: {
    primary: "#2563eb",
    secondary: "#7c3aed",
    success: "#16a34a",
    warning: "#d97706",
    danger: "#dc2626",
    neutral: "#6b7280",
    background: "#ffffff",
    backgroundDark: "#0f172a",
  },
  FONT_FAMILY: "'Inter', system-ui, sans-serif",
});

// ----------------------------------------------------------------------
// Feature flags
// ----------------------------------------------------------------------

export const FEATURE_FLAGS = deepFreeze({
  ENABLE_URL_ANALYSIS: true,
  ENABLE_DOCUMENT_UPLOAD: true,
  ENABLE_BATCH_VERIFICATION: true,
  ENABLE_CITATION_EXPORT: true,
  ENABLE_BROWSER_EXTENSION_PROMPT: false,
  ENABLE_DARK_MODE: true,
});

// ----------------------------------------------------------------------
// Default application settings
// ----------------------------------------------------------------------

export const DEFAULT_SETTINGS = deepFreeze({
  PAGE_SIZE: 20,
  MAX_PAGE_SIZE: 100,
  DEFAULT_CITATION_STYLE: "apa",
  SUPPORTED_CITATION_STYLES: ["apa", "mla", "ieee", "bibtex"],
  MAX_UPLOAD_SIZE_MB: 25,
  SUPPORTED_UPLOAD_EXTENSIONS: [
    ".pdf",
    ".docx",
    ".txt",
    ".png",
    ".jpg",
    ".jpeg",
    ".mp3",
    ".wav",
    ".mp4",
  ],
  REQUEST_RETRY_ATTEMPTS: 3,
  TOAST_DURATION_MS: 4000,
});

// ----------------------------------------------------------------------
// Aggregate default export
// ----------------------------------------------------------------------

const config = deepFreeze({
  env: ENV,
  api: API_CONFIG,
  app: APP_METADATA,
  routes: ROUTES,
  theme: THEME,
  features: FEATURE_FLAGS,
  defaults: DEFAULT_SETTINGS,
});

export default config;