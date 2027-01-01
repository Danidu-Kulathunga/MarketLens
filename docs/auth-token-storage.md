# Frontend Token Storage Approach & Security Trade-offs (M5-05)

## 1. Current Approach (Sprint 1)

Aligned with `docs/api/AUTH_CONTRACT.md` (§3.2–3.3):
- **Access Token (JWT, HS256, 15 min TTL):** Stored under `marketlens_jwt_token` and attached to every protected request via `Authorization: Bearer <accessToken>` by `frontend/src/services/apiClient.ts`.
- **Refresh Token (opaque string, 7 day TTL, rotated on use):** Stored under `marketlens_refresh_token` and sent **only** to `POST /api/v1/auth/refresh` on `401 TOKEN_EXPIRED`.
- **Logout / Expired Session:** Both tokens and `marketlens_auth_user` are cleared immediately on logout or failed refresh, then the user is redirected to `/login` or `/session-expired`.

## 2. Security Trade-offs

| Storage Strategy | XSS Risk | CSRF Risk | Survives Reload | Notes |
| --- | --- | --- | --- | --- |
| **`localStorage`** *(current)* | Higher — readable by injected JS | Low (not auto-sent by browsers) | Yes | Simple for Sprint 1 SPA / dev prototype |
| **`sessionStorage`** | Higher — readable by JS | Low | Current tab only | Shorter exposure, lost across new tabs |
| **In-memory access token + `HttpOnly; Secure; SameSite` refresh cookie** | Lowest — refresh token unreachable by JS | Low–Medium (mitigated via `SameSite` + CSRF token) | Yes (silent refresh) | **Recommended production target (Sprint 2+)** |

## 3. Mitigations Applied Now
1. Short access-token TTL (15 minutes) limits impact of token leakage.
2. Refresh token rotation and server-side revocation on `/auth/logout`.
3. No passwords or signing secrets are ever stored in browser storage or logged.
4. UI route hiding is UX only — backend services enforce JWT signature, `exp`, `iss`, and RBAC rules.
5. React escapes rendered output by default; avoid `dangerouslySetInnerHTML`.
