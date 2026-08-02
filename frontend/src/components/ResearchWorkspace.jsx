/**
 * Main research workspace for TrustLens AI.
 *
 * Lets users submit content for analysis via raw text, a URL, or a
 * drag-and-drop / browsed file upload. Handles client-side validation,
 * upload progress, backend submission, and displays the resulting
 * research session summary with success/error feedback.
 */

import { useCallback, useMemo, useRef, useState } from "react";
import { post, upload } from "../services/api.js";
import { DEFAULT_SETTINGS } from "../config.js";

// ----------------------------------------------------------------------
// Constants
// ----------------------------------------------------------------------

const TABS = [
  { id: "text", label: "Text" },
  { id: "url", label: "URL" },
  { id: "upload", label: "Upload" },
];

const MAX_TEXT_LENGTH = 20000;
const URL_PATTERN = /^https?:\/\/[^\s/$.?#].[^\s]*$/i;

const STATUS_STYLES = {
  completed: { badge: "badge-verified", label: "Completed" },
  processing: { badge: "badge-warning", label: "Processing" },
  pending: { badge: "badge-warning", label: "Pending" },
  failed: { badge: "badge-contradiction", label: "Failed" },
};

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconUpload(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M12 16V4M12 4 7 9M12 4l5 5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconFile(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M7 3h7l5 5v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" strokeLinejoin="round" />
      <path d="M14 3v5h5" strokeLinejoin="round" />
    </svg>
  );
}

function IconX(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="m6 6 12 12M18 6 6 18" strokeLinecap="round" />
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

function IconAlertCircle(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 8v5" strokeLinecap="round" />
      <circle cx="12" cy="16" r="0.5" fill="currentColor" />
    </svg>
  );
}

// ----------------------------------------------------------------------
// Helpers
// ----------------------------------------------------------------------

/**
 * Get the lower-cased file extension (with leading dot) of a filename.
 * @param {string} filename - The filename to inspect.
 * @returns {string} The extension, e.g. ".pdf", or "" if none.
 */
function getFileExtension(filename) {
  const index = filename.lastIndexOf(".");
  return index === -1 ? "" : filename.slice(index).toLowerCase();
}

/**
 * Format a byte count into a human-readable string.
 * @param {number} bytes - The size in bytes.
 * @returns {string} A formatted size string (e.g. "2.4 MB").
 */
function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// ----------------------------------------------------------------------
// Component
// ----------------------------------------------------------------------

/**
 * The main research workspace for submitting content for analysis.
 * @param {{ onSessionCreated?: (session: object) => void }} props
 * @returns {JSX.Element} The rendered research workspace.
 */
export default function ResearchWorkspace({ onSessionCreated }) {
  const [activeTab, setActiveTab] = useState("text");

  // Text tab state
  const [textTitle, setTextTitle] = useState("");
  const [textContent, setTextContent] = useState("");

  // URL tab state
  const [urlTitle, setUrlTitle] = useState("");
  const [urlValue, setUrlValue] = useState("");
  const [urlTouched, setUrlTouched] = useState(false);

  // Upload tab state
  const [selectedFile, setSelectedFile] = useState(null);
  const [fileError, setFileError] = useState(null);
  const [isDragActive, setIsDragActive] = useState(false);
  const fileInputRef = useRef(null);

  // Submission state
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [session, setSession] = useState(null);
  const [errorMessage, setErrorMessage] = useState(null);

  const isUrlValid = useMemo(() => URL_PATTERN.test(urlValue.trim()), [urlValue]);

  // ---- Reset ----

  const resetWorkspace = useCallback(() => {
    setTextTitle("");
    setTextContent("");
    setUrlTitle("");
    setUrlValue("");
    setUrlTouched(false);
    setSelectedFile(null);
    setFileError(null);
    setUploadProgress(0);
    setSession(null);
    setErrorMessage(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }, []);

  // ---- File selection & validation ----

  const validateAndSetFile = useCallback((file) => {
    if (!file) return;

    const extension = getFileExtension(file.name);
    const maxBytes = DEFAULT_SETTINGS.MAX_UPLOAD_SIZE_MB * 1024 * 1024;

    if (!DEFAULT_SETTINGS.SUPPORTED_UPLOAD_EXTENSIONS.includes(extension)) {
      setFileError(
        `Unsupported file type "${extension || "unknown"}". Supported types: ${DEFAULT_SETTINGS.SUPPORTED_UPLOAD_EXTENSIONS.join(", ")}`
      );
      setSelectedFile(null);
      return;
    }

    if (file.size > maxBytes) {
      setFileError(
        `File exceeds the maximum allowed size of ${DEFAULT_SETTINGS.MAX_UPLOAD_SIZE_MB}MB.`
      );
      setSelectedFile(null);
      return;
    }

    setFileError(null);
    setSelectedFile(file);
  }, []);

  const handleFileInputChange = useCallback(
    (event) => {
      const file = event.target.files?.[0] || null;
      validateAndSetFile(file);
    },
    [validateAndSetFile]
  );

  const handleDrop = useCallback(
    (event) => {
      event.preventDefault();
      setIsDragActive(false);
      const file = event.dataTransfer.files?.[0] || null;
      validateAndSetFile(file);
    },
    [validateAndSetFile]
  );

  const handleDragOver = useCallback((event) => {
    event.preventDefault();
    setIsDragActive(true);
  }, []);

  const handleDragLeave = useCallback((event) => {
    event.preventDefault();
    setIsDragActive(false);
  }, []);

  const clearSelectedFile = useCallback(() => {
    setSelectedFile(null);
    setFileError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }, []);

  // ---- Submission ----

  const canSubmit = useMemo(() => {
    if (isSubmitting) return false;
    if (activeTab === "text") return textTitle.trim().length > 0 && textContent.trim().length > 0;
    if (activeTab === "url") return urlTitle.trim().length >= 0 && isUrlValid;
    if (activeTab === "upload") return Boolean(selectedFile) && !fileError;
    return false;
  }, [activeTab, textTitle, textContent, urlTitle, isUrlValid, selectedFile, fileError, isSubmitting]);

  const handleSubmit = useCallback(
    async (event) => {
      event.preventDefault();
      if (!canSubmit) return;

      setIsSubmitting(true);
      setErrorMessage(null);
      setUploadProgress(0);

      try {
        let response;

        if (activeTab === "text") {
          response = await post("/research/submit", {
            title: textTitle.trim(),
            raw_text: textContent.trim(),
          });
        } else if (activeTab === "url") {
          response = await post("/research/analyze-url", {
            url: urlValue.trim(),
            project_title: urlTitle.trim() || undefined,
          });
        } else {
          const formData = new FormData();
          formData.append("file", selectedFile);

          response = await upload("/research/upload", formData, {
            onUploadProgress: (progressEvent) => {
              if (!progressEvent.total) return;
              const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
              setUploadProgress(percent);
            },
          });
        }

        setSession(response);
        if (onSessionCreated) onSessionCreated(response);
      } catch (error) {
        setErrorMessage(error.message || "Something went wrong while submitting your research request.");
      } finally {
        setIsSubmitting(false);
      }
    },
    [activeTab, textTitle, textContent, urlTitle, urlValue, selectedFile, canSubmit, onSessionCreated]
  );

  const statusInfo = session ? STATUS_STYLES[session.status] || STATUS_STYLES.pending : null;

  // ----------------------------------------------------------------------
  // Render
  // ----------------------------------------------------------------------

  return (
    <div className="card mx-auto w-full max-w-3xl p-4 sm:p-6">
      <div className="mb-5">
        <h2 className="text-xl font-bold text-[#1F2937]">Start New Research</h2>
        <p className="mt-1 text-sm text-[#4B5563]">
          Submit text, a web page URL, or a document to extract and verify factual claims.
        </p>
      </div>

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Research input method"
        className="mb-5 flex gap-1 rounded-lg bg-[#F0FDF4] p-1"
      >
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex-1 rounded-md px-3 py-2 text-sm font-medium transition-colors duration-150 ${
              activeTab === tab.id
                ? "bg-white text-[#1F2937] shadow-sm"
                : "text-[#4B5563] hover:text-[#1F2937]"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} noValidate>
        {/* Text tab */}
        {activeTab === "text" && (
          <div className="space-y-4">
            <div>
              <label htmlFor="text-title" className="mb-1 block text-sm font-medium text-[#1F2937]">
                Title
              </label>
              <input
                id="text-title"
                type="text"
                value={textTitle}
                onChange={(event) => setTextTitle(event.target.value)}
                placeholder="e.g. Claims about renewable energy adoption"
                maxLength={255}
                className="w-full rounded-lg border border-[#D1FAE5] bg-white px-3 py-2 text-sm text-[#1F2937] placeholder:text-[#4B5563] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
                required
              />
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <label htmlFor="text-content" className="block text-sm font-medium text-[#1F2937]">
                  Content
                </label>
                <span
                  className={`text-xs ${
                    textContent.length > MAX_TEXT_LENGTH ? "text-[#dc2626]" : "text-[#4B5563]"
                  }`}
                  aria-live="polite"
                >
                  {textContent.length.toLocaleString()} / {MAX_TEXT_LENGTH.toLocaleString()}
                </span>
              </div>
              <textarea
                id="text-content"
                value={textContent}
                onChange={(event) => setTextContent(event.target.value.slice(0, MAX_TEXT_LENGTH))}
                placeholder="Paste the text you'd like TrustLens to analyze..."
                rows={8}
                className="w-full resize-y rounded-lg border border-[#D1FAE5] bg-white px-3 py-2 text-sm text-[#1F2937] placeholder:text-[#4B5563] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
                required
              />
            </div>
          </div>
        )}

        {/* URL tab */}
        {activeTab === "url" && (
          <div className="space-y-4">
            <div>
              <label htmlFor="url-title" className="mb-1 block text-sm font-medium text-[#1F2937]">
                Title <span className="font-normal text-[#4B5563]">(optional)</span>
              </label>
              <input
                id="url-title"
                type="text"
                value={urlTitle}
                onChange={(event) => setUrlTitle(event.target.value)}
                placeholder="e.g. News article on climate policy"
                maxLength={255}
                className="w-full rounded-lg border border-[#D1FAE5] bg-white px-3 py-2 text-sm text-[#1F2937] placeholder:text-[#4B5563] focus:border-[#4ADE80] focus:outline-none focus:ring-2 focus:ring-[#86EFAC]/40"
              />
            </div>

            <div>
              <label htmlFor="url-value" className="mb-1 block text-sm font-medium text-[#1F2937]">
                URL
              </label>
              <input
                id="url-value"
                type="url"
                value={urlValue}
                onChange={(event) => setUrlValue(event.target.value)}
                onBlur={() => setUrlTouched(true)}
                placeholder="https://example.com/article"
                aria-invalid={urlTouched && !isUrlValid}
                aria-describedby="url-error"
                className={`w-full rounded-lg border bg-white px-3 py-2 text-sm text-[#1F2937] placeholder:text-[#4B5563] focus:outline-none focus:ring-2 ${
                  urlTouched && !isUrlValid
                    ? "border-[#FCA5A5] focus:border-[#FCA5A5] focus:ring-[#FCA5A5]/40"
                    : "border-[#D1FAE5] focus:border-[#4ADE80] focus:ring-[#86EFAC]/40"
                }`}
                required
              />
              {urlTouched && !isUrlValid && (
                <p id="url-error" className="mt-1 text-xs text-[#dc2626]">
                  Please enter a valid URL starting with http:// or https://
                </p>
              )}
            </div>
          </div>
        )}

        {/* Upload tab */}
        {activeTab === "upload" && (
          <div className="space-y-3">
            <div
              onDrop={handleDrop}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-10 text-center transition-colors duration-150 ${
                isDragActive
                  ? "border-[#4ADE80] bg-[#F0FDF4]"
                  : "border-[#D1FAE5] bg-white"
              }`}
            >
              <IconUpload className="mb-3 h-8 w-8 text-[#4B5563]" />
              <p className="text-sm font-medium text-[#1F2937]">
                Drag and drop a file here, or
              </p>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="mt-2 rounded-lg bg-[#86EFAC] px-4 py-2 text-sm font-semibold text-[#1F2937] transition-colors duration-150 hover:bg-[#4ADE80]"
              >
                Browse files
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept={DEFAULT_SETTINGS.SUPPORTED_UPLOAD_EXTENSIONS.join(",")}
                onChange={handleFileInputChange}
                className="sr-only"
                aria-label="Upload document"
              />
              <p className="mt-3 text-xs text-[#4B5563]">
                Supported: {DEFAULT_SETTINGS.SUPPORTED_UPLOAD_EXTENSIONS.join(", ")} — up to{" "}
                {DEFAULT_SETTINGS.MAX_UPLOAD_SIZE_MB}MB
              </p>
            </div>

            {fileError && (
              <p role="alert" className="text-xs text-[#dc2626]">
                {fileError}
              </p>
            )}

            {selectedFile && !fileError && (
              <div className="flex items-center justify-between rounded-lg border border-[#D1FAE5] bg-white px-3 py-2">
                <div className="flex min-w-0 items-center gap-2">
                  <IconFile className="h-5 w-5 shrink-0 text-[#4B5563]" />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-[#1F2937]">
                      {selectedFile.name}
                    </p>
                    <p className="text-xs text-[#4B5563]">{formatFileSize(selectedFile.size)}</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={clearSelectedFile}
                  className="rounded-md p-1 text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937]"
                  aria-label="Remove selected file"
                >
                  <IconX className="h-4 w-4" />
                </button>
              </div>
            )}

            {isSubmitting && activeTab === "upload" && (
              <div className="w-full">
                <div className="h-2 w-full overflow-hidden rounded-full bg-[#F0FDF4]">
                  <div
                    className="h-full rounded-full bg-[#4ADE80] transition-all duration-150"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
                <p className="mt-1 text-right text-xs text-[#4B5563]">{uploadProgress}%</p>
              </div>
            )}
          </div>
        )}

        {/* Feedback */}
        {errorMessage && (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2 rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] px-3 py-2.5 text-sm text-[#b91c1c]"
          >
            <IconAlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        {session && (
          <div className="mt-4 rounded-lg border border-[#D1FAE5] bg-[#F0FDF4] p-4">
            <div className="flex items-start gap-2">
              <IconCheckCircle className="mt-0.5 h-5 w-5 shrink-0 text-[#16A34A]" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-[#1F2937]">Research session created</p>
                <dl className="mt-2 space-y-1 text-sm text-[#4B5563]">
                  <div className="flex justify-between gap-2">
                    <dt>Title</dt>
                    <dd className="truncate text-right text-[#1F2937]">{session.title}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt>Session ID</dt>
                    <dd className="truncate text-right font-mono text-xs text-[#1F2937]">
                      {session.id}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <dt>Status</dt>
                    <dd>
                      <span className={`badge ${statusInfo.badge}`}>{statusInfo.label}</span>
                    </dd>
                  </div>
                </dl>
              </div>
            </div>
          </div>
        )}

        {/* Actions */}
        <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={resetWorkspace}
            className="rounded-lg border border-[#D1FAE5] bg-white px-4 py-2 text-sm font-medium text-[#4B5563] transition-colors duration-150 hover:bg-[#F0FDF4] hover:text-[#1F2937]"
          >
            Reset
          </button>
          <button
            type="submit"
            disabled={!canSubmit}
            className="rounded-lg bg-[#86EFAC] px-4 py-2 text-sm font-semibold text-[#1F2937] transition-colors duration-150 hover:bg-[#4ADE80] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isSubmitting ? "Submitting..." : "Submit for Analysis"}
          </button>
        </div>
      </form>
    </div>
  );
}