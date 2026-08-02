/**
 * Shared application layout shell for TrustLens AI.
 *
 * Composes the Sidebar and Header around a scrollable main content
 * area rendered via React Router's Outlet. Purely structural — no
 * page-specific logic lives here.
 */

import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar.jsx";
import Header from "./Header.jsx";

/**
 * The application's shared layout shell.
 * @returns {JSX.Element} The rendered layout shell.
 */
export default function AppShell() {
  return (
    <div className="flex h-screen w-full overflow-hidden bg-[#F8FAFC]">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <Header />

        <main className="flex-1 overflow-y-auto">
          <div className="container-page py-6 md:py-8">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}