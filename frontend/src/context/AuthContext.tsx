import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { User, UserRole } from '@/types';
import { MOCK_USERS } from '@/data/mock/users';
import {
  apiClient,
  clearStoredTokens,
  getStoredAccessToken,
  storeTokens,
} from '@/services/apiClient';
import {
  authService,
  mapAuthErrorMessage,
  mapAuthUserToUser,
  RegisterRequest,
} from '@/services/authService';

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  login: (email?: string, password?: string, role?: UserRole) => Promise<boolean>;
  register: (payload: RegisterRequest) => Promise<boolean>;
  logout: () => Promise<void>;
  switchRole: (role: UserRole) => void;
  sessionExpired: boolean;
  setSessionExpired: (expired: boolean) => void;
  authLoading: boolean;
  authError: string | null;
  clearAuthError: () => void;
  forbiddenMessage: string | null;
  clearForbidden: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const AUTH_STORAGE_KEY = 'marketlens_auth_user';

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(() => {
    const saved = localStorage.getItem(AUTH_STORAGE_KEY);
    if (!saved) return null;
    try {
      return JSON.parse(saved) as User;
    } catch {
      localStorage.removeItem(AUTH_STORAGE_KEY);
      return null;
    }
  });

  const [sessionExpired, setSessionExpired] = useState(false);
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [forbiddenMessage, setForbiddenMessage] = useState<string | null>(null);

  const clearSessionState = useCallback(() => {
    setUser(null);
    setAuthError(null);
    setForbiddenMessage(null);
    localStorage.removeItem(AUTH_STORAGE_KEY);
    clearStoredTokens();
  }, []);

  useEffect(() => {
    if (user) {
      localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(user));
    } else {
      localStorage.removeItem(AUTH_STORAGE_KEY);
    }
  }, [user]);

  useEffect(() => {
    apiClient.registerAuthHandlers({
      onSessionExpired: () => {
        clearSessionState();
        setSessionExpired(true);
      },
      onForbidden: (message: string) => {
        setForbiddenMessage(message);
      },
    });
  }, [clearSessionState]);

  const login = useCallback(
    async (email?: string, password?: string, targetRole?: UserRole): Promise<boolean> => {
      setAuthError(null);
      setForbiddenMessage(null);

      // Explicit demo quick-login path (only when no credentials are supplied)
      if (targetRole && !email && !password) {
        const demoUser = MOCK_USERS.find((u) => u.role === targetRole);
        if (!demoUser) {
          setAuthError('Demo account not found.');
          return false;
        }
        clearStoredTokens();
        setUser(demoUser);
        setSessionExpired(false);
        return true;
      }

      if (!email || !password) {
        setAuthError('Email and password are required.');
        return false;
      }

      setAuthLoading(true);
      try {
        const payload = await authService.login(email, password);
        storeTokens(payload.accessToken, payload.refreshToken);
        setUser(mapAuthUserToUser(payload.user));
        setSessionExpired(false);
        return true;
      } catch (error) {
        setAuthError(mapAuthErrorMessage(error));
        return false;
      } finally {
        setAuthLoading(false);
      }
    },
    []
  );

  const register = useCallback(async (payload: RegisterRequest): Promise<boolean> => {
    setAuthError(null);
    setForbiddenMessage(null);
    setAuthLoading(true);
    try {
      const response = await authService.register(payload);
      storeTokens(response.accessToken, response.refreshToken);
      setUser(mapAuthUserToUser(response.user));
      setSessionExpired(false);
      return true;
    } catch (error) {
      setAuthError(mapAuthErrorMessage(error));
      return false;
    } finally {
      setAuthLoading(false);
    }
  }, []);

  const logout = useCallback(async (): Promise<void> => {
    const hadToken = Boolean(getStoredAccessToken());
    if (hadToken) {
      try {
        await authService.logout();
      } catch {
        // Best-effort revocation; always clear local session state
      }
    }
    clearSessionState();
    setSessionExpired(false);
  }, [clearSessionState]);

  const switchRole = useCallback((role: UserRole) => {
    const target = MOCK_USERS.find((u) => u.role === role);
    if (target) {
      setUser(target);
      setForbiddenMessage(null);
    }
  }, []);

  const clearAuthError = useCallback(() => setAuthError(null), []);
  const clearForbidden = useCallback(() => setForbiddenMessage(null), []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: !!user && !sessionExpired,
        login,
        register,
        logout,
        switchRole,
        sessionExpired,
        setSessionExpired,
        authLoading,
        authError,
        clearAuthError,
        forbiddenMessage,
        clearForbidden,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
