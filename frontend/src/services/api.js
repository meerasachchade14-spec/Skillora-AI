import axios from 'axios';

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api'
).replace(/\/+$/, '');

const PUBLIC_AUTH_ENDPOINTS = [
  '/auth/login/',
  '/auth/register/',
  '/auth/verify-otp/',
  '/auth/send-otp/',
  '/auth/forgot-password/',
  '/auth/verify-reset-otp/',
  '/auth/reset-password/',
  '/auth/refresh-token/',
  '/auth/google/',
  '/auth/github/',
  '/health/',
];

const isPublicAuthRequest = (url = '') => {
  const normalized = String(url).split('?')[0];
  return PUBLIC_AUTH_ENDPOINTS.some((endpoint) => normalized.includes(endpoint));
};

const getStoredAccessToken = () => {
  const access = localStorage.getItem('skillora_access_token');
  const legacy = localStorage.getItem('skillora_token');
  const candidate = access || legacy;
  if (!candidate || candidate === 'undefined' || candidate === 'null') {
    return null;
  }
  return candidate;
};

export const clearStoredAuth = () => {
  localStorage.removeItem('skillora_access_token');
  localStorage.removeItem('skillora_refresh_token');
  localStorage.removeItem('skillora_token');
  localStorage.removeItem('skillora_user');
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event('skillora:auth-expired'));
  }
};

export const isBackendUnavailableError = (error) => {
  if (!error) return false;
  if (!error.response) return true;
  return error.response.status === 503;
};

export const getApiErrorMessage = (error, fallback = 'An unexpected error occurred.') => {
  if (!error?.response) {
    if (error?.code === 'ECONNABORTED') {
      return 'Backend server request timed out. Please try again.';
    }
    return 'Cannot connect to the backend server. Make sure it is running.';
  }

  const data = error.response.data;
  if (data && typeof data === 'object') {
    return (
      data.error ||
      data.detail ||
      data.message ||
      data.confirm_password?.[0] ||
      data.email?.[0] ||
      data.password?.[0] ||
      data.name?.[0] ||
      data.non_field_errors?.[0] ||
      fallback
    );
  }

  if (error.response.status === 503) {
    return 'Database service is temporarily unavailable. Please ensure MongoDB is running and try again.';
  }

  return fallback;
};

export const checkBackendHealth = async () => {
  try {
    const resp = await axios.get(`${API_BASE_URL}/health/`, { timeout: 4000 });
    if (resp.status === 200 && resp.data?.status === 'ok') {
      return { ok: true, status: 'ok', message: 'Connected' };
    }
    return {
      ok: false,
      status: 'degraded',
      message: resp.data?.error || 'Database service is temporarily unavailable.',
    };
  } catch (err) {
    if (err.response?.status === 503) {
      return {
        ok: false,
        status: 'degraded',
        message:
          err.response.data?.error ||
          'Database service is temporarily unavailable. Please ensure MongoDB is running.',
      };
    }
    return {
      ok: false,
      status: 'offline',
      message: 'Cannot connect to the backend server. Make sure it is running.',
    };
  }
};

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
});

// Request interceptor: attach valid access token ONLY on non-public endpoints
api.interceptors.request.use((config) => {
  if (isPublicAuthRequest(config.url)) {
    if (config.headers) {
      delete config.headers.Authorization;
      delete config.headers.authorization;
    }
    return config;
  }

  const token = getStoredAccessToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  } else if (config.headers) {
    delete config.headers.Authorization;
    delete config.headers.authorization;
  }
  return config;
});

let refreshPromise = null;

// Response interceptor: handle 401 on protected endpoints via refresh token
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    if (
      error.response &&
      error.response.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !isPublicAuthRequest(originalRequest.url)
    ) {
      originalRequest._retry = true;
      const refresh = localStorage.getItem('skillora_refresh_token');
      if (refresh && refresh !== 'undefined' && refresh !== 'null') {
        try {
          if (!refreshPromise) {
            refreshPromise = axios
              .post(`${API_BASE_URL}/auth/refresh-token/`, { refresh }, { timeout: 15000 })
              .finally(() => {
                refreshPromise = null;
              });
          }
          const resp = await refreshPromise;
          const { access_token, refresh_token } = resp.data || {};
          if (!access_token) {
            throw new Error('No access token returned from refresh endpoint.');
          }
          localStorage.setItem('skillora_access_token', access_token);
          localStorage.setItem('skillora_token', access_token);
          if (refresh_token) {
            localStorage.setItem('skillora_refresh_token', refresh_token);
          }
          originalRequest.headers = originalRequest.headers || {};
          originalRequest.headers.Authorization = `Bearer ${access_token}`;
          return api(originalRequest);
        } catch (refreshError) {
          // Only clear stored session when the backend explicitly rejects the refresh token.
          // Preserve tokens across temporary backend/database outages so reconnects succeed.
          const refreshStatus = refreshError?.response?.status;
          if (refreshStatus && [400, 401, 403].includes(refreshStatus)) {
            clearStoredAuth();
          }
        }
      } else {
        clearStoredAuth();
      }
    }
    return Promise.reject(error);
  }
);

export default api;
