/**
 * Reusable UI primitives for TrustLens AI.
 *
 * A shared library of production-ready, accessible components used
 * throughout the application: Button, Card, Badge, Alert, Modal,
 * LoadingSpinner, SkeletonLoader, ProgressBar, SearchInput, EmptyState,
 * ErrorState, and Tooltip. Styled with Tailwind CSS using the official
 * TrustLens color palette.
 */

import { cloneElement, useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { classNames } from "../utils/helpers.js";

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconX(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="m6 6 12 12M18 6 6 18" strokeLinecap="round" />
    </svg>
  );
}

function IconSearch(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="11" cy="11" r="7" />
      <path d="m20 20-3.5-3.5" strokeLinecap="round" />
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

function IconCheckCircle(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="m8.5 12 2.5 2.5 4.5-5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconInfo(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5" strokeLinecap="round" />
      <circle cx="12" cy="8" r="0.5" fill="currentColor" />
    </svg>
  );
}

function IconInbox(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M4 12h4l2 3h4l2-3h4" strokeLinecap="round" strokeLinejoin="round" />
      <path
        d="M4 12 5.5 5a1 1 0 0 1 1-.8h11a1 1 0 0 1 1 .8L20 12v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-6Z"
        strokeLinejoin="round"
      />
    </svg>
  );
}

// ----------------------------------------------------------------------
// Button
// ----------------------------------------------------------------------

const BUTTON_VARIANTS = {
  primary: "bg-[#86EFAC] text-[#1F2937] hover:bg-[#4ADE80]",
  secondary: "bg-white text-[#1F2937] border border-[#D1FAE5] hover:bg-[#F0FDF4]",
  ghost: "bg-transparent text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937]",
  danger: "bg-[#FCA5A5] text-[#7f1d1d] hover:bg-[#f87171]",
};

const BUTTON_SIZES = {
  sm: "px-3 py-1.5 text-xs",
  md: "px-4 py-2 text-sm",
  lg: "px-5 py-2.5 text-base",
};

/**
 * A reusable, accessible button.
 * @param {{
 *   children: React.ReactNode,
 *   variant?: "primary"|"secondary"|"ghost"|"danger",
 *   size?: "sm"|"md"|"lg",
 *   isLoading?: boolean,
 *   disabled?: boolean,
 *   leftIcon?: React.ReactNode,
 *   rightIcon?: React.ReactNode,
 *   className?: string,
 *   type?: "button"|"submit"|"reset",
 *   [key: string]: any
 * }} props
 * @returns {JSX.Element}
 */
export function Button({
  children,
  variant = "primary",
  size = "md",
  isLoading = false,
  disabled = false,
  leftIcon = null,
  rightIcon = null,
  className = "",
  type = "button",
  ...rest
}) {
  return (
    <button
      type={type}
      disabled={disabled || isLoading}
      aria-busy={isLoading}
      className={classNames(
        "inline-flex items-center justify-center gap-2 rounded-lg font-semibold",
        "transition-colors duration-150 focus-visible:outline focus-visible:outline-2",
        "focus-visible:outline-offset-2 focus-visible:outline-[#7DD3FC]",
        "disabled:cursor-not-allowed disabled:opacity-50",
        BUTTON_VARIANTS[variant],
        BUTTON_SIZES[size],
        className
      )}
      {...rest}
    >
      {isLoading ? (
        <LoadingSpinner size="sm" className="text-current" />
      ) : (
        leftIcon && <span className="shrink-0">{leftIcon}</span>
      )}
      <span>{children}</span>
      {!isLoading && rightIcon && <span className="shrink-0">{rightIcon}</span>}
    </button>
  );
}

// ----------------------------------------------------------------------
// Card
// ----------------------------------------------------------------------

/**
 * A reusable content card.
 * @param {{
 *   children: React.ReactNode,
 *   className?: string,
 *   padding?: "none"|"sm"|"md"|"lg",
 *   as?: React.ElementType
 * }} props
 * @returns {JSX.Element}
 */
export function Card({ children, className = "", padding = "md", as: Component = "div" }) {
  const paddingClass = {
    none: "",
    sm: "p-3",
    md: "p-4",
    lg: "p-6",
  }[padding];

  return (
    <Component className={classNames("card", paddingClass, className)}>{children}</Component>
  );
}

// ----------------------------------------------------------------------
// Badge
// ----------------------------------------------------------------------

const BADGE_VARIANTS = {
  verified: "badge-verified",
  warning: "badge-warning",
  contradiction: "badge-contradiction",
  neutral: "badge-neutral",
};

/**
 * A reusable status badge/pill.
 * @param {{
 *   children: React.ReactNode,
 *   variant?: "verified"|"warning"|"contradiction"|"neutral",
 *   className?: string
 * }} props
 * @returns {JSX.Element}
 */
export function Badge({ children, variant = "neutral", className = "" }) {
  return (
    <span className={classNames("badge", BADGE_VARIANTS[variant] || BADGE_VARIANTS.neutral, className)}>
      {children}
    </span>
  );
}

// ----------------------------------------------------------------------
// Alert
// ----------------------------------------------------------------------

const ALERT_CONFIG = {
  success: {
    icon: IconCheckCircle,
    className: "border-[#86EFAC] bg-[#F0FDF4] text-[#166534]",
  },
  warning: {
    icon: IconAlertCircle,
    className: "border-[#FACC15] bg-[#FEFCE8] text-[#854d0e]",
  },
  error: {
    icon: IconAlertCircle,
    className: "border-[#FCA5A5] bg-[#FEF2F2] text-[#b91c1c]",
  },
  info: {
    icon: IconInfo,
    className: "border-[#7DD3FC] bg-[#F0F9FF] text-[#075985]",
  },
};

/**
 * A reusable inline alert banner.
 * @param {{
 *   variant?: "success"|"warning"|"error"|"info",
 *   title?: string,
 *   children: React.ReactNode,
 *   onDismiss?: () => void,
 *   className?: string
 * }} props
 * @returns {JSX.Element}
 */
export function Alert({ variant = "info", title, children, onDismiss, className = "" }) {
  const config = ALERT_CONFIG[variant] || ALERT_CONFIG.info;
  const Icon = config.icon;
  const role = variant === "error" || variant === "warning" ? "alert" : "status";

  return (
    <div
      role={role}
      className={classNames("flex items-start gap-2 rounded-lg border px-4 py-3 text-sm", config.className, className)}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">
        {title && <p className="font-semibold">{title}</p>}
        <div>{children}</div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss"
          className="shrink-0 rounded-md p-0.5 hover:bg-black/5"
        >
          <IconX className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}

// ----------------------------------------------------------------------
// Modal
// ----------------------------------------------------------------------

/**
 * A reusable, accessible modal dialog rendered via a portal.
 * @param {{
 *   isOpen: boolean,
 *   onClose: () => void,
 *   title?: string,
 *   children: React.ReactNode,
 *   footer?: React.ReactNode,
 *   size?: "sm"|"md"|"lg"
 * }} props
 * @returns {JSX.Element|null}
 */
export function Modal({ isOpen, onClose, title, children, footer, size = "md" }) {
  const titleId = useId();
  const dialogRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return undefined;

    function handleKeyDown(event) {
      if (event.key === "Escape") onClose();
    }

    document.addEventListener("keydown", handleKeyDown);
    dialogRef.current?.focus();

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [isOpen, onClose]);

  if (!isOpen || typeof document === "undefined") return null;

  const sizeClass = {
    sm: "max-w-sm",
    md: "max-w-lg",
    lg: "max-w-2xl",
  }[size];

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4">
      <div
        className="absolute inset-0 bg-slate-900/40"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
        tabIndex={-1}
        className={classNames(
          "relative z-10 w-full rounded-xl bg-white shadow-lg focus:outline-none",
          sizeClass
        )}
      >
        {title && (
          <div className="flex items-center justify-between border-b border-[#D1FAE5] px-5 py-4">
            <h2 id={titleId} className="text-base font-semibold text-[#1F2937]">
              {title}
            </h2>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close dialog"
              className="rounded-md p-1 text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937]"
            >
              <IconX className="h-5 w-5" />
            </button>
          </div>
        )}

        <div className="max-h-[70vh] overflow-y-auto px-5 py-4">{children}</div>

        {footer && (
          <div className="flex justify-end gap-2 border-t border-[#D1FAE5] px-5 py-4">{footer}</div>
        )}
      </div>
    </div>,
    document.body
  );
}

// ----------------------------------------------------------------------
// Loading Spinner
// ----------------------------------------------------------------------

const SPINNER_SIZES = {
  sm: "h-4 w-4 border-2",
  md: "h-6 w-6 border-2",
  lg: "h-9 w-9 border-[3px]",
};

/**
 * A reusable loading spinner.
 * @param {{ size?: "sm"|"md"|"lg", label?: string, className?: string }} props
 * @returns {JSX.Element}
 */
export function LoadingSpinner({ size = "md", label = "Loading...", className = "" }) {
  return (
    <span role="status" className={classNames("inline-flex items-center gap-2", className)}>
      <span
        className={classNames(
          "animate-spin rounded-full border-[#D1FAE5] border-t-[#4ADE80]",
          SPINNER_SIZES[size]
        )}
        aria-hidden="true"
      />
      <span className="sr-only">{label}</span>
    </span>
  );
}

// ----------------------------------------------------------------------
// Skeleton Loader
// ----------------------------------------------------------------------

/**
 * A reusable skeleton loading placeholder.
 * @param {{ className?: string, count?: number }} props
 * @returns {JSX.Element}
 */
export function SkeletonLoader({ className = "h-4 w-full", count = 1 }) {
  return (
    <div role="status" aria-label="Loading content" className="space-y-2">
      {Array.from({ length: count }).map((_, index) => (
        <div
          key={index}
          className={classNames("animate-pulse rounded-md bg-[#F0FDF4]", className)}
        />
      ))}
    </div>
  );
}

// ----------------------------------------------------------------------
// Progress Bar
// ----------------------------------------------------------------------

/**
 * A reusable, accessible progress bar.
 * @param {{
 *   value: number,
 *   max?: number,
 *   label?: string,
 *   showValue?: boolean,
 *   color?: string,
 *   className?: string
 * }} props
 * @returns {JSX.Element}
 */
export function ProgressBar({ value, max = 100, label, showValue = false, color = "#4ADE80", className = "" }) {
  const percent = Math.min(100, Math.max(0, (value / max) * 100));

  return (
    <div className={classNames("w-full", className)}>
      {(label || showValue) && (
        <div className="mb-1 flex items-center justify-between text-xs text-[#4B5563]">
          {label && <span>{label}</span>}
          {showValue && <span className="font-medium text-[#1F2937]">{Math.round(percent)}%</span>}
        </div>
      )}
      <div
        role="progressbar"
        aria-valuenow={Math.round(percent)}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-2 w-full overflow-hidden rounded-full bg-[#F0FDF4]"
      >
        <div
          className="h-full rounded-full transition-all duration-200"
          style={{ width: `${percent}%`, backgroundColor: color }}
        />
      </div>
    </div>
  );
}

// ----------------------------------------------------------------------
// Search Input
// ----------------------------------------------------------------------

/**
 * A reusable search input with a leading search icon.
 * @param {{
 *   value: string,
 *   onChange: (value: string) => void,
 *   placeholder?: string,
 *   ariaLabel?: string,
 *   className?: string,
 *   onSubmit?: (value: string) => void
 * }} props
 * @returns {JSX.Element}
 */
export function SearchInput({
  value,
  onChange,
  placeholder = "Search...",
  ariaLabel = "Search",
  className = "",
  onSubmit,
}) {
  return (
    <form
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit?.(value);
      }}
      className={classNames(
        "flex items-center gap-2 rounded-lg border border-[#D1FAE5] bg-white px-3 py-2",
        "focus-within:border-[#4ADE80] focus-within:ring-2 focus-within:ring-[#86EFAC]/40",
        className
      )}
    >
      <IconSearch className="h-4 w-4 shrink-0 text-[#4B5563]" />
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        aria-label={ariaLabel}
        className="w-full bg-transparent text-sm text-[#1F2937] placeholder:text-[#4B5563] focus:outline-none"
      />
    </form>
  );
}

// ----------------------------------------------------------------------
// Empty State
// ----------------------------------------------------------------------

/**
 * A reusable empty-state placeholder.
 * @param {{
 *   icon?: React.ReactNode,
 *   title: string,
 *   description?: string,
 *   action?: React.ReactNode,
 *   className?: string
 * }} props
 * @returns {JSX.Element}
 */
export function EmptyState({ icon, title, description, action, className = "" }) {
  return (
    <div
      className={classNames(
        "flex flex-col items-center justify-center rounded-lg border border-dashed border-[#D1FAE5] bg-white px-4 py-10 text-center",
        className
      )}
    >
      <span className="mb-3 text-[#4B5563]">{icon || <IconInbox className="h-8 w-8" />}</span>
      <p className="text-sm font-medium text-[#1F2937]">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-[#4B5563]">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

// ----------------------------------------------------------------------
// Error State
// ----------------------------------------------------------------------

/**
 * A reusable error-state placeholder with an optional retry action.
 * @param {{
 *   title?: string,
 *   description?: string,
 *   onRetry?: () => void,
 *   className?: string
 * }} props
 * @returns {JSX.Element}
 */
export function ErrorState({
  title = "Something went wrong",
  description,
  onRetry,
  className = "",
}) {
  return (
    <div
      role="alert"
      className={classNames(
        "flex flex-col items-center justify-center rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] px-4 py-10 text-center",
        className
      )}
    >
      <IconAlertCircle className="mb-3 h-8 w-8 text-[#b91c1c]" />
      <p className="text-sm font-semibold text-[#b91c1c]">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-[#b91c1c]/80">{description}</p>}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 rounded-md border border-[#FCA5A5] px-3 py-1.5 text-xs font-medium text-[#b91c1c] hover:bg-[#FCA5A5]/10"
        >
          Try again
        </button>
      )}
    </div>
  );
}

// ----------------------------------------------------------------------
// Tooltip
// ----------------------------------------------------------------------

const TOOLTIP_POSITIONS = {
  top: "bottom-full left-1/2 mb-2 -translate-x-1/2",
  bottom: "top-full left-1/2 mt-2 -translate-x-1/2",
  left: "right-full top-1/2 mr-2 -translate-y-1/2",
  right: "left-full top-1/2 ml-2 -translate-y-1/2",
};

/**
 * A reusable, accessible tooltip that wraps its trigger child.
 * @param {{
 *   content: React.ReactNode,
 *   children: React.ReactElement,
 *   position?: "top"|"bottom"|"left"|"right"
 * }} props
 * @returns {JSX.Element}
 */
export function Tooltip({ content, children, position = "top" }) {
  const [isVisible, setIsVisible] = useState(false);
  const tooltipId = useId();

  return (
    <span
      className="relative inline-flex"
      onMouseEnter={() => setIsVisible(true)}
      onMouseLeave={() => setIsVisible(false)}
      onFocus={() => setIsVisible(true)}
      onBlur={() => setIsVisible(false)}
    >
      {cloneElement(children, { "aria-describedby": tooltipId })}

      {isVisible && (
        <span
          id={tooltipId}
          role="tooltip"
          className={classNames(
            "pointer-events-none absolute z-50 whitespace-nowrap rounded-md bg-[#1F2937] px-2 py-1 text-xs text-white shadow-md",
            TOOLTIP_POSITIONS[position]
          )}
        >
          {content}
        </span>
      )}
    </span>
  );
}