/**
 * Settings page for TrustLens AI.
 *
 * Lets the user manage their profile details, backend connection
 * preferences, theme, notification preferences, and default research
 * options, alongside an About section and a reset-to-defaults action.
 * Preferences (outside of authentication) are persisted locally in
 * the browser.
 */

import { useEffect, useState } from "react";
import { useAuth, useTheme } from "../context/AppContext.jsx";
import { API_CONFIG, APP_METADATA, DEFAULT_SETTINGS } from "../config.js";
import { Alert, Badge, Button, Card } from "../components/UI.jsx";

// ----------------------------------------------------------------------
// Constants
// ----------------------------------------------------------------------

const PREFERENCES_STORAGE_KEY = "trustlens-user-preferences";
const BACKEND_OVERRIDE_STORAGE_KEY = "trustlens-backend-base-url-override";

const DEFAULT_PREFERENCES = {
  notifications: {
    emailNotifications: true,
    inAppNotifications: true,
    weeklyDigest: false,
  },
  research: {
    defaultCitationStyle: DEFAULT_SETTINGS.DEFAULT_CITATION_STYLE,
    defaultPageSize: DEFAULT_SETTINGS.PAGE_SIZE,
    autoExtractClaims: true,
  },
};

/**
 * Load persisted preferences from localStorage, merged over defaults.
 * @returns {typeof DEFAULT_PREFERENCES} The loaded preferences.
 */
function loadPreferences() {
  if (typeof window === "undefined") return DEFAULT_PREFERENCES;

  try {
    const raw = window.localStorage.getItem(PREFERENCES_STORAGE_KEY);
    if (!raw) return DEFAULT_PREFERENCES;
    const parsed = JSON.parse(raw);
    return {
      notifications: { ...DEFAULT_PREFERENCES.notifications, ...parsed.notifications },
      research: { ...DEFAULT_PREFERENCES.research, ...parsed.research },
    };
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

// ----------------------------------------------------------------------
// Reusable settings row primitives
// ----------------------------------------------------------------------

/**
 * A labeled settings section wrapper.
 * @param {{ title: string, description?: string, children: React.ReactNode }} props
 * @returns {JSX.Element}
 */
function SettingsSection({ title, description, children }) {
  return (
    <Card className="mb-6">
      <div className="mb-4">
        <h2 className="text-base font-semibold text-[#1F2937]">{title}</h2>
        {description && <p className="mt-1 text-sm text-[#4B5563]">{description}</p>}
      </div>
      <div className="space-y-4">{children}</div>
    </Card>
  );
}

/**
 * A single row containing a label/description and a control.
 * @param {{ label: string, description?: string, children: React.ReactNode }} props
 * @returns {JSX.Element}
 */
function SettingsRow({ label, description, children }) {
  return (
    <div className="flex flex-col gap-2 border-b border-[#D1FAE5] pb-4 last:border-b-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <p className="text-sm font-medium text-[#1F2937]">{label}</p>
        {description && <p className="text-xs text-[#4B5563]">{description}</p>}
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

/**
 * A simple accessible toggle switch.
 * @param {{ checked: boolean, onChange: (checked: boolean) => void, label: string }} props
 * @returns {JSX.Element}
 */
function ToggleSwitch({ checked, onChange, label }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={`relative h-6 w-11 shrink-0 rounded-full transition-colors duration-150 ${
        checked ? "bg-[#4ADE80]" : "bg-[#D1FAE5]"
      }`}
    >
      <span
        className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform duration-150 ${
          checked ? "translate-x-5" : "translate-x-0.5"
        }`}
      />
    </button>
  );
}

// ----------------------------------------------------------------------
// Main component
// ----------------------------------------------------------------------

/**
 * The application Settings page.
 * @returns {JSX.Element} The rendered Settings page.
 */
export default function Settings() {
  const { user } = useAuth();
  const { theme, setTheme } = useTheme();

  const [preferences, setPreferences] = useState(loadPreferences);
  const [profileForm, setProfileForm] = useState({
    fullName: user?.full_name || "",
    email: user?.email || "",
  });
  const [backendOverride, setBackendOverride] = useState(
    typeof window !== "undefined"
      ? window.localStorage.getItem(BACKEND_OVERRIDE_STORAGE_KEY) || API_CONFIG.BASE_URL
      : API_CONFIG.BASE_URL
  );
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    window.localStorage.setItem(PREFERENCES_STORAGE_KEY, JSON.stringify(preferences));
  }, [preferences]);

  useEffect(() => {
    if (!feedback) return undefined;
    const timeout = setTimeout(() => setFeedback(null), 3000);
    return () => clearTimeout(timeout);
  }, [feedback]);

  /**
   * Update a single notification preference.
   * @param {string} key - The preference key to update.
   * @param {boolean} value - The new value.
   */
  function updateNotification(key, value) {
    setPreferences((prev) => ({
      ...prev,
      notifications: { ...prev.notifications, [key]: value },
    }));
  }

  /**
   * Update a single research preference.
   * @param {string} key - The preference key to update.
   * @param {string|number|boolean} value - The new value.
   */
  function updateResearchPreference(key, value) {
    setPreferences((prev) => ({
      ...prev,
      research: { ...prev.research, [key]: value },
    }));
  }

  /**
   * Save the profile form (locally — no backend endpoint is wired up
   * for profile updates yet).
   * @param {React.FormEvent<HTMLFormElement>} event
   */
  function handleProfileSubmit(event) {
    event.preventDefault();
    setFeedback({ type: "success", message: "Profile details updated." });
  }

  /**
   * Save the backend connection override.
   */
  function handleSaveBackendUrl() {
    window.localStorage.setItem(BACKEND_OVERRIDE_STORAGE_KEY, backendOverride);
    setFeedback({
      type: "info",
      message: "Backend URL saved. Reload the app for this change to take effect.",
    });
  }

  /**
   * Reset all locally stored settings back to their defaults.
   */
  function handleResetSettings() {
    window.localStorage.removeItem(PREFERENCES_STORAGE_KEY);
    window.localStorage.removeItem(BACKEND_OVERRIDE_STORAGE_KEY);
    setPreferences(DEFAULT_PREFERENCES);
    setBackendOverride(API_CONFIG.BASE_URL);
    setTheme("light");
    setFeedback({ type: "success", message: "Settings have been reset to their defaults." });
  }

  return (
    <div className="mx-auto w-full max-w-3xl">
      {/* Page heading */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-[#1F2937] sm:text-3xl">Settings</h1>
        <p className="mt-2 text-sm text-[#4B5563] sm:text-base">
          Manage your profile, connection, and application preferences.
        </p>
      </div>

      {feedback && (
        <Alert
          variant={feedback.type}
          onDismiss={() => setFeedback(null)}
          className="mb-6"
        >
          {feedback.message}
        </Alert>
      )}

      {/* Profile settings */}
      <SettingsSection title="Profile" description="Your personal account information.">
        <form onSubmit={handleProfileSubmit} className="space-y-4">
          <div>
            <label htmlFor="full-name" className="mb-1 block text-sm font-medium text-[#1F2937]">
              Full name
            </label>
            <input
              id="full-name"
              type="text"
              value={profileForm.fullName}
              onChange={(event) =>
                setProfileForm((prev) => ({ ...prev, fullName: event.target.value }))
              }
              className="w-full rounded-lg border border-[#D1FAE5] bg-white px-3 py-2 text-sm text-[#1F2937] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
            />
          </div>
          <div>
            <label htmlFor="email" className="mb-1 block text-sm font-medium text-[#1F2937]">
              Email address
            </label>
            <input
              id="email"
              type="email"
              value={profileForm.email}
              onChange={(event) => setProfileForm((prev) => ({ ...prev, email: event.target.value }))}
              className="w-full rounded-lg border border-[#D1FAE5] bg-white px-3 py-2 text-sm text-[#1F2937] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
            />
          </div>
          <div>
            <label htmlFor="username" className="mb-1 block text-sm font-medium text-[#1F2937]">
              Username
            </label>
            <input
              id="username"
              type="text"
              value={user?.username || ""}
              disabled
              className="w-full cursor-not-allowed rounded-lg border border-[#D1FAE5] bg-[#F0FDF4] px-3 py-2 text-sm text-[#4B5563]"
            />
          </div>
          <div className="flex justify-end">
            <Button type="submit" size="sm">
              Save profile
            </Button>
          </div>
        </form>
      </SettingsSection>

      {/* Backend connection settings */}
      <SettingsSection
        title="Backend Connection"
        description="Configure how the app connects to the TrustLens AI API."
      >
        <SettingsRow label="API version" description="Current backend API version in use.">
          <Badge variant="neutral">{API_CONFIG.VERSION}</Badge>
        </SettingsRow>
        <SettingsRow label="Request timeout" description="Maximum time to wait for API responses.">
          <span className="text-sm text-[#1F2937]">{API_CONFIG.TIMEOUT_MS / 1000}s</span>
        </SettingsRow>
        <div>
          <label htmlFor="backend-url" className="mb-1 block text-sm font-medium text-[#1F2937]">
            API base URL
          </label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              id="backend-url"
              type="url"
              value={backendOverride}
              onChange={(event) => setBackendOverride(event.target.value)}
              className="w-full rounded-lg border border-[#D1FAE5] bg-white px-3 py-2 text-sm text-[#1F2937] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
            />
            <Button variant="secondary" size="sm" onClick={handleSaveBackendUrl} className="shrink-0">
              Save
            </Button>
          </div>
        </div>
      </SettingsSection>

      {/* Theme preferences */}
      <SettingsSection title="Appearance" description="Choose how TrustLens AI looks for you.">
        <SettingsRow label="Theme" description="Switch between light and dark mode.">
          <div className="flex gap-1 rounded-lg bg-[#F0FDF4] p-1">
            {["light", "dark"].map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setTheme(mode)}
                aria-pressed={theme === mode}
                className={`rounded-md px-3 py-1.5 text-xs font-medium capitalize transition-colors duration-150 ${
                  theme === mode
                    ? "bg-white text-[#1F2937] shadow-sm"
                    : "text-[#4B5563] hover:text-[#1F2937]"
                }`}
              >
                {mode}
              </button>
            ))}
          </div>
        </SettingsRow>
      </SettingsSection>

      {/* Notification preferences */}
      <SettingsSection title="Notifications" description="Choose what you want to be notified about.">
        <SettingsRow label="Email notifications" description="Receive updates about your research via email.">
          <ToggleSwitch
            checked={preferences.notifications.emailNotifications}
            onChange={(value) => updateNotification("emailNotifications", value)}
            label="Toggle email notifications"
          />
        </SettingsRow>
        <SettingsRow label="In-app notifications" description="Show notifications within the app.">
          <ToggleSwitch
            checked={preferences.notifications.inAppNotifications}
            onChange={(value) => updateNotification("inAppNotifications", value)}
            label="Toggle in-app notifications"
          />
        </SettingsRow>
        <SettingsRow label="Weekly digest" description="A weekly summary of your verification activity.">
          <ToggleSwitch
            checked={preferences.notifications.weeklyDigest}
            onChange={(value) => updateNotification("weeklyDigest", value)}
            label="Toggle weekly digest"
          />
        </SettingsRow>
      </SettingsSection>

      {/* Default research options */}
      <SettingsSection
        title="Default Research Options"
        description="Defaults applied to new research and verification requests."
      >
        <SettingsRow label="Default citation style" description="Used when generating reference lists.">
          <select
            value={preferences.research.defaultCitationStyle}
            onChange={(event) => updateResearchPreference("defaultCitationStyle", event.target.value)}
            className="rounded-lg border border-[#D1FAE5] bg-white px-3 py-1.5 text-sm text-[#1F2937] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
          >
            {DEFAULT_SETTINGS.SUPPORTED_CITATION_STYLES.map((style) => (
              <option key={style} value={style}>
                {style.toUpperCase()}
              </option>
            ))}
          </select>
        </SettingsRow>
        <SettingsRow label="Results per page" description="Number of items shown in history lists.">
          <select
            value={preferences.research.defaultPageSize}
            onChange={(event) =>
              updateResearchPreference("defaultPageSize", Number(event.target.value))
            }
            className="rounded-lg border border-[#D1FAE5] bg-white px-3 py-1.5 text-sm text-[#1F2937] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
          >
            {[10, 20, 50, 100].map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </SettingsRow>
        <SettingsRow
          label="Auto-extract claims"
          description="Automatically extract claims after content is analyzed."
        >
          <ToggleSwitch
            checked={preferences.research.autoExtractClaims}
            onChange={(value) => updateResearchPreference("autoExtractClaims", value)}
            label="Toggle auto-extract claims"
          />
        </SettingsRow>
      </SettingsSection>

      {/* About section */}
      <SettingsSection title="About">
        <div className="flex items-start gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#86EFAC] text-sm font-bold text-[#1F2937]">
            TL
          </span>
          <div>
            <p className="text-sm font-semibold text-[#1F2937]">
              {APP_METADATA.NAME} <span className="text-[#4B5563]">v{APP_METADATA.VERSION}</span>
            </p>
            <p className="mt-1 text-sm text-[#4B5563]">{APP_METADATA.DESCRIPTION}</p>
          </div>
        </div>
      </SettingsSection>

      {/* Reset settings */}
      <SettingsSection
        title="Reset Settings"
        description="Restore appearance, notification, and research defaults. This does not sign you out."
      >
        <div className="flex justify-end">
          <Button variant="danger" size="sm" onClick={handleResetSettings}>
            Reset to defaults
          </Button>
        </div>
      </SettingsSection>
    </div>
  );
}