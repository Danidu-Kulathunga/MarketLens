package io.marketlens.portfolio.portfolio.dto;

import io.marketlens.portfolio.portfolio.domain.Portfolio;
import java.time.Instant;
import java.util.UUID;

/**
 * Outbound DTO representing a portfolio owned by the authenticated analyst.
 */
public record PortfolioResponse(
    UUID id,
    String name,
    String description,
    String currency,
    long holdingsCount,
    Instant createdAt,
    Instant updatedAt
) {
    public static PortfolioResponse from(Portfolio portfolio, long holdingsCount) {
        return new PortfolioResponse(
            portfolio.getId(),
            portfolio.getName(),
            portfolio.getDescription(),
            portfolio.getCurrency(),
            holdingsCount,
            portfolio.getCreatedAt(),
            portfolio.getUpdatedAt()
        );
    }
}
