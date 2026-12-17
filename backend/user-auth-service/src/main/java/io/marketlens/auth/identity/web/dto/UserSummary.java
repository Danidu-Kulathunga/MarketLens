package io.marketlens.auth.identity.web.dto;

import java.util.UUID;

/** Public view of a user. Never contains the password or its hash. */
public record UserSummary(UUID id, String email, String role) {
}
