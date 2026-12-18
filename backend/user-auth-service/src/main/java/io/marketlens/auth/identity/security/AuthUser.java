package io.marketlens.auth.identity.security;

/** The authenticated caller, as in AUTH_CONTRACT section 5.2. {@code id} is the user UUID (the token's "sub"). */
public record AuthUser(String id, String email, String role) {
}
