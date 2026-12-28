package io.marketlens.portfolio.common.security;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.ExpiredJwtException;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import io.marketlens.portfolio.common.exception.ApiException;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import javax.crypto.SecretKey;

/**
 * Validates HS256 Bearer access tokens locally per AUTH_CONTRACT.md section 3.4
 * without per-request calls to user-auth-service.
 */
public class JwtTokenVerifier {

    private final SecretKey signingKey;
    private final String expectedIssuer;

    public JwtTokenVerifier(AuthProperties authProperties) {
        String secret = authProperties.getJwtSecret();
        if (secret == null || secret.getBytes(StandardCharsets.UTF_8).length < 32) {
            throw new IllegalStateException("JWT secret (JWT_SECRET) must be at least 32 bytes long");
        }
        this.signingKey = Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
        this.expectedIssuer = authProperties.getJwtIssuer();
    }

    public AuthUser verify(String token) {
        if (token == null || token.isBlank()) {
            throw ApiException.unauthorized("UNAUTHENTICATED", "Access token is missing.");
        }
        try {
            Claims claims = Jwts.parser()
                .verifyWith(signingKey)
                .requireIssuer(expectedIssuer)
                .build()
                .parseSignedClaims(token)
                .getPayload();

            String sub = claims.getSubject();
            String role = claims.get("role", String.class);
            if (sub == null || claims.getExpiration() == null || role == null || !AuthUser.VALID_ROLES.contains(role)) {
                throw ApiException.unauthorized("UNAUTHENTICATED", "Invalid token claims.");
            }
            // Validate canonical UUID subject
            UUID.fromString(sub);
            String email = claims.get("email", String.class);
            return new AuthUser(sub, email == null ? "" : email, role);
        } catch (ExpiredJwtException ex) {
            throw ApiException.unauthorized("TOKEN_EXPIRED", "Access token has expired.");
        } catch (JwtException | IllegalArgumentException ex) {
            throw ApiException.unauthorized("UNAUTHENTICATED", "Invalid token.");
        }
    }
}
