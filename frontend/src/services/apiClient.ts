/**
 * MarketLens Unified API Client
 * Connects frontend features to the Nginx API Gateway (/api/v1/...)
 * Preserves structured MarketLens error codes (ApiError), supports AbortSignal cancellation,
 * handles `{ success: false, error }` envelopes, retries once on 401 TOKEN_EXPIRED via /auth/refresh,
 * notifies auth listeners on expired/forbidden responses, and supports optional mock fallbacks.
 */

export const ACCESS_TOKEN_STORAGE_KEY = 'marketlens_jwt_token';
export const REFRESH_TOKEN_STORAGE_KEY = 'marketlens_refresh_token';

const AUTH_ENDPOINTS_WITHOUT_REFRESH = new Set([
  '/auth/login',
  '/auth/register',
  '/auth/refresh',
  '/auth/logout',
]);

export interface ApiErrorDetail {
  field?: string | null;
  issue?: string;
  message?: string;
}

export interface ApiResponse<T> {
  status?: 'success' | 'error';
  success?: boolean;
  data?: T;
  error?: {
    code: string;
    message: string;
    details?: ApiErrorDetail[];
  } | null;
  meta?: {
    timestamp: string;
    version?: string;
    requestId?: string;
  };
}

export interface ApiRequestOptions {
  signal?: AbortSignal;
}

export interface AuthEventHandlers {
  onSessionExpired?: () => void;
  onForbidden?: (message: string) => void;
  onTokensRefreshed?: (accessToken: string, refreshToken: string) => void;
}

export class ApiError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly details: ApiErrorDetail[];

  constructor(
    status: number,
    code: string,
    message: string,
    details: ApiErrorDetail[] = []
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getStoredAccessToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_STORAGE_KEY);
}

export function getStoredRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
}

export function storeTokens(accessToken: string, refreshToken?: string): void {
  localStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, accessToken);
  if (refreshToken) {
    localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, refreshToken);
  }
}

export function clearStoredTokens(): void {
  localStorage.removeItem(ACCESS_TOKEN_STORAGE_KEY);
  localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
}

function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    (error as { name?: string }).name === 'AbortError'
  );
}

class ApiClient {
  private baseUrl: string;
  private authHandlers: AuthEventHandlers = {};
  private refreshPromise: Promise<boolean> | null = null;

  constructor() {
    this.baseUrl = import.meta.env.VITE_API_URL || '/api/v1';
  }

  registerAuthHandlers(handlers: AuthEventHandlers): void {
    this.authHandlers = handlers;
  }

  private getHeaders(): HeadersInit {
    const token = getStoredAccessToken();
    return {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };
  }

  private shouldAttemptRefresh(endpoint: string, status: number, code: string): boolean {
    if (status !== 401 || code !== 'TOKEN_EXPIRED') {
      return false;
    }
    const cleanPath = endpoint.split('?')[0];
    return !AUTH_ENDPOINTS_WITHOUT_REFRESH.has(cleanPath);
  }

  private async tryRefreshToken(): Promise<boolean> {
    if (this.refreshPromise) {
      return this.refreshPromise;
    }

    const refreshToken = getStoredRefreshToken();
    if (!refreshToken) {
      return false;
    }

    this.refreshPromise = (async () => {
      try {
        const response = await fetch(`${this.baseUrl}/auth/refresh`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Accept: 'application/json',
          },
          body: JSON.stringify({ refreshToken }),
        });

        if (!response.ok) {
          return false;
        }

        const json = (await response.json()) as ApiResponse<{
          accessToken?: string;
          refreshToken?: string;
        }>;
        const nextAccess = json?.data?.accessToken;
        const nextRefresh = json?.data?.refreshToken;

        if (!nextAccess || !nextRefresh) {
          return false;
        }

        storeTokens(nextAccess, nextRefresh);
        this.authHandlers.onTokensRefreshed?.(nextAccess, nextRefresh);
        return true;
      } catch {
        return false;
      } finally {
        this.refreshPromise = null;
      }
    })();

    return this.refreshPromise;
  }

  private async request<T>(
    method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE',
    endpoint: string,
    body?: unknown,
    fallbackData?: T,
    options?: ApiRequestOptions,
    hasRetried = false
  ): Promise<T> {
    try {
      const response = await fetch(`${this.baseUrl}${endpoint}`, {
        method,
        headers: this.getHeaders(),
        ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
        ...(options?.signal ? { signal: options.signal } : {}),
      });

      let json: ApiResponse<T> | null = null;
      try {
        json = (await response.json()) as ApiResponse<T>;
      } catch {
        json = null;
      }

      if (!response.ok) {
        const code = json?.error?.code || `HTTP_${response.status}`;
        const message =
          json?.error?.message || `Request failed with status ${response.status}.`;
        const details = json?.error?.details || [];

        if (!hasRetried && this.shouldAttemptRefresh(endpoint, response.status, code)) {
          const refreshed = await this.tryRefreshToken();
          if (refreshed) {
            return this.request<T>(method, endpoint, body, fallbackData, options, true);
          }
          clearStoredTokens();
          this.authHandlers.onSessionExpired?.();
        } else if (response.status === 401 && code === 'TOKEN_EXPIRED') {
          clearStoredTokens();
          this.authHandlers.onSessionExpired?.();
        } else if (response.status === 403 && code === 'FORBIDDEN') {
          this.authHandlers.onForbidden?.(message);
        }

        throw new ApiError(response.status, code, message, details);
      }

      if (json && json.success === false) {
        const code = json.error?.code || 'API_ERROR';
        const message = json.error?.message || 'The API request failed.';
        const details = json.error?.details || [];
        throw new ApiError(response.status, code, message, details);
      }

      if (json && json.data !== undefined) {
        return json.data;
      }
      return json as unknown as T;
    } catch (error) {
      if (isAbortError(error)) {
        throw error;
      }
      if (fallbackData !== undefined) {
        return fallbackData;
      }
      if (error instanceof ApiError) {
        throw error;
      }
      throw new ApiError(
        0,
        'NETWORK_ERROR',
        'Unable to reach the MarketLens server. Check your connection and try again.'
      );
    }
  }

  async get<T>(
    endpoint: string,
    fallbackData?: T,
    options?: ApiRequestOptions
  ): Promise<T> {
    return this.request<T>('GET', endpoint, undefined, fallbackData, options);
  }

  async post<T>(
    endpoint: string,
    body?: unknown,
    fallbackData?: T,
    options?: ApiRequestOptions
  ): Promise<T> {
    return this.request<T>('POST', endpoint, body, fallbackData, options);
  }

  async put<T>(
    endpoint: string,
    body?: unknown,
    fallbackData?: T,
    options?: ApiRequestOptions
  ): Promise<T> {
    return this.request<T>('PUT', endpoint, body, fallbackData, options);
  }

  async patch<T>(
    endpoint: string,
    body?: unknown,
    fallbackData?: T,
    options?: ApiRequestOptions
  ): Promise<T> {
    return this.request<T>('PATCH', endpoint, body, fallbackData, options);
  }

  async delete<T>(
    endpoint: string,
    fallbackData?: T,
    options?: ApiRequestOptions
  ): Promise<T> {
    return this.request<T>('DELETE', endpoint, undefined, fallbackData, options);
  }
}

export const apiClient = new ApiClient();
