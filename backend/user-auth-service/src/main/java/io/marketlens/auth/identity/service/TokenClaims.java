package io.marketlens.auth.identity.service;

import java.time.Instant;
import java.util.UUID;

public record TokenClaims(UUID userId, String email, String role, Instant expiresAt) {
}
