package io.marketlens.portfolio.common.dto;

import java.time.Instant;

/**
 * Standard response metadata attached to every MarketLens API response.
 */
public record ApiMeta(
    String timestamp,
    String version,
    String requestId
) {
    public static final String CURRENT_VERSION = "v1";

    public static ApiMeta now(String requestId) {
        return new ApiMeta(Instant.now().toString(), CURRENT_VERSION, requestId);
    }
}
