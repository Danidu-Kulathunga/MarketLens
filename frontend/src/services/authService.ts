import { User, UserRole } from '@/types';
import { apiClient, ApiError, getStoredRefreshToken } from './apiClient';

export interface AuthUserSummary {
  id: string;
  email: string;
  fullName: string;
  role: UserRole;
}

export interface AuthTokenPayload {
  accessToken: string;
  refreshToken: string;
  tokenType: string;
  expiresIn: number;
  user: AuthUserSummary;
}

export interface RegisterRequest {
  firstName: string;
  lastName: string;
  email: string;
  password: string;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const ROLE_LABELS: Record<UserRole, { roleLabel: string; title: string }> = {
  ROLE_ANALYST: { roleLabel: 'Market Analyst', title: 'Equity Research Analyst' },
  ROLE_DATA_MANAGER: { roleLabel: 'Data Manager', title: 'Data Operations Manager' },
  ROLE_ADMIN: { roleLabel: 'Administrator', title: 'System Administrator' },
};

export function getDefaultRouteForRole(role?: UserRole): string {
  switch (role) {
    case 'ROLE_ANALYST':
      return '/dashboard';
    case 'ROLE_DATA_MANAGER':
      return '/data-management';
    case 'ROLE_ADMIN':
      return '/admin/users';
    default:
      return '/dashboard';
  }
}

export function mapAuthUserToUser(summary: AuthUserSummary): User {
  const parts = summary.fullName.trim().split(/\s+/).filter(Boolean);
  const initials =
    parts.length >= 2
      ? `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
      : (parts[0]?.slice(0, 2) || 'ML').toUpperCase();
  const meta = ROLE_LABELS[summary.role] || ROLE_LABELS.ROLE_ANALYST;

  return {
    id: summary.id,
    name: summary.fullName,
    email: summary.email,
    role: summary.role,
    roleLabel: meta.roleLabel,
    initials,
    title: meta.title,
    status: 'Active',
    apiAccess: summary.role === 'ROLE_ANALYST' || summary.role === 'ROLE_ADMIN',
    createdAt: new Date().toISOString(),
  };
}

export function validateEmail(email: string): string | null {
  const trimmed = email.trim();
  if (!trimmed) return 'Email is required.';
  if (!EMAIL_PATTERN.test(trimmed)) return 'Enter a valid email address.';
  return null;
}

export function validatePasswordRequired(password: string): string | null {
  if (!password) return 'Password is required.';
  return null;
}

export function validatePasswordStrength(password: string): string | null {
  if (!password) return 'Password is required.';
  if (password.length < 8 || password.length > 72) {
    return 'Password must be between 8 and 72 characters.';
  }
  if (!/[A-Z]/.test(password)) {
    return 'Password must include at least one uppercase letter.';
  }
  if (!/[a-z]/.test(password)) {
    return 'Password must include at least one lowercase letter.';
  }
  if (!/\d/.test(password)) {
    return 'Password must include at least one digit.';
  }
  return null;
}

export function mapAuthErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.code) {
      case 'INVALID_CREDENTIALS':
        return 'Invalid email or password.';
      case 'EMAIL_ALREADY_EXISTS':
        return 'An account with this email is already registered.';
      case 'FORBIDDEN':
        return error.message || 'You do not have permission to perform this action.';
      case 'TOKEN_EXPIRED':
        return 'Your session has expired. Please sign in again.';
      case 'UNAUTHENTICATED':
        return 'Please sign in to continue.';
      case 'VALIDATION_ERROR':
        return error.message || 'Please check the highlighted fields and try again.';
      case 'NETWORK_ERROR':
        return 'Unable to reach the authentication server. Please try again.';
      default:
        return error.message || 'Authentication failed. Please try again.';
    }
  }
  return 'Authentication failed. Please try again.';
}

export const authService = {
  login(email: string, password: string): Promise<AuthTokenPayload> {
    return apiClient.post<AuthTokenPayload>('/auth/login', {
      email: email.trim(),
      password,
    });
  },

  register(payload: RegisterRequest): Promise<AuthTokenPayload> {
    return apiClient.post<AuthTokenPayload>('/auth/register', {
      firstName: payload.firstName.trim(),
      lastName: payload.lastName.trim(),
      email: payload.email.trim(),
      password: payload.password,
    });
  },

  logout(): Promise<{ message: string }> {
    const refreshToken = getStoredRefreshToken();
    return apiClient.post<{ message: string }>(
      '/auth/logout',
      refreshToken ? { refreshToken } : {}
    );
  },

  me(): Promise<{ user: AuthUserSummary }> {
    return apiClient.get<{ user: AuthUserSummary }>('/auth/me');
  },
};
