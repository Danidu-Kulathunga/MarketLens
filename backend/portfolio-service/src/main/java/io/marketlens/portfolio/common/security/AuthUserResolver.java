package io.marketlens.portfolio.common.security;

import io.marketlens.portfolio.common.exception.ApiException;
import jakarta.servlet.http.HttpServletRequest;
import java.util.UUID;

/**
 * Resolves the current {@link AuthUser} from:
 * 1) an already-cached request attribute,
 * 2) an HS256 {@code Authorization: Bearer <token>} header verified locally via {@link JwtTokenVerifier}, or
 * 3) dev-only stub headers when {@code AUTH_STUB_ENABLED=true} and no Authorization header is sent.
 */
public class AuthUserResolver {

    public static final String REQUEST_AUTH_USER_ATTR = AuthUserResolver.class.getName() + ".AUTH_USER";
    public static final String AUTHORIZATION_HEADER = "Authorization";
    public static final String BEARER_PREFIX = "Bearer ";
    public static final String DEBUG_USER_ID_HEADER = "X-Debug-User-Id";
    public static final String DEBUG_ROLE_HEADER = "X-Debug-Role";
    public static final String DEBUG_EMAIL_HEADER = "X-Debug-Email";
    public static final String DEFAULT_STUB_USER_ID = "00000000-0000-0000-0000-000000000001";
    public static final String DEFAULT_STUB_EMAIL = "stub@marketlens.io";

    private final AuthProperties authProperties;
    private final JwtTokenVerifier jwtTokenVerifier;

    public AuthUserResolver(AuthProperties authProperties, JwtTokenVerifier jwtTokenVerifier) {
        this.authProperties = authProperties;
        this.jwtTokenVerifier = jwtTokenVerifier;
    }

    public AuthUser resolve(HttpServletRequest request) {
        Object existing = request.getAttribute(REQUEST_AUTH_USER_ATTR);
        if (existing instanceof AuthUser cached) {
            return cached;
        }

        String authHeader = request.getHeader(AUTHORIZATION_HEADER);
        if (authHeader != null && !authHeader.isBlank()) {
            if (!authHeader.startsWith(BEARER_PREFIX)) {
                throw ApiException.unauthorized("UNAUTHENTICATED", "Authorization header must use Bearer scheme.");
            }
            String token = authHeader.substring(BEARER_PREFIX.length()).trim();
            AuthUser verified = jwtTokenVerifier.verify(token);
            request.setAttribute(REQUEST_AUTH_USER_ATTR, verified);
            return verified;
        }

        if (!authProperties.isStubEnabled()) {
            throw ApiException.unauthorized("UNAUTHENTICATED", "Authentication is required.");
        }

        String rawUserId = request.getHeader(DEBUG_USER_ID_HEADER);
        String userId = (rawUserId == null || rawUserId.isBlank()) ? DEFAULT_STUB_USER_ID : rawUserId.trim();
        validateUuid(userId);

        String rawRole = request.getHeader(DEBUG_ROLE_HEADER);
        String role = (rawRole == null || rawRole.isBlank()) ? AuthUser.ROLE_ANALYST : rawRole.trim();
        if (!AuthUser.VALID_ROLES.contains(role)) {
            throw ApiException.unauthorized("UNAUTHENTICATED", "Unknown role.");
        }

        String rawEmail = request.getHeader(DEBUG_EMAIL_HEADER);
        String email = (rawEmail == null || rawEmail.isBlank()) ? DEFAULT_STUB_EMAIL : rawEmail.trim();

        AuthUser resolved = new AuthUser(userId, email, role);
        request.setAttribute(REQUEST_AUTH_USER_ATTR, resolved);
        return resolved;
    }

    private void validateUuid(String userId) {
        try {
            UUID.fromString(userId);
        } catch (IllegalArgumentException ex) {
            throw ApiException.unauthorized("UNAUTHENTICATED", "Invalid user identifier format.");
        }
    }
}
