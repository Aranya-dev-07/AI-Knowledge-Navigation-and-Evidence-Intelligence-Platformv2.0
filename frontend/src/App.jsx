/**
 * Root application component for TrustLens AI.
 *
 * Wires together global providers, the router, and top-level error
 * boundary handling. Contains no business logic — purely application
 * bootstrapping and composition.
 */

import { RouterProvider } from "react-router-dom";
import { AppProvider } from "./context/AppContext.jsx";
import ErrorBoundary from "./components/ErrorBoundary.jsx";
import router from "./routes.jsx";
import "./styles/global.css";

/**
 * The root application component.
 * @returns {JSX.Element} The fully composed application tree.
 */
export default function App() {
  return (
    <ErrorBoundary>
      <AppProvider>
        <RouterProvider router={router} />
      </AppProvider>
    </ErrorBoundary>
  );
}