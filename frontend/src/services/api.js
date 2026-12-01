import axios from 'axios';

const API_BASE_URL = 'http://127.0.0.1:8000/api';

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

const clearStoredAuth = () => {
  localStorage.removeItem('skillora_access_token');
  localStorage.removeItem('skillora_refresh_token');
  localStorage.removeItem('skillora_token');
  localStorage.removeItem('skillora_user');
};

const api = axios.create({
  baseURL: API_BASE_URL,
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
              .post(`${API_BASE_URL}/auth/refresh-token/`, { refresh })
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
          clearStoredAuth();
        }
      } else {
        clearStoredAuth();
      }
    }
    return Promise.reject(error);
  }
);

export default api;
