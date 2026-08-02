/**
 * Application routing configuration for TrustLens AI.
 *
 * Defines the top-level route tree using React Router v7, nesting all
 * primary pages under the shared AppShell layout. Page components are
 * lazy-loaded for code-splitting. Contains no business logic — purely
 * route-to-component wiring.
 */

import { lazy, Suspense } from "react";
import { createBrowserRouter } from "react-router-dom";
import AppShell from "./components/AppShell.jsx";
import { ROUTES } from "./config.js";

// ----------------------------------------------------------------------
// Lazy-loaded page components
// ----------------------------------------------------------------------

const LoginPage = lazy(() => import("./pages/LoginPage.jsx"));
const RegisterPage = lazy(() => import("./pages/RegisterPage.jsx"));
const DashboardPage = lazy(() => import("./pages/DashboardPage.jsx"));
const ResearchPage = lazy(() => import("./pages/ResearchPage.jsx"));
const ResearchDetailPage = lazy(() => import("./pages/ResearchDetailPage.jsx"));
const ResearchUploadPage = lazy(() => import("./pages/ResearchUploadPage.jsx"));
const ResearchUrlPage = lazy(() => import("./pages/ResearchUrlPage.jsx"));
const ClaimsPage = lazy(() => import("./pages/ClaimsPage.jsx"));
const VerificationPage = lazy(() => import("./pages/VerificationPage.jsx"));
const VerificationReportPage = lazy(() => import("./pages/VerificationReportPage.jsx"));
const VerificationHistoryPage = lazy(() => import("./pages/VerificationHistoryPage.jsx"));
const ProfilePage = lazy(() => import("./pages/ProfilePage.jsx"));
const SettingsPage = lazy(() => import("./pages/SettingsPage.jsx"));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage.jsx"));

// ----------------------------------------------------------------------
// Suspense wrapper
// ----------------------------------------------------------------------

/**
 * Wrap a lazily-loaded page element in a Suspense boundary with a
 * lightweight fallback.
 * @param {React.ReactNode} element - The page element to wrap.
 * @returns {JSX.Element} The Suspense-wrapped element.
 */
function withSuspense(element) {
  return (
    <Suspense
      fallback={
        <div className="flex h-full min-h-[50vh] items-center justify-center text-sm text-[#4B5563]">
          Loading...
        </div>
      }
    >
      {element}
    </Suspense>
  );
}

// ----------------------------------------------------------------------
// Router configuration
// ----------------------------------------------------------------------

const router = createBrowserRouter([
  {
    path: ROUTES.LOGIN,
    element: withSuspense(<LoginPage />),
  },
  {
    path: ROUTES.REGISTER,
    element: withSuspense(<RegisterPage />),
  },
  {
    path: ROUTES.HOME,
    element: <AppShell />,
    children: [
      {
        index: true,
        element: withSuspense(<DashboardPage />),
      },
      {
        path: ROUTES.DASHBOARD,
        element: withSuspense(<DashboardPage />),
      },
      {
        path: ROUTES.RESEARCH,
        element: withSuspense(<ResearchPage />),
      },
      {
        path: ROUTES.RESEARCH_UPLOAD,
        element: withSuspense(<ResearchUploadPage />),
      },
      {
        path: ROUTES.RESEARCH_URL,
        element: withSuspense(<ResearchUrlPage />),
      },
      {
        path: ROUTES.RESEARCH_DETAIL,
        element: withSuspense(<ResearchDetailPage />),
      },
      {
        path: ROUTES.CLAIMS,
        element: withSuspense(<ClaimsPage />),
      },
      {
        path: ROUTES.VERIFICATION,
        element: withSuspense(<VerificationPage />),
      },
      {
        path: ROUTES.VERIFICATION_HISTORY,
        element: withSuspense(<VerificationHistoryPage />),
      },
      {
        path: ROUTES.VERIFICATION_REPORT,
        element: withSuspense(<VerificationReportPage />),
      },
      {
        path: ROUTES.PROFILE,
        element: withSuspense(<ProfilePage />),
      },
      {
        path: ROUTES.SETTINGS,
        element: withSuspense(<SettingsPage />),
      },
    ],
  },
  {
    path: ROUTES.NOT_FOUND,
    element: withSuspense(<NotFoundPage />),
  },
]);

export default router;