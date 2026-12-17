package io.marketlens.auth.identity.web.dto;

import java.util.UUID;

/** Public view of a user (contract section 2). Never contains the password or its hash. */
public record UserSummary(UUID id, String email, String fullName, String role) {
}
