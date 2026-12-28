/**
 * MarketLens Unified API Client
 * Connects frontend features to the Nginx API Gateway (/api/v1/...)
 * Preserves structured MarketLens error codes (ApiError), supports AbortSignal cancellation,
 * handles `{ success: false, error }` envelopes, and supports optional mock fallbacks.
 */

export interface ApiErrorDetail {
  field?: string | null;
  issue: string;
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

  constructor() {
    this.baseUrl = import.meta.env.VITE_API_URL || '/api/v1';
  }

  private getHeaders(): HeadersInit {
    const token = localStorage.getItem('marketlens_jwt_token');
    return {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };
  }

  private async request<T>(
    method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE',
    endpoint: string,
    body?: unknown,
    fallbackData?: T,
    options?: ApiRequestOptions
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
