import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '@/context/AuthContext';
import { LoginPage } from '@/features/auth/LoginPage';
import { RegisterPage } from '@/features/auth/RegisterPage';
import { ProtectedRoute, RoleGuard } from '@/routes/AppRoutes';
import {
  apiClient,
  ACCESS_TOKEN_STORAGE_KEY,
  REFRESH_TOKEN_STORAGE_KEY,
} from '@/services/apiClient';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('M5-05 Authentication Flows', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('shows accessible validation errors on invalid login input', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/email/i), 'not-an-email');
    await user.click(screen.getByRole('button', { name: /sign in$/i }));

    expect(screen.getByText(/enter a valid email address/i)).toBeInTheDocument();
    expect(screen.getByText(/password is required/i)).toBeInTheDocument();
  });

  it('displays backend INVALID_CREDENTIALS error cleanly', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      jsonResponse(
        {
          status: 'error',
          error: {
            code: 'INVALID_CREDENTIALS',
            message: 'Wrong credentials',
          },
        },
        401
      )
    );

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/email/i), 'alex@marketlens.io');
    await user.type(screen.getByLabelText(/^password$/i), 'WrongPass1');
    await user.click(screen.getByRole('button', { name: /sign in$/i }));

    expect(await screen.findByText(/invalid email or password/i)).toBeInTheDocument();
  });

  it('validates registration password strength and matching confirmation', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/register']}>
        <AuthProvider>
          <RegisterPage />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/first name/i), 'Alex');
    await user.type(screen.getByLabelText(/last name/i), 'Silva');
    await user.type(screen.getByLabelText(/email/i), 'alex@marketlens.io');
    await user.type(screen.getByLabelText(/^password$/i), 'weakpass');
    await user.type(screen.getByLabelText(/confirm password/i), 'mismatch');
    await user.click(screen.getByRole('button', { name: /create account/i }));

    expect(screen.getByText(/uppercase letter/i)).toBeInTheDocument();
    expect(screen.getByText(/passwords do not match/i)).toBeInTheDocument();
  });

  it('redirects unauthenticated users from protected routes to /login', () => {
    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<div>Login Screen</div>} />
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <div>Secret Dashboard</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(screen.getByText('Login Screen')).toBeInTheDocument();
  });

  it('shows Forbidden state when user role is not allowed', () => {
    localStorage.setItem(
      'marketlens_auth_user',
      JSON.stringify({
        id: '1',
        name: 'Alex Silva',
        email: 'alex@marketlens.io',
        role: 'ROLE_ANALYST',
        roleLabel: 'Market Analyst',
        initials: 'AS',
        title: 'Analyst',
        status: 'Active',
        apiAccess: true,
        createdAt: '2026-11-01T00:00:00Z',
      })
    );

    render(
      <MemoryRouter initialEntries={['/admin/users']}>
        <AuthProvider>
          <RoleGuard allowedRoles={['ROLE_ADMIN']}>
            <div>Admin Users</div>
          </RoleGuard>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(screen.getByText(/access forbidden/i)).toBeInTheDocument();
  });

  it('attaches Bearer token, refreshes once on TOKEN_EXPIRED, and handles FORBIDDEN', async () => {
    localStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, 'expired-access');
    localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, 'valid-refresh');

    const onForbidden = vi.fn();
    apiClient.registerAuthHandlers({ onForbidden });

    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        jsonResponse({ error: { code: 'TOKEN_EXPIRED', message: 'Expired' } }, 401)
      )
      .mockResolvedValueOnce(
        jsonResponse({
          status: 'success',
          data: { accessToken: 'fresh-access', refreshToken: 'fresh-refresh' },
        })
      )
      .mockResolvedValueOnce(jsonResponse({ status: 'success', data: { ok: true } }))
      .mockResolvedValueOnce(
        jsonResponse({ error: { code: 'FORBIDDEN', message: 'No access' } }, 403)
      );

    const result = await apiClient.get<{ ok: boolean }>('/auth/me');
    expect(result).toEqual({ ok: true });
    expect(localStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBe('fresh-access');
    expect(fetchSpy).toHaveBeenCalledTimes(3);

    await expect(apiClient.get('/admin/users')).rejects.toThrow('No access');
    await waitFor(() => expect(onForbidden).toHaveBeenCalledWith('No access'));
  });
});
