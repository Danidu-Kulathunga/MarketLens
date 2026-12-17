# Token invalidation strategy (M5-03)

Follows AUTH_CONTRACT section 3.

| Token | Lifetime | Stored | Invalidated by |
|---|---|---|---|
| Access token (JWT, HS256) | 15 minutes (`JWT_ACCESS_TTL_SECONDS`, default 900) | not stored (stateless, validated locally with `JWT_SECRET`) | expiry only |
| Refresh token (opaque, 256 random bits) | 7 days (`JWT_REFRESH_TTL_SECONDS`, default 604800) | only its SHA-256 hash, table `refresh_tokens` | logout, rotation, expiry |

- **Logout** (`POST /api/v1/auth/logout`, needs a valid access token): revokes the refresh token sent in the body, or every active
  refresh token of the user when no body is sent. After logout no new access token can be obtained.
- **The access token already issued stays valid until it expires** (at most 15 minutes). This is the accepted trade-off of
  stateless validation: other services never call the auth service per request.
- **Rotation**: every `POST /refresh` revokes the presented refresh token and returns a new pair. A revoked, expired or unknown
  refresh token is answered with `UNAUTHENTICATED`.
- **Deactivated accounts**: cannot log in or refresh (`FORBIDDEN`). A token issued before deactivation works until it expires.
- Expired rows in `refresh_tokens` can be deleted by a scheduled clean-up (future work).
