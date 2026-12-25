package io.marketlens.portfolio.portfolio.dto;

import java.util.UUID;

/**
 * Confirmation payload returned after deleting a portfolio and cascading its holdings.
 */
public record DeletePortfolioResponse(
    UUID id,
    String name,
    long deletedHoldingsCount,
    boolean deleted
) {}
