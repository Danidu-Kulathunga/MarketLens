package io.marketlens.portfolio.common;

import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.UUID;
import javax.crypto.SecretKey;

/**
 * Helper to mint HS256 JWTs matching user-auth-service's JwtService for tests.
 */
public final class TestJwtHelper {

    public static final String TEST_SECRET = "test-only-secret-change-me-0123456789abcdef";
    public static final String TEST_ISSUER = "marketlens-auth";

    private TestJwtHelper() {}

    public static String bearerToken(UUID userId, String email, String role) {
        return "Bearer " + sign(userId, email, role, TEST_SECRET, TEST_ISSUER, Instant.now().plusSeconds(900));
    }

    public static String expiredBearerToken(UUID userId, String email, String role) {
        return "Bearer " + sign(userId, email, role, TEST_SECRET, TEST_ISSUER, Instant.now().minusSeconds(60));
    }

    public static String sign(
        UUID userId,
        String email,
        String role,
        String secret,
        String issuer,
        Instant expiration
    ) {
        SecretKey key = Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
        Instant now = Instant.now();
        return Jwts.builder()
            .issuer(issuer)
            .subject(userId.toString())
            .claim("email", email)
            .claim("role", role)
            .issuedAt(Date.from(now))
            .expiration(Date.from(expiration))
            .signWith(key)
            .compact();
    }
}
