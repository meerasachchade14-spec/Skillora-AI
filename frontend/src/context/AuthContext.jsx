import { createContext, useCallback, useEffect, useRef, useState } from 'react';
import authService from '../services/authService';
import { checkBackendHealth, clearStoredAuth, isBackendUnavailableError } from '../services/api';

export const AuthContext = createContext();

const parseStoredUser = (rawUser) => {
  if (!rawUser || rawUser === 'undefined' || rawUser === 'null') {
    return null;
  }
  try {
    return JSON.parse(rawUser);
  } catch {
    localStorage.removeItem('skillora_user');
    return null;
  }
};

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [backendStatus, setBackendStatus] = useState('checking');
  const reconnectTimerRef = useRef(null);

  const syncProfile = useCallback(async () => {
    const storedUser = parseStoredUser(localStorage.getItem('skillora_user'));
    const rawToken =
      localStorage.getItem('skillora_access_token') || localStorage.getItem('skillora_token');
    const token = rawToken && rawToken !== 'undefined' && rawToken !== 'null' ? rawToken : null;

    if (token) {
      try {
        const profileData = await authService.getProfile();
        setUser(profileData);
        localStorage.setItem('skillora_user', JSON.stringify(profileData));
        setBackendStatus('online');
      } catch (error) {
        console.error('Failed to fetch profile on init:', error);
        if (error.response?.status === 401 || error.response?.status === 403) {
          clearStoredAuth();
          setUser(null);
          setBackendStatus('online');
        } else if (isBackendUnavailableError(error)) {
          setBackendStatus(error.response?.status === 503 ? 'degraded' : 'offline');
          if (storedUser) {
            setUser(storedUser);
          }
        } else if (storedUser) {
          setUser(storedUser);
        }
      }
    } else {
      if (storedUser) {
        setUser(storedUser);
      }
      const health = await checkBackendHealth();
      setBackendStatus(health.ok ? 'online' : health.status);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      syncProfile();
    }, 0);
    return () => clearTimeout(timer);
  }, [syncProfile]);

  useEffect(() => {
    const handleAuthExpired = () => {
      setUser(null);
    };
    window.addEventListener('skillora:auth-expired', handleAuthExpired);
    return () => window.removeEventListener('skillora:auth-expired', handleAuthExpired);
  }, []);

  useEffect(() => {
    if (backendStatus !== 'offline' && backendStatus !== 'degraded') {
      if (reconnectTimerRef.current) {
        clearInterval(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      return undefined;
    }

    reconnectTimerRef.current = setInterval(async () => {
      const health = await checkBackendHealth();
      if (health.ok) {
        clearInterval(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
        await syncProfile();
      } else {
        setBackendStatus(health.status);
      }
    }, 5000);

    return () => {
      if (reconnectTimerRef.current) {
        clearInterval(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
    };
  }, [backendStatus, syncProfile]);

  const login = (userData) => {
    localStorage.setItem('skillora_user', JSON.stringify(userData));
    setUser(userData);
    setBackendStatus('online');
  };

  const updateUser = (userData) => {
    localStorage.setItem('skillora_user', JSON.stringify(userData));
    setUser(userData);
  };

  const logout = () => {
    localStorage.removeItem('skillora_user');
    localStorage.removeItem('skillora_token');
    localStorage.removeItem('skillora_access_token');
    localStorage.removeItem('skillora_refresh_token');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, login, logout, updateUser, loading, backendStatus }}>
      {children}
    </AuthContext.Provider>
  );
};
