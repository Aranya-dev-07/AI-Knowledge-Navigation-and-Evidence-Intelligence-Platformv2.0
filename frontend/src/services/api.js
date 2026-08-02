/**
 * Centralized API client for TrustLens AI backend communication.
 *
 * Wraps a configured Axios instance with automatic JWT handling,
 * request/response interceptors, standardized error normalization, and
 * simple GET/POST/PUT/PATCH/DELETE helpers. Contains no React
 * components — pure service module.
 */

import axios from "axios";
import { API_CONFIG } from "../config.js";

// ----------------------------------------------------------------------
// Token storage helpers
// ----------------------------------------------------------------------

const ACCESS_TOKEN_KEY = "trustlens_access_token";
const REFRESH_TOKEN_KEY = "trustlens_refresh_token";

/**
 * Retrieve the stored JWT access token, if any.
 * @returns {string|null} The stored access token, or null.
 */
export function getAccessToken() {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

/**
 * Retrieve the stored JWT refresh token, if any.
 * @returns {string|null} The stored refresh token, or null.
 */
export function getRefreshToken() {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

/**
 * Persist a new pair of access/refresh tokens.
 * @param {string} accessToken - The JWT access token.
 * @param {string} refreshToken - The JWT refresh token.
 */
export function setAuthTokens(accessToken, refreshToken) {
  localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  if (refreshToken) {
    localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  }
}

/**
 * Clear any stored authentication tokens (e.g. on logout).
 */
export function clearAuthTokens() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

// ----------------------------------------------------------------------
// Axios instance
// ----------------------------------------------------------------------

const apiClient = axios.create({
  baseURL: API_CONFIG.FULL_BASE_URL,
  timeout: API_CONFIG.TIMEOUT_MS,
  headers: {
    "Content-Type": "application/json",
  },
});

// ----------------------------------------------------------------------
// Request interceptor — automatic Authorization header
// ----------------------------------------------------------------------

apiClient.interceptors.request.use(
  (requestConfig) => {
    const token = getAccessToken();
    if (token) {
      requestConfig.headers.Authorization = `Bearer ${token}`;
    }
    return requestConfig;
  },
  (error) => Promise.reject(normalizeError(error))
);

// ----------------------------------------------------------------------
// Response interceptor — token refresh & error normalization
// ----------------------------------------------------------------------

let isRefreshing = false;
let pendingRequests = [];

/**
 * Resolve all requests that were queued while a token refresh was in
 * flight.
 * @param {string|null} newToken - The newly issued access token, or
 *   null if the refresh failed.
 */
function resolvePendingRequests(newToken) {
  pendingRequests.forEach((callback) => callback(newToken));
  pendingRequests = [];
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;

    const isUnauthorized = error.response && error.response.status === 401;
    const isRetry = originalRequest && originalRequest._retry;
    const isAuthEndpoint =
      originalRequest &&
      typeof originalRequest.url === "string" &&
      originalRequest.url.includes("/auth/");

    if (isUnauthorized && !isRetry && !isAuthEndpoint && getRefreshToken()) {
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          pendingRequests.push((newToken) => {
            if (!newToken) {
              reject(normalizeError(error));
              return;
            }
            originalRequest.headers.Authorization = `Bearer ${newToken}`;
            resolve(apiClient(originalRequest));
          });
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const refreshToken = getRefreshToken();
        const { data } = await axios.post(
          `${API_CONFIG.FULL_BASE_URL}/auth/refresh`,
          { refresh_token: refreshToken },
          { timeout: API_CONFIG.TIMEOUT_MS }
        );

        setAuthTokens(data.access_token, data.refresh_token);
        resolvePendingRequests(data.access_token);

        originalRequest.headers.Authorization = `Bearer ${data.access_token}`;
        return apiClient(originalRequest);
      } catch (refreshError) {
        resolvePendingRequests(null);
        clearAuthTokens();
        return Promise.reject(normalizeError(refreshError));
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(normalizeError(error));
  }
);

// ----------------------------------------------------------------------
// Error normalization
// ----------------------------------------------------------------------

/**
 * Normalize an Axios error into a consistent, predictable shape.
 * @param {import('axios').AxiosError} error - The raw Axios error.
 * @returns {{message: string, status: number|null, code: string|null, details: object|null, isNetworkError: boolean}}
 *   The normalized error object.
 */
function normalizeError(error) {
  if (error.response) {
    const payload = error.response.data || {};
    return {
      message: payload.message || payload.detail || "An unexpected error occurred.",
      status: error.response.status,
      code: payload.error_code || null,
      details: payload.details || null,
      isNetworkError: false,
    };
  }

  if (error.request) {
    return {
      message: "Unable to reach the server. Please check your connection.",
      status: null,
      code: "network_error",
      details: null,
      isNetworkError: true,
    };
  }

  return {
    message: error.message || "An unexpected error occurred.",
    status: null,
    code: "client_error",
    details: null,
    isNetworkError: false,
  };
}

// ----------------------------------------------------------------------
// HTTP method helpers
// ----------------------------------------------------------------------

/**
 * Perform a GET request.
 * @param {string} url - The request URL, relative to the API base.
 * @param {object} [config] - Optional Axios request configuration.
 * @returns {Promise<any>} The response payload's `data` field.
 */
export async function get(url, config = {}) {
  const response = await apiClient.get(url, config);
  return response.data;
}

/**
 * Perform a POST request.
 * @param {string} url - The request URL, relative to the API base.
 * @param {object} [body] - The request payload.
 * @param {object} [config] - Optional Axios request configuration.
 * @returns {Promise<any>} The response payload's `data` field.
 */
export async function post(url, body = {}, config = {}) {
  const response = await apiClient.post(url, body, config);
  return response.data;
}

/**
 * Perform a PUT request.
 * @param {string} url - The request URL, relative to the API base.
 * @param {object} [body] - The request payload.
 * @param {object} [config] - Optional Axios request configuration.
 * @returns {Promise<any>} The response payload's `data` field.
 */
export async function put(url, body = {}, config = {}) {
  const response = await apiClient.put(url, body, config);
  return response.data;
}

/**
 * Perform a PATCH request.
 * @param {string} url - The request URL, relative to the API base.
 * @param {object} [body] - The request payload.
 * @param {object} [config] - Optional Axios request configuration.
 * @returns {Promise<any>} The response payload's `data` field.
 */
export async function patch(url, body = {}, config = {}) {
  const response = await apiClient.patch(url, body, config);
  return response.data;
}

/**
 * Perform a DELETE request.
 * @param {string} url - The request URL, relative to the API base.
 * @param {object} [config] - Optional Axios request configuration.
 * @returns {Promise<any>} The response payload's `data` field.
 */
export async function del(url, config = {}) {
  const response = await apiClient.delete(url, config);
  return response.data;
}

/**
 * Perform a file upload via POST with multipart/form-data.
 * @param {string} url - The request URL, relative to the API base.
 * @param {FormData} formData - The multipart form data to upload.
 * @param {object} [config] - Optional Axios request configuration.
 * @returns {Promise<any>} The response payload's `data` field.
 */
export async function upload(url, formData, config = {}) {
  const response = await apiClient.post(url, formData, {
    ...config,
    headers: {
      ...(config.headers || {}),
      "Content-Type": "multipart/form-data",
    },
  });
  return response.data;
}

// ----------------------------------------------------------------------
// Default export
// ----------------------------------------------------------------------

export default apiClient;