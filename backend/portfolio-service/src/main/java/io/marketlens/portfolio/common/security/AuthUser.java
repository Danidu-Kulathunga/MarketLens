package io.marketlens.portfolio.common.security;

import java.util.Set;
import java.util.UUID;

/**
 * Authenticated user principal contract matching docs/api/AUTH_CONTRACT.md section 5.2.
 */
public record AuthUser(
    String id,
    String email,
    String role
) {
    public static final String ROLE_ANALYST = "ROLE_ANALYST";
    public static final String ROLE_DATA_MANAGER = "ROLE_DATA_MANAGER";
    public static final String ROLE_ADMIN = "ROLE_ADMIN";

    public static final Set<String> VALID_ROLES = Set.of(
        ROLE_ANALYST,
        ROLE_DATA_MANAGER,
        ROLE_ADMIN
    );

    public UUID userIdAsUuid() {
        return UUID.fromString(id);
    }
}
