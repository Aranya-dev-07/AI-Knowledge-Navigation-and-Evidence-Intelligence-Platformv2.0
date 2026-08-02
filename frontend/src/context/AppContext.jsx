/**
 * Global application context for TrustLens AI.
 *
 * Provides shared, cross-cutting UI/application state — authentication,
 * theme, sidebar, loading, and error state — via React Context, along
 * with small reusable hooks for consuming each slice. Contains no
 * business logic (no API calls); state transitions are plain setters
 * intended to be driven by service/hook layers elsewhere in the app.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { THEME } from "../config.js";

// ----------------------------------------------------------------------
// Context definition
// ----------------------------------------------------------------------

const AppContext = createContext(undefined);

// ----------------------------------------------------------------------
// Provider
// ----------------------------------------------------------------------

/**
 * Provides global application state to the component tree.
 * @param {{ children: React.ReactNode }} props - Provider props.
 * @returns {JSX.Element} The context provider wrapping its children.
 */
export function AppProvider({ children }) {
  // ---- Authentication state ----
  const [user, setUser] = useState(null);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isAuthLoading, setIsAuthLoading] = useState(true);

  // ---- Theme state ----
  const [theme, setThemeState] = useState(() => {
    if (typeof window === "undefined") return THEME.DEFAULT_MODE;
    return window.localStorage.getItem(THEME.STORAGE_KEY) || THEME.DEFAULT_MODE;
  });

  // ---- Sidebar state ----
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);

  // ---- Global loading state ----
  const [isLoading, setIsLoading] = useState(false);
  const [loadingMessage, setLoadingMessage] = useState(null);

  // ---- Global error state ----
  const [error, setError] = useState(null);

  // ---- Theme persistence & document sync ----
  useEffect(() => {
    if (typeof window === "undefined") return;
    window.localStorage.setItem(THEME.STORAGE_KEY, theme);
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  // ---- Authentication actions ----
  const login = useCallback((userData) => {
    setUser(userData);
    setIsAuthenticated(true);
  }, []);

  const logout = useCallback(() => {
    setUser(null);
    setIsAuthenticated(false);
  }, []);

  // ---- Theme actions ----
  const toggleTheme = useCallback(() => {
    setThemeState((prev) => (prev === "light" ? "dark" : "light"));
  }, []);

  const setTheme = useCallback((newTheme) => {
    setThemeState(newTheme);
  }, []);

  // ---- Sidebar actions ----
  const toggleSidebar = useCallback(() => {
    setIsSidebarOpen((prev) => !prev);
  }, []);

  const toggleSidebarCollapse = useCallback(() => {
    setIsSidebarCollapsed((prev) => !prev);
  }, []);

  // ---- Loading actions ----
  const startLoading = useCallback((message = null) => {
    setLoadingMessage(message);
    setIsLoading(true);
  }, []);

  const stopLoading = useCallback(() => {
    setIsLoading(false);
    setLoadingMessage(null);
  }, []);

  // ---- Error actions ----
  const clearError = useCallback(() => {
    setError(null);
  }, []);

  const value = useMemo(
    () => ({
      // Authentication
      user,
      setUser,
      isAuthenticated,
      setIsAuthenticated,
      isAuthLoading,
      setIsAuthLoading,
      login,
      logout,

      // Theme
      theme,
      setTheme,
      toggleTheme,

      // Sidebar
      isSidebarOpen,
      setIsSidebarOpen,
      toggleSidebar,
      isSidebarCollapsed,
      setIsSidebarCollapsed,
      toggleSidebarCollapse,

      // Loading
      isLoading,
      loadingMessage,
      setIsLoading,
      startLoading,
      stopLoading,

      // Error
      error,
      setError,
      clearError,
    }),
    [
      user,
      isAuthenticated,
      isAuthLoading,
      login,
      logout,
      theme,
      setTheme,
      toggleTheme,
      isSidebarOpen,
      toggleSidebar,
      isSidebarCollapsed,
      toggleSidebarCollapse,
      isLoading,
      loadingMessage,
      startLoading,
      stopLoading,
      error,
      clearError,
    ]
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

// ----------------------------------------------------------------------
// Base hook
// ----------------------------------------------------------------------

/**
 * Access the full global application context.
 * @returns {object} The complete app context value.
 * @throws {Error} If used outside of an AppProvider.
 */
export function useAppContext() {
  const context = useContext(AppContext);
  if (context === undefined) {
    throw new Error("useAppContext must be used within an AppProvider");
  }
  return context;
}

// ----------------------------------------------------------------------
// Reusable, scoped hooks
// ----------------------------------------------------------------------

/**
 * Access authentication state and actions.
 * @returns {{
 *   user: object|null,
 *   setUser: Function,
 *   isAuthenticated: boolean,
 *   setIsAuthenticated: Function,
 *   isAuthLoading: boolean,
 *   setIsAuthLoading: Function,
 *   login: Function,
 *   logout: Function
 * }} Authentication slice of the app context.
 */
export function useAuth() {
  const {
    user,
    setUser,
    isAuthenticated,
    setIsAuthenticated,
    isAuthLoading,
    setIsAuthLoading,
    login,
    logout,
  } = useAppContext();

  return {
    user,
    setUser,
    isAuthenticated,
    setIsAuthenticated,
    isAuthLoading,
    setIsAuthLoading,
    login,
    logout,
  };
}

/**
 * Access theme state and actions.
 * @returns {{ theme: string, setTheme: Function, toggleTheme: Function }}
 *   Theme slice of the app context.
 */
export function useTheme() {
  const { theme, setTheme, toggleTheme } = useAppContext();
  return { theme, setTheme, toggleTheme };
}

/**
 * Access sidebar state and actions.
 * @returns {{
 *   isSidebarOpen: boolean,
 *   setIsSidebarOpen: Function,
 *   toggleSidebar: Function,
 *   isSidebarCollapsed: boolean,
 *   setIsSidebarCollapsed: Function,
 *   toggleSidebarCollapse: Function
 * }} Sidebar slice of the app context.
 */
export function useSidebar() {
  const {
    isSidebarOpen,
    setIsSidebarOpen,
    toggleSidebar,
    isSidebarCollapsed,
    setIsSidebarCollapsed,
    toggleSidebarCollapse,
  } = useAppContext();

  return {
    isSidebarOpen,
    setIsSidebarOpen,
    toggleSidebar,
    isSidebarCollapsed,
    setIsSidebarCollapsed,
    toggleSidebarCollapse,
  };
}

/**
 * Access global loading state and actions.
 * @returns {{
 *   isLoading: boolean,
 *   loadingMessage: string|null,
 *   setIsLoading: Function,
 *   startLoading: Function,
 *   stopLoading: Function
 * }} Loading slice of the app context.
 */
export function useLoading() {
  const { isLoading, loadingMessage, setIsLoading, startLoading, stopLoading } =
    useAppContext();

  return { isLoading, loadingMessage, setIsLoading, startLoading, stopLoading };
}

/**
 * Access global error state and actions.
 * @returns {{ error: any, setError: Function, clearError: Function }}
 *   Error slice of the app context.
 */
export function useError() {
  const { error, setError, clearError } = useAppContext();
  return { error, setError, clearError };
}

export default AppContext;