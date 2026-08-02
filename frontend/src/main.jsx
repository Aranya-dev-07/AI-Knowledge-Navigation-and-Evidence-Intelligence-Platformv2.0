/**
 * React application entry point for TrustLens AI.
 *
 * Initializes the React 19 root, mounts the App component in
 * StrictMode, and boots the application into the DOM.
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./styles/global.css";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>
);