/**
 * MarketLens Unified API Client
 * Connects frontend features to the Nginx API Gateway (/api/v1/...)
 * Supports optional fallback data for legacy mock-backed callers, AbortSignal cancellation,
 * and typed error parsing for backend `{ success: false, error: { code, message } }` envelopes.
 */

export interface ApiResponse<T> {
  status?: 'success' | 'error';
  success?: boolean;
  data?: T;
  error?: {
    code: string;
    message: string;
    details?: unknown;
  } | null;
  meta?: {
    timestamp: string;
    version?: string;
  };
}

export interface ApiRequestOptions {
  signal?: AbortSignal;
}

export class ApiError extends Error {
  public readonly status: number;
  public readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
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

  private async parseResponse<T>(response: Response): Promise<T> {
    let json: ApiResponse<T> | null = null;
    try {
      json = (await response.json()) as ApiResponse<T>;
    } catch {
      json = null;
    }

    if (!response.ok) {
      const code = json?.error?.code || 'HTTP_ERROR';
      const message =
        json?.error?.message || `HTTP error! status: ${response.status}`;
      throw new ApiError(response.status, code, message);
    }

    if (json && json.success === false) {
      const code = json.error?.code || 'API_ERROR';
      const message = json.error?.message || 'The API request failed.';
      throw new ApiError(response.status, code, message);
    }

    if (json && json.data !== undefined) {
      return json.data;
    }

    return json as unknown as T;
  }

  async get<T>(
    endpoint: string,
    fallbackData?: T,
    options?: ApiRequestOptions
  ): Promise<T> {
    try {
      const response = await fetch(`${this.baseUrl}${endpoint}`, {
        method: 'GET',
        headers: this.getHeaders(),
        signal: options?.signal,
      });

      return await this.parseResponse<T>(response);
    } catch (error) {
      if (isAbortError(error)) {
        throw error;
      }
      if (fallbackData !== undefined) {
        return fallbackData;
      }
      throw error;
    }
  }

  async post<T>(
    endpoint: string,
    body: unknown,
    fallbackData?: T,
    options?: ApiRequestOptions
  ): Promise<T> {
    try {
      const response = await fetch(`${this.baseUrl}${endpoint}`, {
        method: 'POST',
        headers: this.getHeaders(),
        body: JSON.stringify(body),
        signal: options?.signal,
      });

      return await this.parseResponse<T>(response);
    } catch (error) {
      if (isAbortError(error)) {
        throw error;
      }
      if (fallbackData !== undefined) {
        return fallbackData;
      }
      throw error;
    }
  }
}

export const apiClient = new ApiClient();
