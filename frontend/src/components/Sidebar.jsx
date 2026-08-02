/**
 * Primary sidebar navigation for TrustLens AI.
 *
 * A responsive, collapsible sidebar with the application logo, primary
 * navigation links (with active-route highlighting), and a footer
 * section. Built with React Router's NavLink and styled with Tailwind
 * CSS using the official TrustLens color palette.
 */

import { NavLink } from "react-router-dom";
import { useSidebar } from "../context/AppContext.jsx";
import { APP_METADATA, ROUTES } from "../config.js";

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconHome(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M3 11.5 12 4l9 7.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M5 10v9a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1v-9" strokeLinecap="round" strokeLinejoin="round" />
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

function IconClock(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 8v4.5l3 2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconSettings(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <circle cx="12" cy="12" r="3" />
      <path
        d="M19.4 13.5a7.7 7.7 0 0 0 0-3l1.9-1.5-2-3.4-2.2.9a7.6 7.6 0 0 0-2.6-1.5L14 2.5h-4l-.5 2.5a7.6 7.6 0 0 0-2.6 1.5l-2.2-.9-2 3.4L4.6 10.5a7.7 7.7 0 0 0 0 3l-1.9 1.5 2 3.4 2.2-.9c.76.66 1.64 1.17 2.6 1.5l.5 2.5h4l.5-2.5a7.6 7.6 0 0 0 2.6-1.5l2.2.9 2-3.4-1.9-1.5Z"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function IconChevronLeft(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="m14.5 6-6 6 6 6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconChevronRight(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="m9.5 6 6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconMenu(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M4 7h16M4 12h16M4 17h16" strokeLinecap="round" />
    </svg>
  );
}

// ----------------------------------------------------------------------
// Navigation configuration
// ----------------------------------------------------------------------

const NAV_ITEMS = [
  { label: "Dashboard", to: ROUTES.DASHBOARD, icon: IconHome },
  { label: "Research", to: ROUTES.RESEARCH, icon: IconSearch },
  { label: "Verification", to: ROUTES.VERIFICATION, icon: IconShieldCheck },
  { label: "History", to: ROUTES.VERIFICATION_HISTORY, icon: IconClock },
];

// ----------------------------------------------------------------------
// Sidebar component
// ----------------------------------------------------------------------

/**
 * The application's primary sidebar navigation.
 * @returns {JSX.Element} The rendered sidebar.
 */
export default function Sidebar() {
  const {
    isSidebarOpen,
    setIsSidebarOpen,
    isSidebarCollapsed,
    toggleSidebarCollapse,
  } = useSidebar();

  const widthClass = isSidebarCollapsed ? "w-20" : "w-64";

  return (
    <>
      {/* Mobile overlay */}
      {isSidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 md:hidden"
          onClick={() => setIsSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r
          border-[#D1FAE5] bg-[#ECFDF5] transition-all duration-200 ease-in-out
          ${widthClass}
          ${isSidebarOpen ? "translate-x-0" : "-translate-x-full"}
          md:static md:translate-x-0`}
        aria-label="Primary navigation"
      >
        {/* Logo / Header */}
        <div className="flex h-16 items-center justify-between border-b border-[#D1FAE5] px-4">
          <div className="flex items-center gap-2 overflow-hidden">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#86EFAC] text-[#1F2937]">
              <IconShieldCheck className="h-5 w-5" />
            </div>
            {!isSidebarCollapsed && (
              <span className="truncate text-lg font-bold text-[#1F2937]">
                {APP_METADATA.NAME}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => setIsSidebarOpen(false)}
            className="rounded-md p-1.5 text-[#4B5563] hover:bg-[#F0FDF4] md:hidden"
            aria-label="Close sidebar"
          >
            <IconMenu className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation links */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map(({ label, to, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium
                transition-colors duration-150
                ${
                  isActive
                    ? "bg-[#86EFAC] text-[#1F2937]"
                    : "text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937]"
                }`
              }
              title={isSidebarCollapsed ? label : undefined}
            >
              <Icon className="h-5 w-5 shrink-0" />
              {!isSidebarCollapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        {/* Footer section */}
        <div className="border-t border-[#D1FAE5] px-3 py-4">
          <NavLink
            to={ROUTES.SETTINGS}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium
              transition-colors duration-150
              ${
                isActive
                  ? "bg-[#86EFAC] text-[#1F2937]"
                  : "text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937]"
              }`
            }
            title={isSidebarCollapsed ? "Settings" : undefined}
          >
            <IconSettings className="h-5 w-5 shrink-0" />
            {!isSidebarCollapsed && <span className="truncate">Settings</span>}
          </NavLink>

          <button
            type="button"
            onClick={toggleSidebarCollapse}
            className="mt-2 hidden w-full items-center justify-center gap-2 rounded-lg
              px-3 py-2 text-sm font-medium text-[#4B5563] hover:bg-[#F0FDF4]
              hover:text-[#1F2937] md:flex"
            aria-label={isSidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {isSidebarCollapsed ? (
              <IconChevronRight className="h-5 w-5" />
            ) : (
              <>
                <IconChevronLeft className="h-5 w-5" />
                <span>Collapse</span>
              </>
            )}
          </button>

          {!isSidebarCollapsed && (
            <p className="mt-3 truncate text-xs text-[#4B5563]">
              {APP_METADATA.NAME} v{APP_METADATA.VERSION}
            </p>
          )}
        </div>
      </aside>
    </>
  );
}