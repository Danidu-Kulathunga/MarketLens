# Using the auth service from other modules (M5-04)

The token validation filter is live in the auth service. This page is for Members 1-4.

## What is public, what needs a token (auth service)

| Endpoint | Rule |
|---|---|
| `GET /health`, `GET /actuator/health` | public |
| `POST /api/v1/auth/register`, `/login`, `/refresh` | public (`/refresh` takes the refresh token in the body) |
| `POST /api/v1/auth/logout`, `GET /api/v1/auth/me` | any valid access token |
| `/api/v1/admin/**` | `ROLE_ADMIN` |
| `/api/v1/api-keys/**` | `ROLE_ANALYST`, `ROLE_ADMIN` |
| anything else in the auth service | any valid access token |

The role rules of your own endpoint groups (portfolio, market, news, pipeline, ai) are applied in your service,
with the table in AUTH_CONTRACT section 1.1.

## Errors (same envelope everywhere)

| Situation | HTTP | `error.code` |
|---|---|---|
| no token, malformed token, bad signature, wrong issuer, unknown role | 401 | `UNAUTHENTICATED` |
| token expired | 401 | `TOKEN_EXPIRED` (the frontend calls `/refresh` once and retries) |
| valid token, role or ownership not allowed | 403 | `FORBIDDEN` |

## Getting the current user (one way per language)

- **Java:** `public X handler(@AuthenticatedUser AuthUser user) { ... user.id() ... }` (`AuthUser` = id, email, role).
- **Python (FastAPI):** `user: AuthUser = Depends(require_roles("ROLE_ANALYST"))`, copied from AUTH_CONTRACT section 5.1
  (`app/auth.py` + the exception handler). `user.id` is the token's `sub`.
- Always filter by that id. Never trust a `userId` from the body or the query string.

## Removing your temporary stub

1. Put the real `get_current_user` and `require_roles` from AUTH_CONTRACT 5.1 in `<service>/app/auth.py` (replace the stub).
2. Add `JWT_SECRET` to your service in `docker-compose.yml`, **the same value as the auth service**:
   `- JWT_SECRET=${JWT_SECRET:-dev-only-secret-change-me-0123456789abcdef}`
3. Remove `AUTH_STUB_ENABLED` and the `X-Debug-*` headers from your tests, and send
   `Authorization: Bearer <accessToken>` instead (get one from `POST /api/v1/auth/login`).
4. Keep `user_id` columns as UUID/string. Existing stub ids such as `00000000-0000-0000-0000-000000000001`
   are not real users, so seed or register real users for your tests.

## Good to know

- Access tokens last 15 minutes and are validated locally (signature, `exp`, issuer `marketlens-auth`, role). Logout revokes
  the refresh token only, so an access token already issued works until it expires.
- A deactivated user cannot log in or refresh; an access token issued before deactivation works until it expires.
