package io.marketlens.auth.identity.service;

import io.marketlens.auth.identity.config.JwtProperties;
import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.exception.TokenExpiredException;
import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class JwtServiceTest {

    private static final String SECRET = "test-secret-test-secret-test-secret-123";

    private JwtService service(String secret, long minutes) {
        return new JwtService(new JwtProperties(secret, minutes));
    }

    @Test
    void tokenContainsUserIdRoleAndExpiry() {
        JwtService jwt = service(SECRET, 60);
        UUID id = UUID.randomUUID();

        TokenClaims claims = jwt.parse(jwt.generateToken(id, "ROLE_ANALYST"));

        assertEquals(id, claims.userId());
        assertEquals("ROLE_ANALYST", claims.role());
        assertNotNull(claims.tokenId());
        assertTrue(claims.expiresAt().isAfter(java.time.Instant.now()));
        assertEquals(3600, jwt.getExpirationSeconds());
    }

    @Test
    void expiredTokenIsRejectedWithTokenExpired() {
        JwtService jwt = service(SECRET, -1);   // already expired when issued
        String token = jwt.generateToken(UUID.randomUUID(), "ROLE_ANALYST");

        assertThrows(TokenExpiredException.class, () -> jwt.parse(token));
    }

    @Test
    void tokenSignedWithAnotherSecretIsRejected() {
        String token = service("another-secret-another-secret-12345", 60).generateToken(UUID.randomUUID(), "ROLE_ADMIN");

        assertThrows(InvalidTokenException.class, () -> service(SECRET, 60).parse(token));
    }

    @Test
    void garbageTokenIsRejected() {
        assertThrows(InvalidTokenException.class, () -> service(SECRET, 60).parse("not-a-jwt"));
    }

    @Test
    void secretShorterThan32BytesIsRejectedAtStartup() {
        assertThrows(IllegalStateException.class, () -> service("too-short", 60));
        assertThrows(IllegalStateException.class, () -> service(null, 60));
    }
}
