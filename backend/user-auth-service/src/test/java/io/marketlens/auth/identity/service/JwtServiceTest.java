package io.marketlens.auth.identity.service;

import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import io.marketlens.auth.identity.config.JwtProperties;
import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.exception.TokenExpiredException;
import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class JwtServiceTest {

    private static final String SECRET = "test-secret-test-secret-test-secret-123";

    private JwtService service(String secret, long accessTtl) {
        return new JwtService(new JwtProperties(secret, accessTtl, 604800));
    }

    private String rawToken(String issuer, String role) {
        return Jwts.builder()
                .issuer(issuer)
                .subject(UUID.randomUUID().toString())
                .claim("role", role)
                .expiration(Date.from(Instant.now().plusSeconds(60)))
                .signWith(Keys.hmacShaKeyFor(SECRET.getBytes(StandardCharsets.UTF_8)))
                .compact();
    }

    @Test
    void tokenContainsContractClaims() {
        JwtService jwt = service(SECRET, 900);
        UUID id = UUID.randomUUID();

        TokenClaims claims = jwt.parse(jwt.generateAccessToken(id, "a@example.com", "ROLE_ANALYST"));

        assertEquals(id, claims.userId());
        assertEquals("a@example.com", claims.email());
        assertEquals("ROLE_ANALYST", claims.role());
        assertTrue(claims.expiresAt().isAfter(Instant.now()));
        assertEquals(900, jwt.getAccessTtlSeconds());
        assertEquals(604800, jwt.getRefreshTtlSeconds());
    }

    @Test
    void expiredTokenIsRejectedWithTokenExpired() {
        JwtService jwt = service(SECRET, -60);   // already expired when issued
        String token = jwt.generateAccessToken(UUID.randomUUID(), "a@example.com", "ROLE_ANALYST");

        assertThrows(TokenExpiredException.class, () -> jwt.parse(token));
    }

    @Test
    void tokenSignedWithAnotherSecretIsRejected() {
        String token = service("another-secret-another-secret-12345", 900)
                .generateAccessToken(UUID.randomUUID(), "a@example.com", "ROLE_ADMIN");

        assertThrows(InvalidTokenException.class, () -> service(SECRET, 900).parse(token));
    }

    @Test
    void wrongIssuerIsRejected() {
        assertThrows(InvalidTokenException.class, () -> service(SECRET, 900).parse(rawToken("someone-else", "ROLE_ANALYST")));
    }

    @Test
    void unknownRoleIsRejected() {
        assertThrows(InvalidTokenException.class, () -> service(SECRET, 900).parse(rawToken("marketlens-auth", "ROLE_ROOT")));
    }

    @Test
    void garbageTokenIsRejected() {
        assertThrows(InvalidTokenException.class, () -> service(SECRET, 900).parse("not-a-jwt"));
    }

    @Test
    void badConfigurationIsRejectedAtStartup() {
        assertThrows(IllegalStateException.class, () -> service("too-short", 900));
        assertThrows(IllegalStateException.class, () -> service(null, 900));
        assertThrows(IllegalStateException.class, () -> service(SECRET, 0));
    }
}
