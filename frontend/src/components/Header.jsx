/**
 * Top navigation header for TrustLens AI.
 *
 * Displays the current page title and breadcrumb trail, a global
 * search bar, notification and user profile sections, and a mobile
 * menu toggle. Styled with Tailwind CSS using the official TrustLens
 * color palette.
 */

import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth, useSidebar } from "../context/AppContext.jsx";
import { ROUTES } from "../config.js";

// ----------------------------------------------------------------------
// Inline icons (dependency-free)
// ----------------------------------------------------------------------

function IconMenu(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M4 7h16M4 12h16M4 17h16" strokeLinecap="round" />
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

function IconBell(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path
        d="M6 9a6 6 0 1 1 12 0c0 4 1.5 5.5 1.5 5.5H4.5S6 13 6 9Z"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M9.5 17a2.5 2.5 0 0 0 5 0" strokeLinecap="round" strokeLinejoin="round" />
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

// ----------------------------------------------------------------------
// Helpers
// ----------------------------------------------------------------------

/**
 * Derive a human-readable breadcrumb trail from the current URL path.
 * @param {string} pathname - The current location pathname.
 * @returns {{ label: string, to: string }[]} The breadcrumb trail.
 */
function deriveBreadcrumbs(pathname) {
  const segments = pathname.split("/").filter(Boolean);

  if (segments.length === 0) {
    return [{ label: "Dashboard", to: ROUTES.DASHBOARD }];
  }

  return segments.map((segment, index) => {
    const to = `/${segments.slice(0, index + 1).join("/")}`;
    const label = segment
      .replace(/-/g, " ")
      .replace(/\b\w/g, (char) => char.toUpperCase());
    return { label, to };
  });
}

/**
 * Get the initials to display in the user avatar.
 * @param {{ full_name?: string, username?: string, email?: string }|null} user
 *   The current user object.
 * @returns {string} A one- or two-letter initials string.
 */
function getUserInitials(user) {
  if (!user) return "?";
  const source = user.full_name || user.username || user.email || "";
  const parts = source.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

// ----------------------------------------------------------------------
// Header component
// ----------------------------------------------------------------------

/**
 * The application's top navigation header.
 * @param {{
 *   title?: string,
 *   breadcrumbs?: { label: string, to: string }[],
 *   onSearch?: (query: string) => void,
 *   notificationCount?: number
 * }} props - Header configuration.
 * @returns {JSX.Element} The rendered header.
 */
export default function Header({
  title,
  breadcrumbs,
  onSearch,
  notificationCount = 0,
}) {
  const { user, logout } = useAuth();
  const { setIsSidebarOpen } = useSidebar();
  const location = useLocation();

  const [searchValue, setSearchValue] = useState("");
  const [isProfileMenuOpen, setIsProfileMenuOpen] = useState(false);

  const trail = breadcrumbs || deriveBreadcrumbs(location.pathname);
  const pageTitle = title || trail[trail.length - 1]?.label || "Dashboard";

  /**
   * Handle search form submission.
   * @param {React.FormEvent<HTMLFormElement>} event - The submit event.
   */
  function handleSearchSubmit(event) {
    event.preventDefault();
    if (onSearch) {
      onSearch(searchValue);
    }
  }

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-[#D1FAE5] bg-[#F8FAFC]/95 px-4 backdrop-blur md:px-6">
      {/* Mobile menu button */}
      <button
        type="button"
        onClick={() => setIsSidebarOpen(true)}
        className="rounded-md p-2 text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937] md:hidden"
        aria-label="Open sidebar"
      >
        <IconMenu className="h-5 w-5" />
      </button>

      {/* Page title & breadcrumbs */}
      <div className="min-w-0 flex-shrink-0">
        <h1 className="truncate text-lg font-bold text-[#1F2937]">{pageTitle}</h1>
        <nav aria-label="Breadcrumb" className="hidden sm:block">
          <ol className="flex items-center gap-1 text-xs text-[#4B5563]">
            {trail.map((crumb, index) => (
              <li key={crumb.to} className="flex items-center gap-1">
                {index > 0 && <span aria-hidden="true">/</span>}
                {index === trail.length - 1 ? (
                  <span className="text-[#4B5563]">{crumb.label}</span>
                ) : (
                  <Link to={crumb.to} className="hover:text-[#1F2937] hover:underline">
                    {crumb.label}
                  </Link>
                )}
              </li>
            ))}
          </ol>
        </nav>
      </div>

      {/* Search bar */}
      <form
        onSubmit={handleSearchSubmit}
        className="ml-2 hidden max-w-md flex-1 items-center md:flex"
        role="search"
      >
        <div className="flex w-full items-center gap-2 rounded-lg border border-[#D1FAE5] bg-white px-3 py-2 focus-within:border-[#4ADE80] focus-within:ring-2 focus-within:ring-[#86EFAC]/40">
          <IconSearch className="h-4 w-4 shrink-0 text-[#4B5563]" />
          <input
            type="search"
            value={searchValue}
            onChange={(event) => setSearchValue(event.target.value)}
            placeholder="Search claims, sources, reports..."
            className="w-full bg-transparent text-sm text-[#1F2937] placeholder:text-[#4B5563] focus:outline-none"
            aria-label="Search"
          />
        </div>
      </form>

      <div className="ml-auto flex items-center gap-2">
        {/* Mobile search trigger */}
        <button
          type="button"
          className="rounded-md p-2 text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937] md:hidden"
          aria-label="Search"
        >
          <IconSearch className="h-5 w-5" />
        </button>

        {/* Notification placeholder */}
        <button
          type="button"
          className="relative rounded-md p-2 text-[#4B5563] hover:bg-[#F0FDF4] hover:text-[#1F2937]"
          aria-label={
            notificationCount > 0
              ? `${notificationCount} unread notifications`
              : "Notifications"
          }
        >
          <IconBell className="h-5 w-5" />
          {notificationCount > 0 && (
            <span className="absolute right-1.5 top-1.5 flex h-2.5 w-2.5 items-center justify-center rounded-full bg-[#FCA5A5] ring-2 ring-[#F8FAFC]" />
          )}
        </button>

        {/* User profile section */}
        <div className="relative">
          <button
            type="button"
            onClick={() => setIsProfileMenuOpen((prev) => !prev)}
            className="flex items-center gap-2 rounded-lg py-1.5 pl-1.5 pr-2 hover:bg-[#F0FDF4]"
            aria-haspopup="menu"
            aria-expanded={isProfileMenuOpen}
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#5EEAD4] text-sm font-semibold text-[#1F2937]">
              {getUserInitials(user)}
            </span>
            <span className="hidden text-left sm:block">
              <span className="block max-w-[8rem] truncate text-sm font-medium text-[#1F2937]">
                {user?.full_name || user?.username || "Guest"}
              </span>
            </span>
            <IconChevronDown className="hidden h-4 w-4 text-[#4B5563] sm:block" />
          </button>

          {isProfileMenuOpen && (
            <div
              role="menu"
              className="absolute right-0 mt-2 w-48 rounded-lg border border-[#D1FAE5] bg-white py-1 shadow-md"
            >
              <Link
                to={ROUTES.PROFILE}
                role="menuitem"
                className="block px-4 py-2 text-sm text-[#1F2937] hover:bg-[#F0FDF4]"
                onClick={() => setIsProfileMenuOpen(false)}
              >
                Profile
              </Link>
              <Link
                to={ROUTES.SETTINGS}
                role="menuitem"
                className="block px-4 py-2 text-sm text-[#1F2937] hover:bg-[#F0FDF4]"
                onClick={() => setIsProfileMenuOpen(false)}
              >
                Settings
              </Link>
              <hr className="my-1 border-[#D1FAE5]" />
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setIsProfileMenuOpen(false);
                  logout();
                }}
                className="block w-full px-4 py-2 text-left text-sm text-[#4B5563] hover:bg-[#F0FDF4]"
              >
                Log out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}