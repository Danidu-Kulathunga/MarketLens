package io.marketlens.auth.identity.service;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.ExpiredJwtException;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import io.marketlens.auth.identity.config.JwtProperties;
import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.exception.TokenExpiredException;
import org.springframework.stereotype.Service;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.Set;
import java.util.UUID;

/**
 * Access tokens per AUTH_CONTRACT section 3: HS256, iss = marketlens-auth,
 * claims sub (user id), email, role, iat, exp.
 */
@Service
public class JwtService {

    static final String ISSUER = "marketlens-auth";
    private static final Set<String> ROLES = Set.of("ROLE_ANALYST", "ROLE_DATA_MANAGER", "ROLE_ADMIN");

    private final SecretKey key;
    private final long accessTtlSeconds;
    private final long refreshTtlSeconds;

    public JwtService(JwtProperties props) {
        if (props.secret() == null || props.secret().getBytes(StandardCharsets.UTF_8).length < 32) {
            throw new IllegalStateException("JWT secret (env JWT_SECRET) must be at least 32 bytes long");
        }
        if (props.accessTtlSeconds() == 0) {
            throw new IllegalStateException("JWT access TTL is not configured (env JWT_ACCESS_TTL_SECONDS)");
        }
        if (props.refreshTtlSeconds() <= 0) {
            throw new IllegalStateException("JWT refresh TTL is not configured (env JWT_REFRESH_TTL_SECONDS)");
        }
        this.key = Keys.hmacShaKeyFor(props.secret().getBytes(StandardCharsets.UTF_8));
        this.accessTtlSeconds = props.accessTtlSeconds();
        this.refreshTtlSeconds = props.refreshTtlSeconds();
    }

    public String generateAccessToken(UUID userId, String email, String role) {
        Instant now = Instant.now();
        return Jwts.builder()
                .issuer(ISSUER)
                .subject(userId.toString())
                .claim("email", email)
                .claim("role", role)
                .issuedAt(Date.from(now))
                .expiration(Date.from(now.plusSeconds(accessTtlSeconds)))
                .signWith(key)
                .compact();
    }

    /** Validation rules of contract 3.4. */
    public TokenClaims parse(String token) {
        try {
            Claims c = Jwts.parser().verifyWith(key).requireIssuer(ISSUER).build()
                    .parseSignedClaims(token).getPayload();
            String sub = c.getSubject();
            String role = c.get("role", String.class);
            if (sub == null || c.getExpiration() == null || role == null || !ROLES.contains(role)) {
                throw new InvalidTokenException();
            }
            String email = c.get("email", String.class);
            return new TokenClaims(UUID.fromString(sub), email == null ? "" : email, role,
                    c.getExpiration().toInstant());
        } catch (ExpiredJwtException e) {
            throw new TokenExpiredException();
        } catch (JwtException | IllegalArgumentException e) {
            throw new InvalidTokenException();
        }
    }

    public long getAccessTtlSeconds() {
        return accessTtlSeconds;
    }

    public long getRefreshTtlSeconds() {
        return refreshTtlSeconds;
    }
}
